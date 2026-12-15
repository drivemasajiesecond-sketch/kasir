"""
Unit test untuk modul database: DDL, CRUD produk, otentikasi bcrypt, dan stock_in.
"""

import pytest
from database import (
    init_db,
    create_user,
    authenticate_user,
    verify_password,
    create_product,
    get_product_by_id,
    get_product_by_code,
    update_product,
    delete_product,
    add_stock,
    get_all_products,
    format_rupiah,
)


def test_user_authentication(temp_db):
    user = authenticate_user("admin", "admin123", db_path=temp_db)
    assert user is not None
    assert user["username"] == "admin"
    assert user["role"] == "admin"

    kasir = authenticate_user("kasir1", "kasir123", db_path=temp_db)
    assert kasir is not None
    assert kasir["role"] == "kasir"

    assert authenticate_user("admin", "wrong_password", db_path=temp_db) is None
    assert authenticate_user("nonexistent", "admin123", db_path=temp_db) is None


def test_product_crud(temp_db):
    prod_id = create_product(
        code="TEST-001",
        name="Produk Uji Coba",
        category="Snack",
        buy_price=4000.0,
        sell_price=5000.0,
        stock=20,
        min_stock=10,
        lead_time_days=2,
        db_path=temp_db,
    )
    assert prod_id > 0

    p = get_product_by_id(prod_id, db_path=temp_db)
    assert p["name"] == "Produk Uji Coba"
    assert p["stock"] == 20
    assert p["buy_price"] == 4000.0

    update_product(
        product_id=prod_id,
        code="TEST-001",
        name="Produk Uji Diperbarui",
        category="Snack",
        buy_price=4200.0,
        sell_price=5500.0,
        stock=25,
        min_stock=12,
        lead_time_days=3,
        db_path=temp_db,
    )
    p_updated = get_product_by_id(prod_id, db_path=temp_db)
    assert p_updated["name"] == "Produk Uji Diperbarui"
    assert p_updated["stock"] == 25
    assert p_updated["sell_price"] == 5500.0

    delete_product(prod_id, db_path=temp_db)
    assert get_product_by_id(prod_id, db_path=temp_db) is None


def test_add_stock(temp_db):
    prod_id = create_product(
        code="STK-001",
        name="Barang Restok",
        category="Minuman",
        buy_price=2000,
        sell_price=3000,
        stock=10,
        db_path=temp_db,
    )
    add_stock(prod_id, qty=40, note="Restok Supplier A", db_path=temp_db)
    p = get_product_by_id(prod_id, db_path=temp_db)
    assert p["stock"] == 50


def test_format_rupiah():
    assert format_rupiah(15000) == "Rp 15.000"
    assert format_rupiah(2500000) == "Rp 2.500.000"
    assert format_rupiah(0) == "Rp 0"
