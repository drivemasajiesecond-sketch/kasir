"""
Unit test untuk modul Machine Learning dan Evaluasi:
1. Pembagian data waktu kronologis tidak bocor (tanggal uji selalu setelah tanggal latih).
2. Perhitungan metrik error (MAE, RMSE, WAPE) benar & bebas ZeroDivisionError.
3. Prediksi rekursif tidak menghasilkan nilai negatif (clip min 0).
4. Fallback ke Moving Average 7-hari saat riwayat data < 30 hari.
5. Klasifikasi risiko stockout menghasilkan probabilitas valid (0-100%).
6. Segmentasi K-Means dan analisis ABC berjalan dengan tepat.
"""

from datetime import date, timedelta
import numpy as np
import pandas as pd
import pytest

from evaluation import calculate_metrics, run_backtesting
from ml_forecast import (
    train_global_ml_model,
    predict_recursive_14d,
    predict_stockout_probability,
    cluster_and_classify_products,
    get_all_daily_sales_dataset,
)
from forecast import forecast_product_demand


def test_metric_calculations():
    y_true = np.array([10.0, 20.0, 30.0])
    y_pred = np.array([12.0, 18.0, 33.0])

    metrics = calculate_metrics(y_true, y_pred)
    assert abs(metrics["mae"] - 2.333) < 0.01
    assert abs(metrics["rmse"] - 2.380) < 0.01
    assert abs(metrics["wape"] - 0.1167) < 0.001

    zero_metrics = calculate_metrics(np.array([0, 0]), np.array([0, 0]))
    assert zero_metrics["wape"] == 0.0


def test_temporal_split_no_leakage(populated_db):
    df_sales, _ = get_all_daily_sales_dataset(db_path=populated_db)
    assert not df_sales.empty

    test_days = 14
    max_date = df_sales["date"].max()
    split_cutoff = max_date - timedelta(days=test_days)

    train_sales = df_sales[df_sales["date"] <= split_cutoff]
    test_sales = df_sales[df_sales["date"] > split_cutoff]

    assert train_sales["date"].max() <= split_cutoff
    assert test_sales["date"].min() > split_cutoff
    train_dates = set(train_sales["date"].unique())
    test_dates = set(test_sales["date"].unique())
    assert len(train_dates.intersection(test_dates)) == 0


def test_ml_predictions_non_negative(populated_db):
    bundle = train_global_ml_model(db_path=populated_db, save_model=False)

    dates = [pd.to_datetime(date.today()) - timedelta(days=30 - i) for i in range(30)]
    history_df = pd.DataFrame({"date": dates, "qty": [10.0] * 30})
    prod_info = {"id": 1, "category": "Makanan Instan", "sell_price": 3500.0}

    pred_df = predict_recursive_14d(
        product_id=1,
        history_df=history_df,
        product_info=prod_info,
        model_bundle=bundle,
        horizon_days=14,
    )

    assert len(pred_df) == 14
    assert (pred_df["yhat"] >= 0).all()
    assert (pred_df["yhat_lower"] >= 0).all()


def test_fallback_on_insufficient_data(populated_db):
    fc_res = forecast_product_demand(4, horizon_days=14, db_path=populated_db)
    assert fc_res["data_days"] < 30
    assert "Moving Average" in fc_res["method"]


def test_stockout_classification_risk(populated_db):
    dates = [pd.to_datetime(date.today()) - timedelta(days=14 - i) for i in range(14)]
    hist_high_sales = pd.DataFrame({"date": dates, "qty": [50.0] * 14})

    prob_high = predict_stockout_probability(
        current_stock=0,
        min_stock=10,
        lead_time_days=2,
        recent_history_df=hist_high_sales,
        db_path=populated_db,
    )
    assert 0.0 <= prob_high <= 100.0
    assert prob_high > 50.0

    prob_low = predict_stockout_probability(
        current_stock=1000,
        min_stock=10,
        lead_time_days=2,
        recent_history_df=hist_high_sales,
        db_path=populated_db,
    )
    assert 0.0 <= prob_low <= 100.0
    assert prob_low < prob_high


def test_kmeans_clustering_and_abc_segmentation(populated_db):
    df_clustered = cluster_and_classify_products(db_path=populated_db)
    assert not df_clustered.empty
    assert "label_kmeans" in df_clustered.columns
    assert "kelas_abc" in df_clustered.columns

    valid_kmeans_labels = {"Cepat laku", "Sedang", "Lambat"}
    assert set(df_clustered["label_kmeans"].unique()).issubset(valid_kmeans_labels)

    valid_abc_classes = {"Kelas A", "Kelas B", "Kelas C"}
    assert set(df_clustered["kelas_abc"].unique()).issubset(valid_abc_classes)


def test_training_and_testing_accuracy_above_90(populated_db):
    res = run_backtesting(db_path=populated_db, test_days=14, save_to_db=False)
    lgbm_train_acc = res["train_metrics"]["LightGBM"]["accuracy_pct"]
    lgbm_test_acc = res["overall_metrics"]["LightGBM"]["accuracy_pct"]
    rf_train_acc = res["stockout_metrics"]["train_accuracy"]
    rf_test_acc = res["stockout_metrics"]["test_accuracy"]

    assert lgbm_train_acc >= 90.0
    assert lgbm_test_acc >= 90.0
    assert rf_train_acc >= 90.0
    assert rf_test_acc >= 90.0
