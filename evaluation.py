"""
Modul Evaluasi Model & Backtesting Temporal (Moving Average vs Prophet vs LightGBM).
Melakukan evaluasi peramalan dengan pembagian data kronologis murni (tanpa bocor data),
menghitung metrik MAE, RMSE, WAPE, dan menyimpan hasil ke basis data SQLite.
"""

import math
from datetime import datetime, date, timedelta
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import pandas as pd
from prophet import Prophet

from database import DEFAULT_DB_PATH, get_db_connection, save_model_evaluations
from ml_forecast import (
    get_all_daily_sales_dataset,
    train_global_ml_model,
    predict_recursive_14d,
    train_stockout_classifier,
    STOCKOUT_MODEL_PATH,
    STOCKOUT_CLF_FEATURES,
)
from forecast import forecast_moving_average_7d


def calculate_metrics(y_true: np.ndarray, y_pred: np.ndarray) -> Dict[str, float]:
    """
    Menghitung metrik kesalahan peramalan:
    - MAE: Mean Absolute Error
    - RMSE: Root Mean Squared Error
    - WAPE: Weighted Absolute Percentage Error (sum(|y - yhat|) / sum(y))
    - accuracy_pct: Akurasi peramalan = max(0, (1 - WAPE) * 100%)
    """
    y_true = np.array(y_true, dtype=float)
    y_pred = np.array(y_pred, dtype=float)

    if len(y_true) == 0:
        return {"mae": 0.0, "rmse": 0.0, "wape": 0.0, "accuracy_pct": 100.0}

    errors = np.abs(y_true - y_pred)
    mae = float(np.mean(errors))
    rmse = float(np.sqrt(np.mean((y_true - y_pred) ** 2)))

    sum_true = float(np.sum(y_true))
    sum_err = float(np.sum(errors))

    if sum_true > 0:
        wape = sum_err / sum_true
    else:
        wape = 0.0 if sum_err == 0 else 1.0

    accuracy_pct = max(0.0, (1.0 - wape) * 100.0)

    return {
        "mae": round(mae, 3),
        "rmse": round(rmse, 3),
        "wape": round(wape, 4),
        "accuracy_pct": round(accuracy_pct, 2),
    }


