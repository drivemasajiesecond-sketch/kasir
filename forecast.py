"""
Modul Peramalan Permintaan dan Rekomendasi Restok Stok.
Menggunakan Facebook Prophet untuk peramalan time-series (data >= 30 hari)
dengan fallback otomatis ke Moving Average 7-hari untuk data < 30 hari atau error.
Menghitung formula restok, status kritis/segera restok/aman, dan deteksi slow-moving.
"""

import math
import logging
import sqlite3
from datetime import datetime, date, timedelta
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import pandas as pd
import plotly.graph_objects as go
from prophet import Prophet

from database import DEFAULT_DB_PATH, get_db_connection, get_best_model_per_product

# Matikan log bising dari cmdstanpy / prophet
logging.getLogger("cmdstanpy").setLevel(logging.WARNING)
logging.getLogger("prophet").setLevel(logging.WARNING)
logger = logging.getLogger(__name__)


def get_daily_sales_by_product(
    product_id: int,
    db_path: Optional[str] = None,
    fill_missing_dates: bool = True,
) -> pd.DataFrame:
    """
    Mengambil data penjualan harian untuk suatu produk.
    Bila fill_missing_dates True, hari tanpa penjualan dalam rentang diisi 0.
    """
    conn = get_db_connection(db_path)
    try:
        query = """
            SELECT DATE(t.datetime) as sale_date, SUM(ti.qty) as qty
            FROM transaction_items ti
            JOIN transactions t ON ti.transaction_id = t.id
            WHERE ti.product_id = ?
            GROUP BY DATE(t.datetime)
            ORDER BY DATE(t.datetime) ASC
        """
        df = pd.read_sql_query(query, conn, params=(product_id,))
    finally:
        conn.close()

    if df.empty:
        return pd.DataFrame(columns=["date", "qty"])

    df["date"] = pd.to_datetime(df["sale_date"])
    df["qty"] = df["qty"].astype(float)
    df = df[["date", "qty"]]

    if fill_missing_dates and len(df) > 0:
        min_date = df["date"].min()
        max_date = df["date"].max()
        today_ts = pd.to_datetime(date.today())
        if max_date < today_ts:
            max_date = today_ts

        full_idx = pd.date_range(start=min_date, end=max_date, freq="D")
        df = df.set_index("date").reindex(full_idx, fill_value=0.0).reset_index()
        df = df.rename(columns={"index": "date"})

    return df


def forecast_moving_average_7d(
    df_daily: pd.DataFrame,
    horizon_days: int = 14,
) -> Tuple[pd.DataFrame, str]:
    """
    Peramalan fallback menggunakan Moving Average 7-hari.
    Jika data < 7 hari, menggunakan rata-rata seluruh data yang ada.
    """
    if df_daily.empty:
        avg_qty = 0.0
        last_date = pd.to_datetime(date.today())
    else:
        last_date = df_daily["date"].max()
        window = min(7, len(df_daily))
        recent_sales = df_daily["qty"].tail(window)
        avg_qty = max(0.0, float(recent_sales.mean()))

    future_dates = [last_date + timedelta(days=i) for i in range(1, horizon_days + 1)]
    std_estimate = max(1.0, avg_qty * 0.20)

    forecast_rows = []
    for dt in future_dates:
        forecast_rows.append({
            "ds": dt,
            "yhat": avg_qty,
            "yhat_lower": max(0.0, avg_qty - 1.28 * std_estimate),
            "yhat_upper": avg_qty + 1.28 * std_estimate,
        })

    df_forecast = pd.DataFrame(forecast_rows)
    return df_forecast, "Moving Average (7 Hari)"


