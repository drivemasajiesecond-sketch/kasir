"""
Modul Simulator "Bagaimana Jika?", Penjelasan AI Berbasis Aturan (Tanpa API Eksternal),
dan Simulasi Perbandingan Dampak (Restok Manual vs Restok Berbasis Prediksi AI).
Seluruh perhitungan bersifat read-only terhadap basis data produksi.
"""

import math
from typing import Any, Dict, List, Optional

import numpy as np
import pandas as pd

from database import format_rupiah, get_all_products, get_best_model_per_product, get_db_connection
from forecast import forecast_product_demand, get_daily_sales_by_product
from ml_forecast import get_all_daily_sales_dataset


def prepare_simulation_base(db_path: Optional[str] = None) -> List[Dict[str, Any]]:
    """
    Menyiapkan basis data produk beserta proyeksi harian dasar (baseline)
    untuk dijalankan secara cepat pada Simulator 'Bagaimana Jika?'.
    """
    products = get_all_products(db_path=db_path)
    base_items = []
    for p in products:
        fc = forecast_product_demand(p["id"], horizon_days=14, db_path=db_path)
        df_fc = fc.get("forecast", pd.DataFrame())
        yhat_series = [float(v) for v in df_fc["yhat"].tolist()] if not df_fc.empty else [0.0] * 14
        base_items.append({
            "product_id": int(p["id"]),
            "code": p["code"],
            "name": p["name"],
            "category": p["category"],
            "buy_price": float(p["buy_price"]),
            "sell_price": float(p["sell_price"]),
            "current_stock": int(p["stock"]),
            "min_stock": int(p["min_stock"]),
            "lead_time_days": int(p["lead_time_days"]),
            "method": fc.get("method", "-"),
            "yhat_14d": yhat_series,
        })
    return base_items


def _compute_scenario_row(
    item: Dict[str, Any],
    demand_change_pct: float,
    lead_time_delta_days: int,
    safety_stock_multiplier: float,
) -> Dict[str, Any]:
    """Menghitung satu baris kondisi persediaan untuk parameter simulasi tertentu."""
    demand_factor = max(0.1, 1.0 + demand_change_pct / 100.0)
    scaled_yhat = [max(0.0, y * demand_factor) for y in item["yhat_14d"]]
    avg_daily = float(np.mean(scaled_yhat)) if scaled_yhat else 0.0

    lt = max(1, min(14, int(item["lead_time_days"] + lead_time_delta_days)))
    if lt <= len(scaled_yhat):
        lt_demand = float(sum(scaled_yhat[:lt]))
    else:
        lt_demand = float(sum(scaled_yhat) + (lt - len(scaled_yhat)) * avg_daily)

    safety_stock = float(item["min_stock"]) * max(0.0, float(safety_stock_multiplier))
    reorder_point = lt_demand + safety_stock
    current_stock = int(item["current_stock"])
    suggested_restock = int(math.ceil(max(0.0, reorder_point - current_stock)))
    order_value_rp = float(suggested_restock) * float(item["buy_price"])

    if current_stock < lt_demand:
        status = "Kritis"
    elif current_stock < reorder_point:
        status = "Segera restok"
    else:
        status = "Aman"

    days_to_empty = round(current_stock / avg_daily, 1) if avg_daily > 0.05 else 999.0

    return {
        "product_id": item["product_id"],
        "code": item["code"],
        "name": item["name"],
        "category": item["category"],
        "current_stock": current_stock,
        "lead_time_days": lt,
        "avg_daily_demand": round(avg_daily, 1),
        "predicted_lt_demand": round(lt_demand, 1),
        "safety_stock": round(safety_stock, 1),
        "reorder_point": round(reorder_point, 1),
        "suggested_restock": suggested_restock,
        "order_value_rp": round(order_value_rp, 0),
        "status": status,
        "days_to_empty": days_to_empty,
    }