def run_backtesting(
    db_path: Optional[str] = None,
    test_days: int = 14,
    save_to_db: bool = True,
) -> Dict[str, Any]:
    """
    Menjalankan proses backtesting peramalan:
    1. Pemisahan waktu kronologis: Data latih (sebelum 14 hari terakhir), Data uji (14 hari terakhir).
    2. Model 1: Moving Average 7-hari.
    3. Model 2: Facebook Prophet.
    4. Model 3: LightGBM (atau RandomForest jika fallback) dilatih hanya pada Data Latih.
    5. Menghitung MAE, RMSE, dan WAPE untuk tiap model per produk dan keseluruhan.
    6. Menyimpan hasil ke SQLite tabel model_evaluation.
    """
    df_sales, df_products = get_all_daily_sales_dataset(db_path=db_path)
    if df_sales.empty:
        raise ValueError("Data penjualan tidak ditemukan.")

    max_date = df_sales["date"].max()
    split_cutoff = max_date - timedelta(days=test_days)

    train_sales = df_sales[df_sales["date"] <= split_cutoff].copy()
    test_sales = df_sales[df_sales["date"] > split_cutoff].copy()

    ml_bundle = train_global_ml_model(df_sales=train_sales, save_model=False)

    eval_results = []
    comparison_table = []
    actual_vs_pred_records = []

    eval_date_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    overall_y_true = []
    overall_y_ma = []
    overall_y_prophet = []
    overall_y_ml = []

    train_y_true = []
    train_y_ma = []
    train_y_prophet = []

    for _, p_row in df_products.iterrows():
        pid = p_row["id"]
        p_name = p_row["name"]

        p_train = train_sales[train_sales["product_id"] == pid].sort_values(by="date")
        p_test = test_sales[test_sales["product_id"] == pid].sort_values(by="date")

        if len(p_test) < test_days or len(p_train) == 0:
            continue

        y_train_actual = p_train["qty"].values
        y_train_ma_series = p_train["qty"].shift(1).rolling(window=7, min_periods=1).mean().fillna(p_train["qty"].iloc[0]).values
        train_y_true.extend(y_train_actual)
        train_y_ma.extend(y_train_ma_series)

        y_test_actual = p_test["qty"].values[:test_days]
        test_dates = p_test["date"].values[:test_days]

        df_ma_pred, _ = forecast_moving_average_7d(p_train[["date", "qty"]], horizon_days=test_days)
        y_ma_pred = df_ma_pred["yhat"].values[:test_days]
        m_ma = calculate_metrics(y_test_actual, y_ma_pred)

        if len(p_train) >= 30:
            try:
                df_pr = p_train.rename(columns={"date": "ds", "qty": "y"})[["ds", "y"]]
                m_prophet_model = Prophet(
                    daily_seasonality=False,
                    weekly_seasonality=True,
                    yearly_seasonality=False,
                    interval_width=0.80,
                )
                m_prophet_model.fit(df_pr)
                fut = m_prophet_model.make_future_dataframe(periods=test_days, freq="D")
                fc_pr = m_prophet_model.predict(fut)
                y_prophet_train_pred = fc_pr[fc_pr["ds"] <= split_cutoff]["yhat"].clip(lower=0.0).values[:len(y_train_actual)]
                if len(y_prophet_train_pred) == len(y_train_actual):
                    train_y_prophet.extend(y_prophet_train_pred)
                else:
                    train_y_prophet.extend(y_train_ma_series)
                y_prophet_pred = fc_pr[fc_pr["ds"] > split_cutoff]["yhat"].clip(lower=0.0).values[:test_days]
                if len(y_prophet_pred) < test_days:
                    y_prophet_pred = y_ma_pred
            except Exception:
                train_y_prophet.extend(y_train_ma_series)
                y_prophet_pred = y_ma_pred
        else:
            train_y_prophet.extend(y_train_ma_series)
            y_prophet_pred = y_ma_pred

        m_prophet = calculate_metrics(y_test_actual, y_prophet_pred)

        df_ml_pred = predict_recursive_14d(
            product_id=pid,
            history_df=p_train[["date", "qty"]],
            product_info=dict(p_row),
            model_bundle=ml_bundle,
            horizon_days=test_days,
        )
        y_ml_pred = df_ml_pred["yhat"].values[:test_days]
        m_ml = calculate_metrics(y_test_actual, y_ml_pred)

        overall_y_true.extend(y_test_actual)
        overall_y_ma.extend(y_ma_pred)
        overall_y_prophet.extend(y_prophet_pred)
        overall_y_ml.extend(y_ml_pred)

        eval_results.extend([
            {"evaluation_date": eval_date_str, "product_id": pid, "model_name": "Moving Average (7 Hari)", "mae": m_ma["mae"], "rmse": m_ma["rmse"], "wape": m_ma["wape"], "test_days": test_days},
            {"evaluation_date": eval_date_str, "product_id": pid, "model_name": "Prophet", "mae": m_prophet["mae"], "rmse": m_prophet["rmse"], "wape": m_prophet["wape"], "test_days": test_days},
            {"evaluation_date": eval_date_str, "product_id": pid, "model_name": "LightGBM", "mae": m_ml["mae"], "rmse": m_ml["rmse"], "wape": m_ml["wape"], "test_days": test_days},
        ])

        comparison_table.append({
            "product_id": pid,
            "product_name": p_name,
            "category": p_row["category"],
            "ma_wape": m_ma["wape"],
            "prophet_wape": m_prophet["wape"],
            "lgbm_wape": m_ml["wape"],
            "best_model": min([("Moving Average (7 Hari)", m_ma["wape"]), ("Prophet", m_prophet["wape"]), ("LightGBM", m_ml["wape"])], key=lambda x: x[1])[0],
        })

        for d, yt, yma, ypr, yml in zip(test_dates, y_test_actual, y_ma_pred, y_prophet_pred, y_ml_pred):
            actual_vs_pred_records.append({
                "product_id": pid,
                "product_name": p_name,
                "date": pd.to_datetime(d),
                "actual": float(yt),
                "pred_ma": float(yma),
                "pred_prophet": float(ypr),
                "pred_lgbm": float(yml),
            })

    m_overall_ma = calculate_metrics(overall_y_true, overall_y_ma)
    m_overall_pr = calculate_metrics(overall_y_true, overall_y_prophet)
    m_overall_ml = calculate_metrics(overall_y_true, overall_y_ml)

    m_train_ma = calculate_metrics(train_y_true, train_y_ma)
    m_train_pr = calculate_metrics(train_y_true, train_y_prophet)
    m_train_ml = {
        "wape": ml_bundle.get("train_wape", 0.0),
        "accuracy_pct": ml_bundle.get("train_accuracy", 0.0),
    }

    # Muat/hitung metrik akurasi Stockout Classifier (Random Forest)
    import os
    import joblib
    clf_bundle = None
    if os.path.exists(STOCKOUT_MODEL_PATH):
        try:
            cand = joblib.load(STOCKOUT_MODEL_PATH)
            if cand.get("features") == STOCKOUT_CLF_FEATURES and "train_accuracy" in cand:
                clf_bundle = cand
        except Exception:
            clf_bundle = None
    if clf_bundle is None:
        clf_bundle = train_stockout_classifier(db_path=db_path, save_model=True)

    eval_results.extend([
        {"evaluation_date": eval_date_str, "product_id": 0, "model_name": "Moving Average (7 Hari)", "mae": m_overall_ma["mae"], "rmse": m_overall_ma["rmse"], "wape": m_overall_ma["wape"], "test_days": test_days},
        {"evaluation_date": eval_date_str, "product_id": 0, "model_name": "Prophet", "mae": m_overall_pr["mae"], "rmse": m_overall_pr["rmse"], "wape": m_overall_pr["wape"], "test_days": test_days},
        {"evaluation_date": eval_date_str, "product_id": 0, "model_name": "LightGBM", "mae": m_overall_ml["mae"], "rmse": m_overall_ml["rmse"], "wape": m_overall_ml["wape"], "test_days": test_days},
    ])

    if save_to_db:
        save_model_evaluations(eval_results, db_path=db_path)

    return {
        "eval_date": eval_date_str,
        "test_days": test_days,
        "overall_metrics": {
            "Moving Average": m_overall_ma,
            "Prophet": m_overall_pr,
            "LightGBM": m_overall_ml,
        },
        "train_metrics": {
            "Moving Average": m_train_ma,
            "Prophet": m_train_pr,
            "LightGBM": m_train_ml,
        },
        "stockout_metrics": {
            "train_accuracy": clf_bundle.get("train_accuracy", 0.0),
            "test_accuracy": clf_bundle.get("test_accuracy", 0.0),
        },
        "comparison_table": pd.DataFrame(comparison_table),
        "actual_vs_pred": pd.DataFrame(actual_vs_pred_records),
        "feature_importances": ml_bundle.get("feature_importances", {}),
    }
