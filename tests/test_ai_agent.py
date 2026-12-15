"""
Unit test untuk modul AI Agent Kasir Pintar:
1. Audit toko otonom multi-tool.
2. Pencarian produk dan peramalan 14 hari melalui AI Agent.
3. Ringkasan penjualan, slow-moving, dan evaluasi performa model.
4. Penyusunan rencana restok dan eksekusi restok ke SQLite.
"""

from ai_agent import (
    KasirPintarAgent,
    execute_restock_plan,
    tool_forecast_product,
    tool_get_inventory_status,
    tool_prepare_restock_plan,
    tool_sales_summary,
)
from database import get_product_by_id


def test_agent_autonomous_audit(populated_db):
    agent = KasirPintarAgent(db_path=populated_db)
    res = agent.run_autonomous_audit()
    assert "Briefing Otonom" in res["answer"]
    assert len(res["trace"]) >= 4
    assert res["action_plan"] is not None
    assert len(res["action_plan"]["items"]) >= 1


def test_agent_product_forecast_and_sales_routing(populated_db):
    agent = KasirPintarAgent(db_path=populated_db)

    res_fc = agent.ask("Prediksi stok Indomie Goreng 14 hari ke depan")
    assert "Indomie Goreng" in res_fc["answer"]
    assert res_fc.get("chart_df") is not None
    assert len(res_fc["chart_df"]) == 14

    res_sales = agent.ask("Berapa omzet dan laba 7 hari terakhir?")
    assert "Ringkasan Penjualan" in res_sales["answer"]
    assert "Rp " in res_sales["answer"]

    res_slow = agent.ask("Cek barang slow-moving dan analisis ABC")
    assert "Slow-Moving" in res_slow["answer"]


def test_agent_prepare_and_execute_restock(populated_db):
    plan = tool_prepare_restock_plan(scope="Kritis", db_path=populated_db)
    assert len(plan["items"]) >= 1

    first_item = plan["items"][0]
    pid = first_item["product_id"]
    qty_to_add = first_item["restock_qty"]
    before_prod = get_product_by_id(pid, db_path=populated_db)

    exec_res = execute_restock_plan([first_item], db_path=populated_db)
    assert exec_res["executed"] == 1
    assert exec_res["total_units"] == qty_to_add

    after_prod = get_product_by_id(pid, db_path=populated_db)
    assert after_prod["stock"] == before_prod["stock"] + qty_to_add
