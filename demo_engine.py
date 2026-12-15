"""
Mesin Mode Demo untuk Presentasi 3 Menit Kasir Pintar:
Mengelola skenario "Senin Pagi di Minimarket", pelacakan langkah demo (stepper),
simulasi transaksi hari ramai secara bertahap, serta reset skenario demo.
Menggunakan fungsi database & transaksi asli tanpa mengubah logika inti.
"""

import random
from typing import Any, Callable, Dict, Optional

import streamlit as st

from database import (
    DEFAULT_DB_PATH,
    get_all_products,
    get_db_connection,
    init_db,
    is_database_empty,
    process_transaction,
)
from generate_dummy_data import load_csv_to_db, reset_and_reload_dummy_data

DEMO_STEPS_LABELS = [
    ("step1_sale", "1. Lakukan penjualan"),
    ("step2_stock", "2. Lihat stok turun"),
    ("step3_pred", "3. Buka prediksi"),
    ("step4_order", "4. Lihat daftar pesanan"),
]


def ensure_demo_state() -> None:
    """Menginisialisasi state demo di Streamlit session_state jika belum ada."""
    if "demo_mode" not in st.session_state:
        st.session_state["demo_mode"] = False
    if "demo_steps" not in st.session_state:
        st.session_state["demo_steps"] = {k: False for k, _ in DEMO_STEPS_LABELS}
    if "demo_first_tx_celebrated" not in st.session_state:
        st.session_state["demo_first_tx_celebrated"] = False
    if "demo_sim_stats" not in st.session_state:
        st.session_state["demo_sim_stats"] = {"tx_added": 0, "units_added": 0, "revenue_added": 0.0}


def mark_demo_step(step_key: str) -> None:
    """Menandai satu langkah panduan demo sebagai selesai bila Mode Demo aktif."""
    ensure_demo_state()
    if st.session_state.get("demo_mode") and step_key in st.session_state["demo_steps"]:
        st.session_state["demo_steps"][step_key] = True


def activate_demo_mode(db_path: Optional[str] = None) -> Dict[str, Any]:
    """
    Mengaktifkan Mode Demo skenario 'Senin Pagi di Minimarket' dengan akun admin demo
    dan memastikan basis data terisi data dummy yang valid.
    """
    path = db_path or DEFAULT_DB_PATH
    init_db(path)
    if is_database_empty(path):
        load_csv_to_db(path)

    conn = get_db_connection(path)
    try:
        cur = conn.cursor()
        cur.execute("SELECT id, username, role FROM users WHERE role = 'admin' ORDER BY id ASC LIMIT 1")
        row = cur.fetchone()
        admin_user = dict(row) if row else {"id": 1, "username": "admin", "role": "admin"}
    finally:
        conn.close()

    ensure_demo_state()
    st.session_state["logged_in"] = True
    st.session_state["user"] = admin_user
    st.session_state["demo_mode"] = True
    st.session_state["demo_steps"] = {k: False for k, _ in DEMO_STEPS_LABELS}
    st.session_state["demo_first_tx_celebrated"] = False
    st.session_state["demo_sim_stats"] = {"tx_added": 0, "units_added": 0, "revenue_added": 0.0}
    return admin_user


def reset_demo_scenario(db_path: Optional[str] = None) -> Dict[str, Any]:
    """Mengembalikan basis data dan langkah demo ke kondisi awal Seed 42."""
    path = db_path or DEFAULT_DB_PATH
    summary = reset_and_reload_dummy_data(db_path=path)
    ensure_demo_state()
    st.session_state["demo_steps"] = {k: False for k, _ in DEMO_STEPS_LABELS}
    st.session_state["demo_first_tx_celebrated"] = False
    st.session_state["demo_sim_stats"] = {"tx_added": 0, "units_added": 0, "revenue_added": 0.0}
    st.session_state["cart"] = []
    st.session_state["last_receipt_text"] = None
    st.session_state["last_tx_id"] = None
    return summary


def simulate_busy_day(
    num_transactions: int = 12,
    seed: Optional[int] = None,
    db_path: Optional[str] = None,
    on_progress: Optional[Callable[[int, int, int, int, float], None]] = None,
) -> Dict[str, Any]:
    """
    Mensimulasikan hari ramai di minimarket dengan menambahkan transaksi nyata
    melalui process_transaction() secara bertahap agar stok berkurang konsisten.
    """
    path = db_path or DEFAULT_DB_PATH
    rng = random.Random(seed)

    products = get_all_products(db_path=path)
    in_stock = [dict(p) for p in products if int(p["stock"]) > 0]
    if not in_stock:
        return {"tx_added": 0, "units_added": 0, "revenue_added": 0.0}

    conn = get_db_connection(path)
    try:
        cur = conn.cursor()
        cur.execute("SELECT id FROM users WHERE role = 'kasir' ORDER BY id ASC")
        cashiers = [r["id"] for r in cur.fetchall()]
        if not cashiers:
            cur.execute("SELECT id FROM users ORDER BY id ASC LIMIT 1")
            r = cur.fetchone()
            cashiers = [r["id"]] if r else [1]
    finally:
        conn.close()

    stock_tracker = {p["id"]: int(p["stock"]) for p in in_stock}
    tx_added = 0
    units_added = 0
    revenue_added = 0.0

    for step in range(1, num_transactions + 1):
        available = [p for p in in_stock if stock_tracker.get(p["id"], 0) > 0]
        if not available:
            break

        k_items = min(len(available), rng.randint(1, 4))
        chosen = rng.sample(available, k=k_items)

        tx_items = []
        tx_total = 0.0
        tx_units = 0
        for p in chosen:
            avail = stock_tracker[p["id"]]
            qty = min(avail, rng.randint(1, 3))
            if qty <= 0:
                continue
            price = float(p["sell_price"])
            tx_items.append({"product_id": p["id"], "qty": qty, "price": price})
            stock_tracker[p["id"]] -= qty
            tx_total += qty * price
            tx_units += qty

        if not tx_items:
            continue

        paid = float(((int(tx_total) + 9999) // 10000) * 10000)
        if paid < tx_total:
            paid = tx_total

        process_transaction(
            cashier_id=rng.choice(cashiers),
            items=tx_items,
            paid=paid,
            db_path=path,
        )

        tx_added += 1
        units_added += tx_units
        revenue_added += tx_total

        if on_progress is not None:
            on_progress(step, num_transactions, tx_added, units_added, revenue_added)

    return {
        "tx_added": tx_added,
        "units_added": units_added,
        "revenue_added": revenue_added,
    }
