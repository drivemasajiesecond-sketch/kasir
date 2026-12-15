"""
Generator Dataset Dummy Realistis untuk Kasir Pintar (90 Hari, 30 Produk).
Mendukung seeding (seed=42), pola musiman (weekend, gajian, tren),
kasus uji khusus (kritis, segera restok, slow-moving, barang baru, stockout),
dan validasi konsistensi otomatis.
"""

import os
import random
import sqlite3
from datetime import datetime, date, timedelta
from typing import Any, Dict, List, Optional, Tuple
import numpy as np
import pandas as pd

from database import (
    DEFAULT_DB_PATH,
    get_db_connection,
    init_db,
    is_database_empty,
    reset_database,
    hash_password,
    format_rupiah,
)

DATA_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")

PRODUCT_DEFINITIONS = [
    # 1. Makanan Instan (4 items)
    {"code": "MIK-001", "name": "Indomie Goreng Original", "category": "Makanan Instan", "buy_price": 2800, "sell_price": 3500, "min_stock": 40, "lead_time_days": 2, "base_demand": 45, "profile": "fast"},
    {"code": "MIK-002", "name": "Indomie Kuah Soto", "category": "Makanan Instan", "buy_price": 2800, "sell_price": 3500, "min_stock": 35, "lead_time_days": 2, "base_demand": 35, "profile": "fast"},
    {"code": "MIK-003", "name": "Mie Sedaap Goreng", "category": "Makanan Instan", "buy_price": 2700, "sell_price": 3500, "min_stock": 25, "lead_time_days": 3, "base_demand": 22, "profile": "medium"},
    {"code": "MIK-004", "name": "Pop Mie Rasa Ayam 75g", "category": "Makanan Instan", "buy_price": 4800, "sell_price": 6000, "min_stock": 20, "lead_time_days": 2, "base_demand": 18, "profile": "new_product"},

    # 2. Minuman (5 items)
    {"code": "MNM-001", "name": "Air Mineral Aqua 600ml", "category": "Minuman", "buy_price": 2600, "sell_price": 3500, "min_stock": 50, "lead_time_days": 1, "base_demand": 60, "profile": "fast"},
    {"code": "MNM-002", "name": "Teh Botol Sosro 450ml", "category": "Minuman", "buy_price": 4200, "sell_price": 5500, "min_stock": 30, "lead_time_days": 2, "base_demand": 28, "profile": "fast"},
    {"code": "MNM-003", "name": "Kopi Kapal Api Spesial Sachet", "category": "Minuman", "buy_price": 1500, "sell_price": 2000, "min_stock": 40, "lead_time_days": 2, "base_demand": 30, "profile": "reorder_soon"},
    {"code": "MNM-004", "name": "Susu UHT Ultra Milk Cokelat 250ml", "category": "Minuman", "buy_price": 6000, "sell_price": 7500, "min_stock": 25, "lead_time_days": 2, "base_demand": 24, "profile": "medium"},
    {"code": "MNM-005", "name": "Teh Kotak Melati 300ml", "category": "Minuman", "buy_price": 3800, "sell_price": 5000, "min_stock": 20, "lead_time_days": 2, "base_demand": 19, "profile": "medium"},

    # 3. Sembako (5 items)
    {"code": "SBK-001", "name": "Beras Raja Platinum 5kg", "category": "Sembako", "buy_price": 65000, "sell_price": 75000, "min_stock": 15, "lead_time_days": 4, "base_demand": 12, "profile": "stockout_history"},
    {"code": "SBK-002", "name": "Minyak Goreng Bimoli 1L", "category": "Sembako", "buy_price": 16000, "sell_price": 19000, "min_stock": 25, "lead_time_days": 3, "base_demand": 25, "profile": "reorder_soon"},
    {"code": "SBK-003", "name": "Gula Pasir Gulaku 1kg", "category": "Sembako", "buy_price": 15000, "sell_price": 18000, "min_stock": 20, "lead_time_days": 3, "base_demand": 18, "profile": "medium"},
    {"code": "SBK-004", "name": "Telur Ayam Negeri 1kg", "category": "Sembako", "buy_price": 24000, "sell_price": 28500, "min_stock": 25, "lead_time_days": 2, "base_demand": 26, "profile": "fast"},
    {"code": "SBK-005", "name": "Tepung Terigu Segitiga Biru 1kg", "category": "Sembako", "buy_price": 11000, "sell_price": 13500, "min_stock": 15, "lead_time_days": 3, "base_demand": 12, "profile": "medium"},

    # 4. Snack (5 items)
    {"code": "SNK-001", "name": "Chitato Sapi Panggang 68g", "category": "Snack", "buy_price": 9500, "sell_price": 12000, "min_stock": 15, "lead_time_days": 3, "base_demand": 16, "profile": "medium"},
    {"code": "SNK-002", "name": "Oreo Vanilla Roll 133g", "category": "Snack", "buy_price": 8200, "sell_price": 10500, "min_stock": 15, "lead_time_days": 3, "base_demand": 15, "profile": "medium"},
    {"code": "SNK-003", "name": "Wafer Tango Cokelat 110g", "category": "Snack", "buy_price": 6800, "sell_price": 8500, "min_stock": 15, "lead_time_days": 2, "base_demand": 14, "profile": "medium"},
    {"code": "SNK-004", "name": "Permen Kopiko Sak", "category": "Snack", "buy_price": 650, "sell_price": 1000, "min_stock": 40, "lead_time_days": 2, "base_demand": 22, "profile": "medium"},
    {"code": "SNK-005", "name": "Biskuit Roma Kelapa 300g", "category": "Snack", "buy_price": 10500, "sell_price": 13000, "min_stock": 15, "lead_time_days": 3, "base_demand": 8, "profile": "slow_moving_2"},

    # 5. Kebutuhan Rumah (6 items)
    {"code": "KRT-001", "name": "Sabun Mandi Lifebuoy Total 10", "category": "Kebutuhan Rumah", "buy_price": 3800, "sell_price": 4800, "min_stock": 20, "lead_time_days": 3, "base_demand": 16, "profile": "medium"},
    {"code": "KRT-002", "name": "Sabun Cuci Sunlight Jeruk Nipis 400ml", "category": "Kebutuhan Rumah", "buy_price": 7800, "sell_price": 9500, "min_stock": 20, "lead_time_days": 3, "base_demand": 17, "profile": "medium"},
    {"code": "KRT-003", "name": "Sampo Pantene Renteng Sachet", "category": "Kebutuhan Rumah", "buy_price": 800, "sell_price": 1200, "min_stock": 50, "lead_time_days": 2, "base_demand": 28, "profile": "medium"},
    {"code": "KRT-004", "name": "Pasta Gigi Pepsodent Fresh Cool 120g", "category": "Kebutuhan Rumah", "buy_price": 11500, "sell_price": 14500, "min_stock": 15, "lead_time_days": 4, "base_demand": 10, "profile": "medium"},
    {"code": "KRT-005", "name": "Tisu Wajah Paseo Smart 250s", "category": "Kebutuhan Rumah", "buy_price": 13500, "sell_price": 16500, "min_stock": 15, "lead_time_days": 4, "base_demand": 9, "profile": "medium"},
    {"code": "KRT-006", "name": "Detergen Rinso Anti Noda 770g", "category": "Kebutuhan Rumah", "buy_price": 19000, "sell_price": 23500, "min_stock": 15, "lead_time_days": 3, "base_demand": 14, "profile": "medium"},

    # 6. Rokok & Lainnya (5 items)
    {"code": "ROK-001", "name": "Rokok Sampoerna A Mild 16", "category": "Rokok & Lainnya", "buy_price": 32000, "sell_price": 36500, "min_stock": 30, "lead_time_days": 2, "base_demand": 38, "profile": "reorder_soon"},
    {"code": "ROK-002", "name": "Rokok Gudang Garam Surya 16", "category": "Rokok & Lainnya", "buy_price": 28500, "sell_price": 33000, "min_stock": 25, "lead_time_days": 2, "base_demand": 32, "profile": "fast"},
    {"code": "ROK-003", "name": "Rokok Djarum Super 12", "category": "Rokok & Lainnya", "buy_price": 21500, "sell_price": 25000, "min_stock": 20, "lead_time_days": 2, "base_demand": 25, "profile": "fast"},
    {"code": "ROK-004", "name": "Baterai ABC Alkaline AA Isi 2", "category": "Rokok & Lainnya", "buy_price": 12500, "sell_price": 15500, "min_stock": 10, "lead_time_days": 5, "base_demand": 4, "profile": "slow_moving_1"},
    {"code": "ROK-005", "name": "Korek Api Gas Tokai Original", "category": "Rokok & Lainnya", "buy_price": 3200, "sell_price": 4500, "min_stock": 25, "lead_time_days": 3, "base_demand": 20, "profile": "medium"},
]

