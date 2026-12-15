"""
Unit test untuk validasi integritas dataset dummy.
"""

from generate_dummy_data import generate_all_data, validate_dummy_dataset


def test_dummy_data_generation_and_validation(temp_db):
    data = generate_all_data(days=90, seed=42, db_path=temp_db, save_csv=False)
    summary = validate_dummy_dataset(db_path=temp_db, data_dict=data)

    assert summary["status"] == "VALID"
    assert summary["total_transaksi"] > 10000
    assert summary["total_omzet"] > 0
    assert summary["slow_moving_count"] >= 2
    assert summary["new_products_count"] >= 1
    assert summary["status_stok"]["kritis"] >= 3
    assert summary["status_stok"]["segera_restok"] >= 3