def forecast_product_demand(
    product_id: int,
    horizon_days: int = 14,
    db_path: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Melakukan peramalan permintaan 14 hari ke depan dengan Pemilihan Model Otomatis:
    - Jika data riwayat < 30 hari -> tetap pakai Moving Average 7-hari.
    - Jika data riwayat >= 30 hari -> gunakan model dengan WAPE terendah (hasil backtesting):
      * LightGBM (atau RandomForest jika fallback)
      * Prophet
      * Moving Average 7-Hari
    """
    df_daily = get_daily_sales_by_product(product_id, db_path=db_path)
    data_days_count = len(df_daily)

    if data_days_count < 30:
        df_forecast, method = forecast_moving_average_7d(df_daily, horizon_days)
        return {
            "product_id": product_id,
            "method": method,
            "data_days": data_days_count,
            "history": df_daily,
            "forecast": df_forecast,
            "avg_daily_forecast": float(df_forecast["yhat"].mean()) if not df_forecast.empty else 0.0,
        }

    conn = get_db_connection(db_path)
    try:
        cur = conn.cursor()
        cur.execute("SELECT * FROM products WHERE id = ?", (product_id,))
        p_row = cur.fetchone()
        product_info = dict(p_row) if p_row else {}
    finally:
        conn.close()

    best_models_map = get_best_model_per_product(db_path=db_path)
    selected_model_name = best_models_map.get(product_id, "LightGBM")

    if "lightgbm" in selected_model_name.lower():
        try:
            from ml_forecast import predict_recursive_14d
            df_forecast = predict_recursive_14d(
                product_id=product_id,
                history_df=df_daily,
                product_info=product_info,
                horizon_days=horizon_days,
                db_path=db_path,
            )
            return {
                "product_id": product_id,
                "method": "LightGBM (Terbaik WAPE)",
                "data_days": data_days_count,
                "history": df_daily,
                "forecast": df_forecast,
                "avg_daily_forecast": float(df_forecast["yhat"].mean()) if not df_forecast.empty else 0.0,
            }
        except Exception as e:
            logger.warning(f"LightGBM prediction failed ({e}), fallback ke Prophet/MA.")

    if "prophet" in selected_model_name.lower() or not selected_model_name:
        try:
            df_prophet = df_daily.rename(columns={"date": "ds", "qty": "y"})
            model = Prophet(
                daily_seasonality=False,
                weekly_seasonality=True,
                yearly_seasonality=False,
                interval_width=0.80,
            )
            model.fit(df_prophet)

            future = model.make_future_dataframe(periods=horizon_days, freq="D")
            forecast_all = model.predict(future)

            last_history_date = df_daily["date"].max()
            df_future_pred = forecast_all[forecast_all["ds"] > last_history_date][["ds", "yhat", "yhat_lower", "yhat_upper"]].copy()

            df_future_pred["yhat"] = df_future_pred["yhat"].clip(lower=0.0)
            df_future_pred["yhat_lower"] = df_future_pred["yhat_lower"].clip(lower=0.0)
            df_future_pred["yhat_upper"] = df_future_pred["yhat_upper"].clip(lower=0.0)

            return {
                "product_id": product_id,
                "method": "Prophet (Terbaik WAPE)",
                "data_days": data_days_count,
                "history": df_daily,
                "forecast": df_future_pred.reset_index(drop=True),
                "avg_daily_forecast": float(df_future_pred["yhat"].mean()),
            }
        except Exception as e:
            logger.warning(f"Prophet failed ({e}), fallback ke LightGBM / MA.")

    try:
        from ml_forecast import predict_recursive_14d
        df_forecast = predict_recursive_14d(
            product_id=product_id,
            history_df=df_daily,
            product_info=product_info,
            horizon_days=horizon_days,
            db_path=db_path,
        )
        return {
            "product_id": product_id,
            "method": "LightGBM",
            "data_days": data_days_count,
            "history": df_daily,
            "forecast": df_forecast,
            "avg_daily_forecast": float(df_forecast["yhat"].mean()) if not df_forecast.empty else 0.0,
        }
    except Exception:
        df_forecast, _ = forecast_moving_average_7d(df_daily, horizon_days)
        return {
            "product_id": product_id,
            "method": "Moving Average (7 Hari - Fallback)",
            "data_days": data_days_count,
            "history": df_daily,
            "forecast": df_forecast,
            "avg_daily_forecast": float(df_forecast["yhat"].mean()) if not df_forecast.empty else 0.0,
        }


def calculate_restock_recommendation(
    product: Dict[str, Any],
    forecast_result: Dict[str, Any],
    db_path: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Menghitung status dan rekomendasi restok berdasarkan rumus:
    - Prediksi selama lead time = sum(yhat[0:lead_time_days])
    - Stok pengaman = min_stock
    - Titik pemesanan ulang (Reorder Point) = Prediksi Lead Time + Stok Pengaman
    - Restok = (Prediksi Lead Time + Stok Pengaman) - Stok Saat Ini
    - Status: Kritis / Segera restok / Aman
    - Probabilitas Habis 7 Hari (%) via Random Forest Classifier
    """
    lead_time = max(1, int(product.get("lead_time_days", 2)))
    min_stock = max(0, int(product.get("min_stock", 5)))
    current_stock = max(0, int(product.get("stock", 0)))

    df_fc = forecast_result.get("forecast", pd.DataFrame())
    if not df_fc.empty:
        lead_time_forecast_slice = df_fc["yhat"].head(lead_time)
        predicted_lead_time_demand = float(lead_time_forecast_slice.sum())
    else:
        predicted_lead_time_demand = 0.0

    safety_stock = float(min_stock)
    reorder_point = predicted_lead_time_demand + safety_stock
    net_requirement = reorder_point - current_stock
    suggested_restock = math.ceil(max(0.0, net_requirement))

    if current_stock < predicted_lead_time_demand:
        status = "Kritis"
        status_color = "#dc3545"
    elif current_stock < reorder_point:
        status = "Segera restok"
        status_color = "#fd7e14"
    else:
        status = "Aman"
        status_color = "#28a745"

    try:
        from ml_forecast import predict_stockout_probability
        stockout_prob = predict_stockout_probability(
            current_stock=current_stock,
            min_stock=min_stock,
            lead_time_days=lead_time,
            recent_history_df=forecast_result.get("history", pd.DataFrame()),
            db_path=db_path,
        )
    except Exception:
        demand_7d = predicted_lead_time_demand * (7.0 / lead_time) if lead_time > 0 else 10.0
        stockout_prob = min(100.0, max(0.0, round((1.0 - (current_stock / (demand_7d + 0.1))) * 100.0, 1)))

    return {
        "product_id": product["id"],
        "code": product["code"],
        "name": product["name"],
        "category": product["category"],
        "lead_time_days": lead_time,
        "current_stock": current_stock,
        "min_stock": min_stock,
        "safety_stock": safety_stock,
        "predicted_lead_time_demand": round(predicted_lead_time_demand, 1),
        "reorder_point": round(reorder_point, 1),
        "suggested_restock": int(suggested_restock),
        "stockout_prob_pct": stockout_prob,
        "status": status,
        "status_color": status_color,
        "method": forecast_result.get("method", "-"),
    }


def get_slow_moving_products(
    days_threshold: int = 30,
    db_path: Optional[str] = None,
) -> List[Dict[str, Any]]:
    """
    Mengidentifikasi barang slow-moving (tidak terjual selama >= days_threshold hari).
    """
    conn = get_db_connection(db_path)
    try:
        cur = conn.cursor()
        cur.execute("SELECT MAX(datetime) as max_dt FROM transactions")
        max_tx_row = cur.fetchone()
        if not max_tx_row or not max_tx_row["max_dt"]:
            return []

        latest_dt = pd.to_datetime(max_tx_row["max_dt"])
        cutoff_dt = (latest_dt - pd.Timedelta(days=days_threshold)).strftime("%Y-%m-%d %H:%M:%S")

        query = """
            SELECT p.id, p.code, p.name, p.category, p.stock, p.sell_price,
                   MAX(t.datetime) as last_sale_date,
                   SUM(CASE WHEN t.datetime >= ? THEN ti.qty ELSE 0 END) as sales_recent
            FROM products p
            LEFT JOIN transaction_items ti ON p.id = ti.product_id
            LEFT JOIN transactions t ON ti.transaction_id = t.id
            GROUP BY p.id
            HAVING sales_recent = 0 OR sales_recent IS NULL
            ORDER BY last_sale_date ASC NULLS FIRST
        """
        rows = cur.execute(query, (cutoff_dt,)).fetchall()

        slow_moving = []
        for r in rows:
            r_dict = dict(r)
            if r_dict["last_sale_date"]:
                days_since = (latest_dt - pd.to_datetime(r_dict["last_sale_date"])).days
            else:
                days_since = 999

            r_dict["days_without_sales"] = days_since
            slow_moving.append(r_dict)

        return slow_moving
    finally:
        conn.close()


def get_all_restock_recommendations(
    db_path: Optional[str] = None,
) -> pd.DataFrame:
    """
    Menghitung rekomendasi restok untuk seluruh produk yang terdaftar di basis data.
    """
    conn = get_db_connection(db_path)
    try:
        cur = conn.cursor()
        cur.execute("SELECT * FROM products ORDER BY id ASC")
        products = [dict(r) for r in cur.fetchall()]
    finally:
        conn.close()

    results = []
    for prod in products:
        fc = forecast_product_demand(prod["id"], horizon_days=14, db_path=db_path)
        rec = calculate_restock_recommendation(prod, fc, db_path=db_path)
        results.append(rec)

    df_results = pd.DataFrame(results)
    priority_map = {"Kritis": 1, "Segera restok": 2, "Aman": 3}
    if not df_results.empty:
        df_results["priority"] = df_results["status"].map(priority_map)
        df_results.sort_values(by=["priority", "suggested_restock"], ascending=[True, False], inplace=True)
        df_results.drop(columns=["priority"], inplace=True)

    return df_results


def create_forecast_plot(
    history_df: pd.DataFrame,
    forecast_df: pd.DataFrame,
    product_name: str,
    method: str,
) -> go.Figure:
    """
    Membuat visualisasi Plotly interaktif untuk riwayat dan peramalan permintaan.
    """
    fig = go.Figure()

    if not history_df.empty:
        hist_display = history_df.tail(30).copy()
        fig.add_trace(go.Scatter(
            x=hist_display["date"],
            y=hist_display["qty"],
            mode="lines+markers",
            name="Riwayat Terjual (Unit)",
            line=dict(color="#0d6efd", width=2.5),
            marker=dict(size=6),
        ))

    if not forecast_df.empty and "yhat_upper" in forecast_df.columns:
        fig.add_trace(go.Scatter(
            x=list(forecast_df["ds"]) + list(forecast_df["ds"])[::-1],
            y=list(forecast_df["yhat_upper"]) + list(forecast_df["yhat_lower"])[::-1],
            fill="toself",
            fillcolor="rgba(255, 127, 14, 0.2)",
            line=dict(color="rgba(255, 127, 14, 0)"),
            hoverinfo="skip",
            showlegend=True,
            name="Interval Keyakinan 80%",
        ))

    if not forecast_df.empty:
        fig.add_trace(go.Scatter(
            x=forecast_df["ds"],
            y=forecast_df["yhat"],
            mode="lines+markers",
            name=f"Prediksi 14 Hari ({method})",
            line=dict(color="#d9534f", width=2.5, dash="dash"),
            marker=dict(size=6, symbol="diamond"),
        ))

    fig.update_layout(
        title=f"Riwayat & Prediksi Permintaan: {product_name} - [{method}]",
        xaxis_title="Tanggal",
        yaxis_title="Jumlah Permintaan (Unit)",
        template="plotly_white",
        hovermode="x unified",
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
        margin=dict(l=40, r=40, t=70, b=40),
    )
    return fig