USERS_DEFAULT = [
    {"username": "admin", "password": "admin123", "role": "admin"},
    {"username": "kasir1", "password": "kasir123", "role": "kasir"},
    {"username": "kasir2", "password": "kasir123", "role": "kasir"},
]


def calculate_cash_payment(total: float, rng: random.Random) -> float:
    """Simulasi uang tunai yang dibayar pembeli (kelipatan pecahan rupiah wajar)."""
    if total <= 0:
        return 0.0
    denominations = [2000, 5000, 10000, 20000, 50000, 100000]
    for denom in denominations:
        if denom >= total:
            if rng.random() < 0.65:
                return float(denom)
    multiplier = 50000 if total < 200000 else 100000
    paid = float(int(np.ceil(total / multiplier) * multiplier))
    return paid


def generate_all_data(
    target_date: Optional[date] = None,
    days: int = 90,
    seed: int = 42,
    db_path: Optional[str] = None,
    save_csv: bool = True,
) -> Dict[str, pd.DataFrame]:
    """
    Membuat seluruh dataset dummy (users, products, transactions, transaction_items, stock_in)
    dengan pola musiman dan 6 kasus uji khusus.
    """
    rng = random.Random(seed)
    np_rng = np.random.default_rng(seed)

    end_date = target_date or date.today()
    start_date = end_date - timedelta(days=days - 1)

    # 1. Tabel Users
    users_data = []
    for idx, u in enumerate(USERS_DEFAULT, start=1):
        users_data.append({
            "id": idx,
            "username": u["username"],
            "password_hash": hash_password(u["password"]),
            "role": u["role"],
        })
    df_users = pd.DataFrame(users_data)

    # Inisialisasi Produk
    products_map = {}
    for idx, p in enumerate(PRODUCT_DEFINITIONS, start=1):
        p_copy = dict(p)
        p_copy["id"] = idx
        p_copy["sold_total"] = 0
        p_copy["stock_in_total"] = 0
        products_map[idx] = p_copy

    # 2. Pembuatan Transaksi Harian (90 Hari)
    transactions = []
    transaction_items = []
    stock_in_records = []

    tx_id_counter = 1
    ti_id_counter = 1
    si_id_counter = 1

    cashier_ids = [u["id"] for u in users_data if u["role"] == "kasir"] or [1]
    running_stock = {p_id: 100 for p_id in products_map}

    # Jadwal restok awal pada start_date (cukup agar produk normal tidak kehabisan stok mendadak)
    for p_id, p in products_map.items():
        init_restock = max(120, int(p["base_demand"] * 24))
        stock_in_records.append({
            "id": si_id_counter,
            "product_id": p_id,
            "qty": init_restock,
            "datetime": f"{start_date} 06:00:00",
            "note": "Stok awal pembukaan sistem",
        })
        si_id_counter += 1
        running_stock[p_id] = init_restock
        p["stock_in_total"] += init_restock

    current_dt = start_date
    day_idx = 0

    while current_dt <= end_date:
        days_from_end = (end_date - current_dt).days
        is_weekend = current_dt.weekday() >= 5
        day_of_month = current_dt.day
        is_payday_window = (day_of_month >= 25 or day_of_month <= 2)

        weekend_mult = 1.40 if is_weekend else 1.0
        payday_mult = 1.25 if is_payday_window else 1.0
        growth_trend = 1.0 + (day_idx / days) * 0.08
        multiplier = weekend_mult * payday_mult * growth_trend

        # Restok berkala setiap 9 hari (sesuai jadwal 7-14 hari, mencukupi permintaan puncak)
        if day_idx > 0 and day_idx % 9 == 0:
            for p_id, p in products_map.items():
                prof = p.get("profile", "")
                if prof in ("slow_moving_1", "slow_moving_2"):
                    continue
                if prof == "new_product" and days_from_end > 12:
                    continue
                restock_qty = max(30, int(p["base_demand"] * 18 * rng.uniform(0.95, 1.10)))
                stock_in_records.append({
                    "id": si_id_counter,
                    "product_id": p_id,
                    "qty": restock_qty,
                    "datetime": f"{current_dt} 06:15:00",
                    "note": f"Pengiriman rutin supplier (Lead Time {p['lead_time_days']}h)",
                })
                si_id_counter += 1
                running_stock[p_id] += restock_qty
                p["stock_in_total"] += restock_qty

        # Kasus uji 5: Beras stockout selama 4 hari
        is_rice_stockout = (42 <= days_from_end <= 45)

        hour_weights = [
            0, 0, 0, 0, 0, 0, 0,
            8, 9, 8,
            4, 5,
            10, 10,
            5, 6,
            10, 11, 10, 9,
            6, 3, 0, 0
        ]
        hour_probs = np.array(hour_weights) / sum(hour_weights)

        # Hitung permintaan harian realistis per barang (pola musiman jelas + variasi wajar)
        daily_chunks = []
        for p_id, p in products_map.items():
            prof = p.get("profile", "")

            if prof == "slow_moving_1" and days_from_end <= 45:
                continue
            if prof == "slow_moving_2" and days_from_end <= 35:
                continue
            if prof == "new_product" and days_from_end > 12:
                continue
            if prof == "stockout_history" and is_rice_stockout:
                continue
            if running_stock[p_id] <= 0:
                continue

            expected_qty = float(p["base_demand"]) * multiplier
            if is_payday_window and p["category"] == "Sembako":
                expected_qty *= 1.15

            # Kombinasi noise ringan yang realistis (Poisson skala kecil + Gaussian 4%)
            noise_factor = float(np_rng.normal(loc=1.0, scale=0.04))
            poisson_delta = int(np_rng.poisson(max(0.2, expected_qty * 0.05))) - int(round(expected_qty * 0.05))
            target_qty = int(round(expected_qty * noise_factor)) + poisson_delta
            target_qty = max(1, min(target_qty, running_stock[p_id]))

            # Pecah target_qty menjadi item keranjang (1-4 unit per transaksi)
            rem = target_qty
            while rem > 0:
                max_q = min(4, rem)
                q = rng.choices(range(1, max_q + 1), weights=[45, 30, 15, 10][:max_q])[0]
                daily_chunks.append((p_id, q))
                rem -= q

        if not daily_chunks:
            current_dt += timedelta(days=1)
            day_idx += 1
            continue

        rng.shuffle(daily_chunks)

        # Target jumlah transaksi harian 125-245 (tergantung keramaian hari)
        base_tx_count = int(np_rng.normal(loc=155 * multiplier, scale=10))
        base_tx_count = max(125, min(245, base_tx_count))
        # Pastikan cukup item agar tidak ada transaksi kosong, dan maksimal 8 item per transaksi
        n_tx = min(base_tx_count, len(daily_chunks))
        n_tx = max(n_tx, int(np.ceil(len(daily_chunks) / 8)))

        baskets = [[] for _ in range(n_tx)]
        basket_pids = [set() for _ in range(n_tx)]

        # Isi minimal 1 item ke setiap keranjang terlebih dahulu
        for idx_b in range(n_tx):
            pid, q = daily_chunks.pop()
            baskets[idx_b].append((pid, q))
            basket_pids[idx_b].add(pid)

        # Distribusikan sisa item ke keranjang (maksimal 8 item berbeda per transaksi)
        for pid, q in daily_chunks:
            placed = False
            for _ in range(15):
                b_idx = rng.randrange(n_tx)
                if len(baskets[b_idx]) < 8 and pid not in basket_pids[b_idx]:
                    baskets[b_idx].append((pid, q))
                    basket_pids[b_idx].add(pid)
                    placed = True
                    break
            if not placed:
                # Gabungkan ke keranjang yang sudah punya produk tersebut atau buat transaksi baru
                for b_idx in range(n_tx):
                    if pid in basket_pids[b_idx]:
                        baskets[b_idx] = [(ep, eq + q if ep == pid else eq) for ep, eq in baskets[b_idx]]
                        placed = True
                        break
                if not placed:
                    baskets.append([(pid, q)])
                    basket_pids.append({pid})

        for basket in baskets:
            tx_hour = int(np_rng.choice(24, p=hour_probs))
            tx_minute = rng.randint(0, 59)
            tx_second = rng.randint(0, 59)
            tx_time_str = f"{current_dt} {tx_hour:02d}:{tx_minute:02d}:{tx_second:02d}"
            cashier_id = rng.choice(cashier_ids)

            tx_total = 0.0
            tx_item_rows = []
            for pid, qty in basket:
                if running_stock[pid] < qty:
                    qty = running_stock[pid]
                if qty <= 0:
                    continue
                prod = products_map[pid]
                price = float(prod["sell_price"])
                subtotal = qty * price

                running_stock[pid] -= qty
                prod["sold_total"] += qty
                tx_total += subtotal

                tx_item_rows.append({
                    "id": ti_id_counter,
                    "transaction_id": tx_id_counter,
                    "product_id": pid,
                    "qty": qty,
                    "price": price,
                })
                ti_id_counter += 1

            if not tx_item_rows:
                continue

            paid = calculate_cash_payment(tx_total, rng)
            change = paid - tx_total

            transactions.append({
                "id": tx_id_counter,
                "datetime": tx_time_str,
                "cashier_id": cashier_id,
                "total": tx_total,
                "paid": paid,
                "change": change,
            })
            transaction_items.extend(tx_item_rows)
            tx_id_counter += 1

        current_dt += timedelta(days=1)
        day_idx += 1

    # 3. Kasus Uji Khusus
    critical_cases = {1: 4, 5: 6, 13: 5}
    reorder_ids = {11, 26, 7}

    for p_id, p in products_map.items():
        sold = p["sold_total"]
        avg_daily_sold = sold / max(1, days)
        lt_demand_actual = p["lead_time_days"] * avg_daily_sold
        if p_id in critical_cases:
            target_stock = critical_cases[p_id]
        elif p_id in reorder_ids:
            target_stock = int(round(lt_demand_actual + p["min_stock"] * 0.5))
        elif p.get("profile") in ("slow_moving_1", "slow_moving_2"):
            target_stock = 15
        else:
            target_stock = int((lt_demand_actual + p["min_stock"]) * rng.uniform(1.3, 1.8))

        diff = (target_stock + sold) - p["stock_in_total"]
        if diff != 0:
            stock_in_records.append({
                "id": si_id_counter,
                "product_id": p_id,
                "qty": abs(diff) if diff > 0 else 10,
                "datetime": f"{start_date + timedelta(days=2)} 08:00:00",
                "note": "Penyesuaian stok masuk batch awal",
            })
            si_id_counter += 1
            if diff > 0:
                p["stock_in_total"] += diff

        p["final_stock"] = target_stock

    products_list = []
    for p_id, p in products_map.items():
        products_list.append({
            "id": p["id"],
            "code": p["code"],
            "name": p["name"],
            "category": p["category"],
            "buy_price": p["buy_price"],
            "sell_price": p["sell_price"],
            "stock": p["final_stock"],
            "min_stock": p["min_stock"],
            "lead_time_days": p["lead_time_days"],
        })
    df_products = pd.DataFrame(products_list)
    df_transactions = pd.DataFrame(transactions)
    df_transaction_items = pd.DataFrame(transaction_items)
    df_stock_in = pd.DataFrame(stock_in_records)

    if save_csv:
        os.makedirs(DATA_DIR, exist_ok=True)
        df_users.to_csv(os.path.join(DATA_DIR, "users.csv"), index=False)
        df_products.to_csv(os.path.join(DATA_DIR, "products.csv"), index=False)
        df_transactions.to_csv(os.path.join(DATA_DIR, "transactions.csv"), index=False)
        df_transaction_items.to_csv(os.path.join(DATA_DIR, "transaction_items.csv"), index=False)
        df_stock_in.to_csv(os.path.join(DATA_DIR, "stock_in.csv"), index=False)

    if db_path is not None:
        load_dfs_to_db(df_users, df_products, df_transactions, df_transaction_items, df_stock_in, db_path)

    return {
        "users": df_users,
        "products": df_products,
        "transactions": df_transactions,
        "transaction_items": df_transaction_items,
        "stock_in": df_stock_in,
    }