def run_what_if_simulation(
    base_items: Optional[List[Dict[str, Any]]] = None,
    demand_change_pct: float = 0.0,
    lead_time_delta_days: int = 0,
    safety_stock_multiplier: float = 1.0,
    db_path: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Membandingkan kondisi persediaan awal (Baseline) dengan skenario simulasi
    'Bagaimana Jika?' berdasarkan perubahan permintaan, lead time, dan stok pengaman.
    """
    items = base_items if base_items is not None else prepare_simulation_base(db_path=db_path)

    rows = []
    for it in items:
        base_r = _compute_scenario_row(it, 0.0, 0, 1.0)
        sim_r = _compute_scenario_row(it, demand_change_pct, lead_time_delta_days, safety_stock_multiplier)
        rows.append({
            "product_id": it["product_id"],
            "code": it["code"],
            "name": it["name"],
            "category": it["category"],
            "current_stock": it["current_stock"],
            "base_status": base_r["status"],
            "sim_status": sim_r["status"],
            "base_restock": base_r["suggested_restock"],
            "sim_restock": sim_r["suggested_restock"],
            "delta_restock": sim_r["suggested_restock"] - base_r["suggested_restock"],
            "base_order_rp": base_r["order_value_rp"],
            "sim_order_rp": sim_r["order_value_rp"],
            "sim_lt_days": sim_r["lead_time_days"],
            "sim_avg_daily": sim_r["avg_daily_demand"],
            "days_to_empty": sim_r["days_to_empty"],
            "became_critical": base_r["status"] != "Kritis" and sim_r["status"] == "Kritis",
        })

    df_comp = pd.DataFrame(rows)
    if df_comp.empty:
        return {
            "baseline_summary": {"kritis": 0, "segera_restok": 0, "aman": 0, "total_units": 0, "total_value_rp": 0.0},
            "sim_summary": {"kritis": 0, "segera_restok": 0, "aman": 0, "total_units": 0, "total_value_rp": 0.0},
            "newly_critical_names": [],
            "comparison_df": df_comp,
        }

    baseline_summary = {
        "kritis": int((df_comp["base_status"] == "Kritis").sum()),
        "segera_restok": int((df_comp["base_status"] == "Segera restok").sum()),
        "aman": int((df_comp["base_status"] == "Aman").sum()),
        "total_units": int(df_comp["base_restock"].sum()),
        "total_value_rp": float(df_comp["base_order_rp"].sum()),
    }
    sim_summary = {
        "kritis": int((df_comp["sim_status"] == "Kritis").sum()),
        "segera_restok": int((df_comp["sim_status"] == "Segera restok").sum()),
        "aman": int((df_comp["sim_status"] == "Aman").sum()),
        "total_units": int(df_comp["sim_restock"].sum()),
        "total_value_rp": float(df_comp["sim_order_rp"].sum()),
    }
    newly_critical = df_comp[df_comp["became_critical"]]["name"].tolist()

    return {
        "baseline_summary": baseline_summary,
        "sim_summary": sim_summary,
        "newly_critical_names": newly_critical,
        "comparison_df": df_comp.sort_values(by=["sim_restock", "delta_restock"], ascending=[False, False]),
    }


def generate_human_explanation(
    product: Dict[str, Any],
    forecast_result: Dict[str, Any],
    rec_calc: Dict[str, Any],
    db_path: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Menghasilkan penjelasan AI dalam bahasa Indonesia yang mudah dipahami pemilik toko
    berbasis aturan dan statistik histori produk (tanpa API eksternal).
    """
    name = product["name"]
    current_stock = int(rec_calc["current_stock"])
    avg_daily = float(forecast_result.get("avg_daily_forecast", 0.0))
    suggested_restock = int(rec_calc["suggested_restock"])
    buy_price = float(product.get("buy_price", 0.0))
    history_df = forecast_result.get("history", pd.DataFrame())

    # 1. Estimasi hari habis stok
    if avg_daily > 0.05:
        days_left = round(current_stock / avg_daily, 1)
        if days_left < 1.0:
            stock_phrase = f"Stok **{name}** sangat tipis dan diperkirakan habis **kurang dari 1 hari ({days_left} hari)**."
        elif days_left <= 7.0:
            stock_phrase = f"Stok **{name}** diperkirakan habis dalam **{days_left:.1f} hari** (permintaan rata-rata {avg_daily:.1f} pcs/hari)."
        else:
            stock_phrase = f"Stok **{name}** saat ini ({current_stock} pcs) masih mencukupi untuk sekitar **{days_left:.0f} hari** ke depan."
    else:
        days_left = 999.0
        stock_phrase = f"Penjualan **{name}** saat ini sangat lambat (hampir 0 pcs/hari), sehingga stok {current_stock} pcs belum perlu ditambah."

    # 2. Analisis faktor musiman & tren dari histori nyata
    weekend_lift_pct = 0.0
    payday_lift_pct = 0.0
    trend_pct = 0.0
    drivers_text = []

    if isinstance(history_df, pd.DataFrame) and len(history_df) >= 14:
        df_h = history_df.copy()
        df_h["dt"] = pd.to_datetime(df_h["date"])
        df_h["is_wknd"] = df_h["dt"].dt.day_of_week >= 5
        df_h["is_payday"] = (df_h["dt"].dt.day >= 25) | (df_h["dt"].dt.day <= 2)

        wkday_mean = float(df_h[~df_h["is_wknd"]]["qty"].mean())
        wknd_mean = float(df_h[df_h["is_wknd"]]["qty"].mean())
        if wkday_mean > 0.2:
            weekend_lift_pct = round(((wknd_mean - wkday_mean) / wkday_mean) * 100.0, 0)
            if weekend_lift_pct >= 12:
                drivers_text.append(f"Penjualan biasanya naik **{int(weekend_lift_pct)}%** di akhir pekan")

        reg_mean = float(df_h[~df_h["is_payday"]]["qty"].mean())
        pay_mean = float(df_h[df_h["is_payday"]]["qty"].mean())
        if reg_mean > 0.2:
            payday_lift_pct = round(((pay_mean - reg_mean) / reg_mean) * 100.0, 0)
            if payday_lift_pct >= 10:
                drivers_text.append(f"naik **{int(payday_lift_pct)}%** di sekitar tanggal gajian (25-2)")

        if len(df_h) >= 28:
            recent_14 = float(df_h["qty"].tail(14).mean())
            prev_14 = float(df_h["qty"].iloc[-28:-14].mean())
            if prev_14 > 0.2:
                trend_pct = round(((recent_14 - prev_14) / prev_14) * 100.0, 0)

    if drivers_text:
        pattern_phrase = " dan ".join(drivers_text).capitalize() + "."
        if not pattern_phrase.startswith("Penjualan"):
            pattern_phrase = "Penjualan " + pattern_phrase[0].lower() + pattern_phrase[1:]
    else:
        pattern_phrase = f"Pola permintaan cenderung stabil mengikuti rata-rata {avg_daily:.1f} pcs/hari."

    if suggested_restock > 0:
        est_cost = suggested_restock * buy_price
        action_phrase = f"Disarankan pesan **{suggested_restock} pcs** (estimasi modal {format_rupiah(est_cost)})."
    else:
        action_phrase = "Belum perlu pemesanan baru hari ini."

    summary_sentence = f"{stock_phrase} {pattern_phrase} {action_phrase}"

    # 3. Ambil perbandingan akurasi model khusus produk dari model_evaluation (jika ada)
    model_comparison = []
    conn = get_db_connection(db_path)
    try:
        cur = conn.cursor()
        cur.execute(
            """
            SELECT model_name, mae, rmse, wape, evaluation_date
            FROM model_evaluation
            WHERE product_id = ?
            ORDER BY id DESC
            LIMIT 3
            """,
            (product["id"],),
        )
        rows = cur.fetchall()
        for r in rows:
            wape_val = float(r["wape"])
            model_comparison.append({
                "Model": r["model_name"],
                "WAPE (%)": round(wape_val * 100.0, 1),
                "Akurasi (%)": round(max(0.0, (1.0 - wape_val) * 100.0), 1),
                "MAE (Unit)": round(float(r["mae"]), 2),
            })
    finally:
        conn.close()

    factors = [
        {"Faktor": "Efek Akhir Pekan (Sabtu-Minggu)", "Pengaruh Terdeteksi": f"{weekend_lift_pct:+.0f}% dibanding hari kerja"},
        {"Faktor": "Efek Tanggal Gajian (Tgl 25-2)", "Pengaruh Terdeteksi": f"{payday_lift_pct:+.0f}% dibanding hari biasa"},
        {"Faktor": "Tren 14 Hari Terakhir", "Pengaruh Terdeteksi": f"{trend_pct:+.0f}% dibanding 14 hari sebelumnya"},
        {"Faktor": "Lead Time & Stok Pengaman", "Pengaruh Terdeteksi": f"Lead time {rec_calc['lead_time_days']} hari + pengaman {int(rec_calc['min_stock'])} unit"},
    ]

    return {
        "days_left": days_left,
        "summary_sentence": summary_sentence,
        "factors": factors,
        "model_comparison": model_comparison,
        "weekend_lift_pct": weekend_lift_pct,
        "payday_lift_pct": payday_lift_pct,
        "trend_pct": trend_pct,
    }


def simulate_impact_comparison(
    window_days: int = 30,
    manual_fixed_order_qty: int = 45,
    manual_reorder_point: int = 25,
    db_path: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Membandingkan dua skenario restok pada data historis simulasi (data dummy) yang sama:
    (a) Restok Manual dengan aturan sederhana (batas pesan & jumlah pesan tetap).
    (b) Restok Berbasis Prediksi AI (menggunakan perkiraan permintaan selama lead time + pengaman).
    Mengembalikan metrik stockout, penjualan hilang (Rp), dan stok menumpuk (Rp) secara jujur.
    """
    df_sales, df_products = get_all_daily_sales_dataset(db_path=db_path)
    if df_sales.empty or df_products.empty:
        return {"empty": True}

    max_date = df_sales["date"].max()
    start_date = max_date - pd.Timedelta(days=window_days - 1)

    per_product_rows = []
    manual_totals = {"stockout_events": 0, "lost_units": 0.0, "lost_sales_rp": 0.0, "excess_stock_value_rp": 0.0, "orders_count": 0}
    ai_totals = {"stockout_events": 0, "lost_units": 0.0, "lost_sales_rp": 0.0, "excess_stock_value_rp": 0.0, "orders_count": 0}

    for _, p_row in df_products.iterrows():
        pid = int(p_row["id"])
        lt = max(1, int(p_row["lead_time_days"]))
        min_stk = max(1, int(p_row["min_stock"]))
        buy_price = float(p_row["buy_price"])
        sell_price = float(p_row["sell_price"])

        sub_all = df_sales[df_sales["product_id"] == pid].sort_values(by="date")
        if sub_all.empty:
            continue

        pre_hist = sub_all[sub_all["date"] < start_date]
        sim_hist = sub_all[sub_all["date"] >= start_date].reset_index(drop=True)
        if sim_hist.empty:
            continue

        baseline_avg = float(pre_hist["qty"].tail(14).mean()) if not pre_hist.empty else float(sim_hist["qty"].head(7).mean())
        init_stock = max(min_stk * 2, int(round(baseline_avg * (lt + 3))))

        # Jalankan simulasi harian untuk skenario (a) Manual & (b) AI pada kurva demand yang identik
        def _run_policy(is_ai: bool) -> Dict[str, float]:
            stock = float(init_stock)
            pending_orders: Dict[int, float] = {}  # {day_idx_arrive: qty}
            past_qtys = list(pre_hist["qty"].tail(14).values) if not pre_hist.empty else [baseline_avg] * 7

            so_events = 0
            lost_units = 0.0
            excess_vals = []
            orders_cnt = 0

            for d_i, row_d in sim_hist.iterrows():
                if d_i in pending_orders:
                    stock += pending_orders.pop(d_i)

                actual_demand = float(row_d["qty"])
                sold = min(stock, actual_demand)
                shortfall = max(0.0, actual_demand - stock)
                stock -= sold

                if shortfall > 0:
                    so_events += 1
                    lost_units += shortfall

                past_qtys.append(actual_demand)
                recent_avg = float(np.mean(past_qtys[-7:])) if past_qtys else 0.0

                # Nilai stok menumpuk: kelebihan di atas kebutuhan 14 hari + safety stock
                healthy_cap = max(float(min_stk * 2), recent_avg * 14.0 + min_stk)
                excess_units = max(0.0, stock - healthy_cap)
                excess_vals.append(excess_units * buy_price)

                on_order_qty = sum(pending_orders.values())
                effective_stock = stock + on_order_qty

                if is_ai:
                    # Kebijakan AI: pakai rata-rata bergerak + penyesuaian pola akhir pekan/gajian ke depan
                    target_dt = pd.to_datetime(row_d["date"])
                    future_mult_sum = 0.0
                    for h in range(1, lt + 2):
                        f_dt = target_dt + pd.Timedelta(days=h)
                        m_f = 1.25 if f_dt.day_of_week >= 5 else 0.95
                        if f_dt.day >= 25 or f_dt.day <= 2:
                            m_f *= 1.15
                        future_mult_sum += m_f
                    predicted_lt = recent_avg * future_mult_sum
                    ai_rop = predicted_lt + min_stk
                    if effective_stock < ai_rop:
                        order_qty = float(math.ceil(max(0.0, (recent_avg * (lt + 7) + min_stk) - effective_stock)))
                        if order_qty > 0:
                            pending_orders[d_i + lt] = pending_orders.get(d_i + lt, 0.0) + order_qty
                            orders_cnt += 1
                else:
                    # Kebijakan Manual: batas pesan tetap & jumlah pesan tetap tanpa melihat kecepatan laku barang
                    if effective_stock <= manual_reorder_point and on_order_qty == 0:
                        pending_orders[d_i + lt] = pending_orders.get(d_i + lt, 0.0) + float(manual_fixed_order_qty)
                        orders_cnt += 1

            return {
                "stockout_events": so_events,
                "lost_units": round(lost_units, 1),
                "lost_sales_rp": round(lost_units * sell_price, 0),
                "excess_stock_value_rp": round(float(np.mean(excess_vals)) if excess_vals else 0.0, 0),
                "orders_count": orders_cnt,
            }

        res_manual = _run_policy(is_ai=False)
        res_ai = _run_policy(is_ai=True)

        for k in manual_totals:
            manual_totals[k] += res_manual[k]
            ai_totals[k] += res_ai[k]

        per_product_rows.append({
            "Kode": p_row["code"],
            "Nama Barang": p_row["name"],
            "Kategori": p_row["category"],
            "Stockout Manual": res_manual["stockout_events"],
            "Stockout AI": res_ai["stockout_events"],
            "Omzet Hilang Manual (Rp)": res_manual["lost_sales_rp"],
            "Omzet Hilang AI (Rp)": res_ai["lost_sales_rp"],
            "Stok Mengendap Manual (Rp)": res_manual["excess_stock_value_rp"],
            "Stok Mengendap AI (Rp)": res_ai["excess_stock_value_rp"],
        })

    return {
        "empty": False,
        "window_days": window_days,
        "start_date": str(start_date.date()),
        "end_date": str(max_date.date()),
        "disclaimer": "Hasil simulasi pada data dummy historis minimarket (bukan data toko nyata).",
        "assumptions": {
            "manual_rule": f"Pesan {manual_fixed_order_qty} unit tetap setiap kali stok efektif <= {manual_reorder_point} unit.",
            "ai_rule": "Pesan dinamis menyesuaikan prediksi permintaan selama lead time + stok pengaman (min_stock).",
            "excess_definition": "Stok berlebih di atas kebutuhan 14 hari + safety stock, dinilai dengan harga beli.",
        },
        "manual": manual_totals,
        "ai": ai_totals,
        "per_product_df": pd.DataFrame(per_product_rows),
    }
