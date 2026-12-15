"""
Unit test untuk alur Kasir:
1. Pengurangan stok otomatis saat transaksi berhasil.
2. Penolakan transaksi jika stok tidak mencukupi (Rollback).
3. Validasi pembayaran dan penghitungan uang kembalian.
4. Pembuatan teks struk belanja.
"""

import pytest
from database import (
    create_product,
    get_product_by_id,
    process_transaction,
    get_transaction_receipt,
    generate_receipt_text,
)


def test_successful_transaction_decrements_stock(temp_db):
    p1 = create_product("P1", "Barang 1", "Snack", 1000, 2000, stock=50, db_path=temp_db)
    p2 = create_product("P2", "Barang 2", "Minuman", 3000, 5000, stock=30, db_path=temp_db)

    items = [
        {"product_id": p1, "qty": 5, "price": 2000},
        {"product_id": p2, "qty": 3, "price": 5000},
    ]
    paid = 30000.0

    res = process_transaction(
        cashier_id=2,
        items=items,
        paid=paid,
        db_path=temp_db,
    )

    assert res["transaction_id"] > 0
    assert res["total"] == 25000.0
    assert res["paid"] == 30000.0
    assert res["change"] == 5000.0

    p1_after = get_product_by_id(p1, db_path=temp_db)
    p2_after = get_product_by_id(p2, db_path=temp_db)
    assert p1_after["stock"] == 45
    assert p2_after["stock"] == 27


def test_insufficient_stock_rejection_and_rollback(temp_db):
    p1 = create_product("P1", "Barang Cukup", "Snack", 1000, 2000, stock=10, db_path=temp_db)
    p2 = create_product("P2", "Barang Kurang", "Snack", 1000, 2000, stock=3, db_path=temp_db)

    items = [
        {"product_id": p1, "qty": 2, "price": 2000},
        {"product_id": p2, "qty": 5, "price": 2000},
    ]

    with pytest.raises(ValueError) as excinfo:
        process_transaction(
            cashier_id=2,
            items=items,
            paid=50000.0,
            db_path=temp_db,
        )

    assert "tidak mencukupi" in str(excinfo.value).lower()
    assert get_product_by_id(p1, db_path=temp_db)["stock"] == 10
    assert get_product_by_id(p2, db_path=temp_db)["stock"] == 3


def test_insufficient_payment_rejection(temp_db):
    p1 = create_product("P1", "Barang", "Snack", 1000, 10000, stock=10, db_path=temp_db)
    items = [{"product_id": p1, "qty": 1, "price": 10000}]

    with pytest.raises(ValueError) as excinfo:
        process_transaction(
            cashier_id=2,
            items=items,
            paid=8000.0,
            db_path=temp_db,
        )

    assert "pembayaran tidak mencukupi" in str(excinfo.value).lower()
    assert get_product_by_id(p1, db_path=temp_db)["stock"] == 10


def test_receipt_generation(temp_db):
    p1 = create_product("P1", "Indomie Kuah", "Makanan", 2000, 3500, stock=20, db_path=temp_db)
    items = [{"product_id": p1, "qty": 2, "price": 3500}]

    res = process_transaction(
        cashier_id=2,
        items=items,
        paid=10000,
        db_path=temp_db,
    )
    receipt_data = get_transaction_receipt(res["transaction_id"], db_path=temp_db)
    receipt_txt = generate_receipt_text(receipt_data)

    assert "MINIMARKET KASIR PINTAR" in receipt_txt
    assert f"#{res['transaction_id']}" in receipt_txt
    assert "Indomie Kuah" in receipt_txt
    assert "Rp 7.000" in receipt_txt
    assert "Rp 10.000" in receipt_txt
    assert "Rp 3.000" in receipt_txt