def load_dfs_to_db(
    df_users: pd.DataFrame,
    df_products: pd.DataFrame,
    df_transactions: pd.DataFrame,
    df_transaction_items: pd.DataFrame,
    df_stock_in: pd.DataFrame,
    db_path: str,
) -> None:
    """Menulis DataFrames ke dalam tabel-tabel SQLite secara atomik."""
    reset_database(db_path)
    conn = get_db_connection(db_path)
    try:
        with conn:
            conn.execute("PRAGMA foreign_keys = OFF;")
            df_users.to_sql("users", conn, if_exists="append", index=False)
            df_products.to_sql("products", conn, if_exists="append", index=False)
            df_transactions.to_sql("transactions", conn, if_exists="append", index=False)
            df_transaction_items.to_sql("transaction_items", conn, if_exists="append", index=False)
            df_stock_in.to_sql("stock_in", conn, if_exists="append", index=False)
            conn.execute("PRAGMA foreign_keys = ON;")
    finally:
        conn.close()


def load_csv_to_db(db_path: Optional[str] = None) -> bool:
    """
    Memuat dataset dari folder data/*.csv ke SQLite jika database masih kosong.
    """
    path = db_path or DEFAULT_DB_PATH
    init_db(path)
    if not is_database_empty(path):
        return False

    required_files = ["users.csv", "products.csv", "transactions.csv", "transaction_items.csv", "stock_in.csv"]
    for f in required_files:
        fp = os.path.join(DATA_DIR, f)
        if not os.path.exists(fp):
            generate_all_data(db_path=path, save_csv=True)
            return True

    df_users = pd.read_csv(os.path.join(DATA_DIR, "users.csv"))
    df_products = pd.read_csv(os.path.join(DATA_DIR, "products.csv"))
    df_transactions = pd.read_csv(os.path.join(DATA_DIR, "transactions.csv"))
    df_transaction_items = pd.read_csv(os.path.join(DATA_DIR, "transaction_items.csv"))
    df_stock_in = pd.read_csv(os.path.join(DATA_DIR, "stock_in.csv"))

    load_dfs_to_db(df_users, df_products, df_transactions, df_transaction_items, df_stock_in, path)
    return True


