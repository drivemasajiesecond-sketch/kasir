"""
Unit test untuk modul peramalan:
1. Agregasi penjualan harian.
2. Fallback Moving Average 7-hari untuk barang dengan riwayat < 30 hari.
3. Peramalan LightGBM / Prophet untuk barang dengan riwayat >= 30 hari.
4. Perhitungan rumus restok & klasifikasi status (Kritis, Segera restok, Aman).
5. Deteksi akurat barang slow-moving.
"""

from datetime import date, timedelta
import pandas as pd
import pytest

from forecast import (
    get_daily_sales_by_product,
    forecast_moving_average_7d,
    forecast_product_demand,
    calculate_restock_recommendation,
    get_slow_moving_products,
)


def test_forecast_moving_average_fallback():
    dates = [pd.to_datetime(date.today()) - timedelta(days=10 - i) for i in range(10)]
    quantities = [5.0, 6.0, 5.0, 7.0, 6.0, 8.0, 7.0, 6.0, 7.0, 6.0]
    df_sample = pd.DataFrame({"date": dates, "qty": quantities})

    df_fc, method = forecast_moving_average_7d(df_sample, horizon_days=14)
    assert len(df_fc) == 14
    assert method == "Moving Average (7 Hari)"
    assert df_fc["yhat"].iloc[0] > 0
    assert not (df_fc["yhat"] < 0).any()


def test_restock_formula_and_status():
    future_dates = [pd.to_datetime(date.today()) + timedelta(days=i) for i in range(1, 15)]
    df_mock_fc = pd.DataFrame({
        "ds": future_dates,
        "yhat": [10.0] * 14,
        "yhat_lower": [8.0] * 14,
        "yhat_upper": [12.0] * 14,
    })
    mock_fc_res = {"forecast": df_mock_fc, "method": "Prophet"}

    prod_kritis = {
        "id": 1,
        "code": "KRT-1",
        "name": "Barang Kritis",
        "category": "Makanan",
        "lead_time_days": 2,
        "min_stock": 15,
        "stock": 10,
    }
    rec_kritis = calculate_restock_recommendation(prod_kritis, mock_fc_res)
    assert rec_kritis["status"] == "Kritis"
    assert rec_kritis["suggested_restock"] == 25

    prod_reorder = dict(prod_kritis)
    prod_reorder["stock"] = 25
    rec_reorder = calculate_restock_recommendation(prod_reorder, mock_fc_res)
    assert rec_reorder["status"] == "Segera restok"
    assert rec_reorder["suggested_restock"] == 10

    prod_aman = dict(prod_kritis)
    prod_aman["stock"] = 40
    rec_aman = calculate_restock_recommendation(prod_aman, mock_fc_res)
    assert rec_aman["status"] == "Aman"
    assert rec_aman["suggested_restock"] == 0


def test_forecast_on_populated_database(populated_db):
    fc_indomie = forecast_product_demand(1, horizon_days=14, db_path=populated_db)
    assert fc_indomie["data_days"] >= 30
    assert any(m in fc_indomie["method"] for m in ["LightGBM", "Prophet", "Moving Average"])
    assert len(fc_indomie["forecast"]) == 14
    assert (fc_indomie["forecast"]["yhat"] >= 0).all()

    fc_new = forecast_product_demand(4, horizon_days=14, db_path=populated_db)
    assert fc_new["data_days"] < 30
    assert "Moving Average" in fc_new["method"]
    assert len(fc_new["forecast"]) == 14

    slow_items = get_slow_moving_products(days_threshold=30, db_path=populated_db)
    assert len(slow_items) >= 2
    slow_names = [it["name"] for it in slow_items]
    assert any("Baterai" in n for n in slow_names)
