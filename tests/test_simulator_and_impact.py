"""
Unit test untuk fitur presentasi & simulasi lomba:
1. Simulator "Bagaimana Jika?" (hasil berubah sesuai slider tanpa mengubah database).
2. Penjelasan AI dalam bahasa manusia berbasis aturan (tanpa API eksternal).
3. Perhitungan simulasi Dampak (Restok Manual vs Prediksi AI) + label data dummy.
4. Mesin Mode Demo (Simulasikan Hari Ramai mengurangi stok konsisten).
5. Ekspor Ringkasan PDF 1 halaman (fpdf2).
"""

from ai_agent import tool_get_inventory_status, tool_model_performance, tool_sales_summary
from database import get_all_products, get_product_by_id
from demo_engine import simulate_busy_day
from forecast import calculate_restock_recommendation, forecast_product_demand
from report_export import generate_demo_summary_pdf
from simulator import (
    generate_human_explanation,
    prepare_simulation_base,
    run_what_if_simulation,
    simulate_impact_comparison,
)


def test_simulator_responds_to_sliders_without_mutating_db(populated_db):
    before_products = get_all_products(db_path=populated_db)
    base_items = prepare_simulation_base(db_path=populated_db)

    res_base = run_what_if_simulation(
        base_items=base_items,
        demand_change_pct=0.0,
        lead_time_delta_days=0,
        safety_stock_multiplier=1.0,
    )
    res_surge = run_what_if_simulation(
        base_items=base_items,
        demand_change_pct=80.0,
        lead_time_delta_days=2,
        safety_stock_multiplier=1.5,
    )
    res_drop = run_what_if_simulation(
        base_items=base_items,
        demand_change_pct=-30.0,
        lead_time_delta_days=0,
        safety_stock_multiplier=0.5,
    )

    assert res_surge["sim_summary"]["total_units"] > res_base["sim_summary"]["total_units"]
    assert res_surge["sim_summary"]["total_value_rp"] > res_base["sim_summary"]["total_value_rp"]
    assert res_surge["sim_summary"]["kritis"] >= res_base["sim_summary"]["kritis"]
    assert res_drop["sim_summary"]["total_units"] <= res_base["sim_summary"]["total_units"]
    assert (res_surge["comparison_df"]["sim_restock"] >= 0).all()

    # Pastikan simulator tidak mengubah stok di database
    after_products = get_all_products(db_path=populated_db)
    assert [p["stock"] for p in before_products] == [p["stock"] for p in after_products]


def test_human_explanation_rule_based(populated_db):
    prod = get_product_by_id(1, db_path=populated_db)
    fc = forecast_product_demand(1, horizon_days=14, db_path=populated_db)
    rec = calculate_restock_recommendation(prod, fc, db_path=populated_db)

    expl = generate_human_explanation(prod, fc, rec, db_path=populated_db)
    assert prod["name"] in expl["summary_sentence"]
    assert len(expl["factors"]) >= 4
    assert expl["days_left"] >= 0.0


def test_impact_comparison_calculation(populated_db):
    impact = simulate_impact_comparison(
        window_days=30,
        manual_fixed_order_qty=35,
        manual_reorder_point=20,
        db_path=populated_db,
    )
    assert impact["empty"] is False
    assert "data dummy" in impact["disclaimer"].lower()
    assert impact["manual"]["stockout_events"] >= 0
    assert impact["ai"]["stockout_events"] >= 0
    assert impact["manual"]["lost_sales_rp"] >= 0.0
    assert impact["ai"]["lost_sales_rp"] >= 0.0
    assert impact["ai"]["stockout_events"] <= impact["manual"]["stockout_events"]
    assert not impact["per_product_df"].empty


def test_demo_simulate_busy_day_and_pdf_export(populated_db):
    before_total_stock = sum(p["stock"] for p in get_all_products(db_path=populated_db))
    sim_out = simulate_busy_day(num_transactions=5, seed=99, db_path=populated_db)
    after_total_stock = sum(p["stock"] for p in get_all_products(db_path=populated_db))

    assert sim_out["tx_added"] == 5
    assert sim_out["units_added"] > 0
    assert sim_out["revenue_added"] > 0
    assert after_total_stock == before_total_stock - sim_out["units_added"]

    kpi_s = tool_sales_summary(days=30, db_path=populated_db)
    inv_s = tool_get_inventory_status(db_path=populated_db)
    inv_s["top_urgent"] = inv_s.get("items", [])
    imp_s = simulate_impact_comparison(window_days=30, db_path=populated_db)
    perf_s = tool_model_performance(db_path=populated_db)

    pdf_bytes = generate_demo_summary_pdf(kpi_s, inv_s, imp_s, perf_s)
    assert isinstance(pdf_bytes, bytes)
    assert pdf_bytes.startswith(b"%PDF")
    assert len(pdf_bytes) > 1000