def reset_and_reload_dummy_data(db_path: Optional[str] = None) -> Dict[str, Any]:
    """Admin function: Regenerate dataset dummy dengan seed 42 dan timpa database SQLite."""
    path = db_path or DEFAULT_DB_PATH
    data = generate_all_data(seed=42, db_path=path, save_csv=True)
    summary = validate_dummy_dataset(db_path=path, data_dict=data)
    return summary


def validate_dummy_dataset(
    db_path: Optional[str] = None,
    data_dict: Optional[Dict[str, pd.DataFrame]] = None,
) -> Dict[str, Any]:
    """Validasi integritas dataset dummy."""
    if data_dict is not None:
        df_p = data_dict["products"]
        df_t = data_dict["transactions"]
        df_ti = data_dict["transaction_items"]
        df_si = data_dict["stock_in"]
    else:
        path = db_path or DEFAULT_DB_PATH
        conn = get_db_connection(path)
        try:
            df_p = pd.read_sql("SELECT * FROM products", conn)
            df_t = pd.read_sql("SELECT * FROM transactions", conn)
            df_ti = pd.read_sql("SELECT * FROM transaction_items", conn)
            df_si = pd.read_sql("SELECT * FROM stock_in", conn)
        finally:
            conn.close()

    errors = []

    neg_stock = df_p[df_p["stock"] < 0]
    if len(neg_stock) > 0:
        errors.append(f"Terdapat {len(neg_stock)} produk dengan stok negatif!")

    t_ids_in_items = set(df_ti["transaction_id"].unique())
    all_t_ids = set(df_t["id"].unique())
    orphan_txs = all_t_ids - t_ids_in_items
    if orphan_txs:
        errors.append(f"Terdapat {len(orphan_txs)} transaksi tanpa item detail!")

    item_sums = df_ti.groupby("transaction_id").apply(lambda g: (g["qty"] * g["price"]).sum()).reset_index()
    item_sums.columns = ["id", "calculated_total"]
    merged_t = pd.merge(df_t, item_sums, on="id", how="left")
    diff = np.abs(merged_t["total"] - merged_t["calculated_total"])
    inconsistent_totals = diff[diff > 0.01]
    if len(inconsistent_totals) > 0:
        errors.append(f"Terdapat {len(inconsistent_totals)} transaksi dengan total tidak cocok dengan item!")

    paid_insufficient = merged_t[merged_t["paid"] < merged_t["total"]]
    if len(paid_insufficient) > 0:
        errors.append(f"Terdapat {len(paid_insufficient)} transaksi di mana paid < total!")

    change_diff = np.abs((merged_t["paid"] - merged_t["total"]) - merged_t["change"])
    inconsistent_change = change_diff[change_diff > 0.01]
    if len(inconsistent_change) > 0:
        errors.append(f"Terdapat {len(inconsistent_change)} transaksi dengan uang kembalian tidak akurat!")

    if errors:
        raise ValueError("Validasi dataset gagal:\n" + "\n".join(errors))

    total_tx = len(df_t)
    total_revenue = df_t["total"].sum()

    df_t_copy = df_t.copy()
    df_t_copy["month"] = pd.to_datetime(df_t_copy["datetime"]).dt.to_period("M").astype(str)
    monthly_rev = df_t_copy.groupby("month")["total"].sum().to_dict()

    top_items = df_ti.groupby("product_id")["qty"].sum().reset_index()
    top_items = pd.merge(top_items, df_p[["id", "name"]], left_on="product_id", right_on="id")
    top_5 = top_items.sort_values(by="qty", ascending=False).head(5)[["name", "qty"]].to_dict(orient="records")

    max_dt = pd.to_datetime(df_t["datetime"]).max()
    cutoff_30d = max_dt - pd.Timedelta(days=30)
    recent_tx_ids = set(df_t[pd.to_datetime(df_t["datetime"]) >= cutoff_30d]["id"])
    recent_pids = set(df_ti[df_ti["transaction_id"].isin(recent_tx_ids)]["product_id"])
    all_pids = set(df_p["id"])
    slow_moving_pids = all_pids - recent_pids
    slow_moving_names = df_p[df_p["id"].isin(slow_moving_pids)]["name"].tolist()

    first_tx_per_prod = pd.merge(df_ti, df_t[["id", "datetime"]], left_on="transaction_id", right_on="id")
    first_dt_per_prod = first_tx_per_prod.groupby("product_id")["datetime"].min()
    new_products = []
    for pid, fdt in first_dt_per_prod.items():
        if pd.to_datetime(fdt) >= cutoff_30d:
            pname = df_p[df_p["id"] == pid]["name"].values[0]
            new_products.append(pname)

    daily_sales = df_ti.groupby(["product_id"]).agg(total_qty=("qty", "sum")).reset_index()
    daily_sales["avg_daily"] = daily_sales["total_qty"] / 90.0
    merged_status = pd.merge(df_p, daily_sales, left_on="id", right_on="product_id", how="left").fillna(0)
    merged_status["lt_demand"] = merged_status["lead_time_days"] * merged_status["avg_daily"]
    merged_status["reorder_point"] = merged_status["lt_demand"] + merged_status["min_stock"]

    kritis_count = len(merged_status[merged_status["stock"] < merged_status["lt_demand"]])
    reorder_count = len(merged_status[(merged_status["stock"] >= merged_status["lt_demand"]) & (merged_status["stock"] < merged_status["reorder_point"])])
    aman_count = len(merged_status[merged_status["stock"] >= merged_status["reorder_point"]])

    summary = {
        "status": "VALID",
        "total_transaksi": total_tx,
        "total_omzet": total_revenue,
        "omzet_per_bulan": monthly_rev,
        "top_5_terlaris": top_5,
        "slow_moving_count": len(slow_moving_names),
        "slow_moving_items": slow_moving_names,
        "new_products_count": len(new_products),
        "new_products": new_products,
        "status_stok": {
            "kritis": kritis_count,
            "segera_restok": reorder_count,
            "aman": aman_count,
        },
    }
    return summary


if __name__ == "__main__":
    print("Mulai pembuatan dataset dummy 90 hari...")
    data = generate_all_data(seed=42, db_path=DEFAULT_DB_PATH, save_csv=True)
    summary = validate_dummy_dataset(DEFAULT_DB_PATH, data_dict=data)
    print("\n--- HASIL VALIDASI DATASET DUMMY ---")
    print(f"Status Validasi : {summary['status']}")
    print(f"Total Transaksi : {summary['total_transaksi']:,}")
    print(f"Total Omzet     : {format_rupiah(summary['total_omzet'])}")
