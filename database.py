"""
Modul Basis Data SQLite untuk Kasir Pintar.
Menangani skema tabel, CRUD produk, otentikasi pengguna dengan bcrypt,
dan pemrosesan transaksi penjualan secara atomik (ACID).
"""

import sqlite3
from typing import Any, Dict, List, Optional, Tuple
from datetime import datetime
import bcrypt

DEFAULT_DB_PATH = "kasir_pintar.db"


def format_rupiah(amount: float) -> str:
    """Format angka menjadi representasi mata uang Rupiah (contoh: Rp 15.000)."""
    val = round(amount)
    return f"Rp {val:,.0f}".replace(",", ".")


def hash_password(password: str) -> str:
    """Hash password teks biasa menggunakan bcrypt."""
    salt = bcrypt.gensalt()
    return bcrypt.hashpw(password.encode("utf-8"), salt).decode("utf-8")


def verify_password(password: str, hashed: str) -> bool:
    """Verifikasi kecocokan password teks biasa dengan hash bcrypt."""
    try:
        return bcrypt.checkpw(password.encode("utf-8"), hashed.encode("utf-8"))
    except Exception:
        return False


def get_db_connection(db_path: Optional[str] = None) -> sqlite3.Connection:
    """Membuka koneksi ke basis data SQLite dengan pengaktifan Foreign Keys."""
    path = db_path or DEFAULT_DB_PATH
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


def init_db(db_path: Optional[str] = None) -> None:
    """Inisialisasi tabel basis data jika belum tersedia."""
    conn = get_db_connection(db_path)
    with conn:
        conn.executescript("""
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT UNIQUE NOT NULL,
                password_hash TEXT NOT NULL,
                role TEXT NOT NULL CHECK(role IN ('admin', 'kasir'))
            );

            CREATE TABLE IF NOT EXISTS products (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                code TEXT UNIQUE NOT NULL,
                name TEXT NOT NULL,
                category TEXT NOT NULL,
                buy_price REAL NOT NULL,
                sell_price REAL NOT NULL,
                stock INTEGER NOT NULL DEFAULT 0 CHECK(stock >= 0),
                min_stock INTEGER NOT NULL DEFAULT 5,
                lead_time_days INTEGER NOT NULL DEFAULT 2
            );

            CREATE TABLE IF NOT EXISTS transactions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                datetime TEXT NOT NULL,
                cashier_id INTEGER NOT NULL REFERENCES users(id),
                total REAL NOT NULL,
                paid REAL NOT NULL,
                change REAL NOT NULL
            );

            CREATE TABLE IF NOT EXISTS transaction_items (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                transaction_id INTEGER NOT NULL REFERENCES transactions(id) ON DELETE CASCADE,
                product_id INTEGER NOT NULL REFERENCES products(id),
                qty INTEGER NOT NULL CHECK(qty > 0),
                price REAL NOT NULL
            );

            CREATE TABLE IF NOT EXISTS stock_in (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                product_id INTEGER NOT NULL REFERENCES products(id),
                qty INTEGER NOT NULL CHECK(qty > 0),
                datetime TEXT NOT NULL,
                note TEXT
            );

            CREATE TABLE IF NOT EXISTS model_evaluation (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                evaluation_date TEXT NOT NULL,
                product_id INTEGER,
                model_name TEXT NOT NULL,
                mae REAL NOT NULL,
                rmse REAL NOT NULL,
                wape REAL NOT NULL,
                test_days INTEGER NOT NULL
            );

            CREATE INDEX IF NOT EXISTS idx_products_code ON products(code);
            CREATE INDEX IF NOT EXISTS idx_transactions_datetime ON transactions(datetime);
            CREATE INDEX IF NOT EXISTS idx_transaction_items_tx ON transaction_items(transaction_id);
            CREATE INDEX IF NOT EXISTS idx_transaction_items_prod ON transaction_items(product_id);
            CREATE INDEX IF NOT EXISTS idx_modeval_prod ON model_evaluation(product_id);
        """)
    conn.close()


def save_model_evaluations(eval_rows: List[Dict[str, Any]], db_path: Optional[str] = None) -> None:
    """Menyimpan hasil backtesting evaluasi model ke tabel model_evaluation."""
    conn = get_db_connection(db_path)
    try:
        with conn:
            cur = conn.cursor()
            for r in eval_rows:
                cur.execute(
                    """
                    INSERT INTO model_evaluation (evaluation_date, product_id, model_name, mae, rmse, wape, test_days)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        r["evaluation_date"],
                        r["product_id"],
                        r["model_name"],
                        float(r["mae"]),
                        float(r["rmse"]),
                        float(r["wape"]),
                        int(r["test_days"]),
                    ),
                )
    finally:
        conn.close()


def get_best_model_per_product(db_path: Optional[str] = None) -> Dict[int, str]:
    """
    Mengambil model dengan WAPE terendah per produk berdasarkan evaluasi terbaru.
    Mengembalikan dict {product_id: best_model_name}.
    """
    conn = get_db_connection(db_path)
    try:
        cur = conn.cursor()
        query = """
            SELECT product_id, model_name, wape
            FROM model_evaluation
            WHERE product_id IS NOT NULL AND product_id > 0
            ORDER BY product_id, wape ASC
        """
        rows = cur.execute(query).fetchall()
        best_models = {}
        for r in rows:
            pid = r["product_id"]
            if pid not in best_models:
                best_models[pid] = r["model_name"]
        return best_models
    finally:
        conn.close()


def get_model_evaluations(db_path: Optional[str] = None) -> List[Dict[str, Any]]:
    """Mengambil riwayat evaluasi model dari tabel model_evaluation."""
    conn = get_db_connection(db_path)
    try:
        cur = conn.cursor()
        cur.execute("SELECT * FROM model_evaluation ORDER BY id DESC")
        return [dict(r) for r in cur.fetchall()]
    finally:
        conn.close()


def create_user(username: str, password: str, role: str, db_path: Optional[str] = None) -> int:
    """Menambahkan pengguna baru ke tabel users."""
    if role not in ("admin", "kasir"):
        raise ValueError("Peran pengguna harus 'admin' atau 'kasir'.")
    pw_hash = hash_password(password)
    conn = get_db_connection(db_path)
    try:
        with conn:
            cursor = conn.cursor()
            cursor.execute(
                "INSERT INTO users (username, password_hash, role) VALUES (?, ?, ?)",
                (username.strip(), pw_hash, role),
            )
            return cursor.lastrowid
    finally:
        conn.close()


def get_user_by_username(username: str, db_path: Optional[str] = None) -> Optional[Dict[str, Any]]:
    """Mencari pengguna berdasarkan nama pengguna."""
    conn = get_db_connection(db_path)
    try:
        cur = conn.cursor()
        cur.execute("SELECT id, username, password_hash, role FROM users WHERE username = ?", (username.strip(),))
        row = cur.fetchone()
        return dict(row) if row else None
    finally:
        conn.close()


def authenticate_user(username: str, password: str, db_path: Optional[str] = None) -> Optional[Dict[str, Any]]:
    """Memvalidasi kredensial login pengguna."""
    user = get_user_by_username(username, db_path)
    if not user:
        return None
    if verify_password(password, user["password_hash"]):
        return {
            "id": user["id"],
            "username": user["username"],
            "role": user["role"],
        }
    return None


def get_all_products(db_path: Optional[str] = None) -> List[Dict[str, Any]]:
    """Mengambil semua produk dari basis data."""
    conn = get_db_connection(db_path)
    try:
        cur = conn.cursor()
        cur.execute("SELECT * FROM products ORDER BY category ASC, name ASC")
        return [dict(row) for row in cur.fetchall()]
    finally:
        conn.close()


def get_product_by_id(product_id: int, db_path: Optional[str] = None) -> Optional[Dict[str, Any]]:
    """Mencari satu produk berdasarkan id."""
    conn = get_db_connection(db_path)
    try:
        cur = conn.cursor()
        cur.execute("SELECT * FROM products WHERE id = ?", (product_id,))
        row = cur.fetchone()
        return dict(row) if row else None
    finally:
        conn.close()


def get_product_by_code(code: str, db_path: Optional[str] = None) -> Optional[Dict[str, Any]]:
    """Mencari satu produk berdasarkan kode."""
    conn = get_db_connection(db_path)
    try:
        cur = conn.cursor()
        cur.execute("SELECT * FROM products WHERE code = ?", (code.strip(),))
        row = cur.fetchone()
        return dict(row) if row else None
    finally:
        conn.close()


def create_product(
    code: str,
    name: str,
    category: str,
    buy_price: float,
    sell_price: float,
    stock: int = 0,
    min_stock: int = 5,
    lead_time_days: int = 2,
    db_path: Optional[str] = None,
) -> int:
    """Menambahkan produk baru."""
    if buy_price < 0 or sell_price < 0:
        raise ValueError("Harga beli dan harga jual tidak boleh negatif.")
    if stock < 0:
        raise ValueError("Stok awal tidak boleh negatif.")
    if min_stock < 0 or lead_time_days < 1:
        raise ValueError("Stok minimum >= 0 dan lead time minimal 1 hari.")

    conn = get_db_connection(db_path)
    try:
        with conn:
            cur = conn.cursor()
            cur.execute(
                """
                INSERT INTO products (code, name, category, buy_price, sell_price, stock, min_stock, lead_time_days)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (code.strip(), name.strip(), category.strip(), buy_price, sell_price, stock, min_stock, lead_time_days),
            )
            return cur.lastrowid
    finally:
        conn.close()


def update_product(
    product_id: int,
    code: str,
    name: str,
    category: str,
    buy_price: float,
    sell_price: float,
    stock: int,
    min_stock: int,
    lead_time_days: int,
    db_path: Optional[str] = None,
) -> None:
    """Memperbarui informasi produk yang sudah ada."""
    if buy_price < 0 or sell_price < 0 or stock < 0:
        raise ValueError("Harga dan stok tidak boleh negatif.")
    if lead_time_days < 1:
        raise ValueError("Lead time minimal 1 hari.")

    conn = get_db_connection(db_path)
    try:
        with conn:
            cur = conn.cursor()
            cur.execute(
                """
                UPDATE products
                SET code = ?, name = ?, category = ?, buy_price = ?, sell_price = ?,
                    stock = ?, min_stock = ?, lead_time_days = ?
                WHERE id = ?
                """,
                (code.strip(), name.strip(), category.strip(), buy_price, sell_price, stock, min_stock, lead_time_days, product_id),
            )
    finally:
        conn.close()


def delete_product(product_id: int, db_path: Optional[str] = None) -> None:
    """Menghapus produk dari basis data."""
    conn = get_db_connection(db_path)
    try:
        with conn:
            cur = conn.cursor()
            cur.execute("DELETE FROM products WHERE id = ?", (product_id,))
    finally:
        conn.close()


def add_stock(
    product_id: int,
    qty: int,
    note: str = "",
    datetime_str: Optional[str] = None,
    db_path: Optional[str] = None,
) -> None:
    """Menambah stok produk dan mencatat riwayat ke tabel stock_in."""
    if qty <= 0:
        raise ValueError("Jumlah stok masuk harus lebih besar dari 0.")
    dt = datetime_str or datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    conn = get_db_connection(db_path)
    try:
        with conn:
            cur = conn.cursor()
            cur.execute("SELECT id, stock FROM products WHERE id = ?", (product_id,))
            row = cur.fetchone()
            if not row:
                raise ValueError(f"Produk dengan ID {product_id} tidak ditemukan.")

            cur.execute(
                "INSERT INTO stock_in (product_id, qty, datetime, note) VALUES (?, ?, ?, ?)",
                (product_id, qty, dt, note.strip()),
            )
            cur.execute(
                "UPDATE products SET stock = stock + ? WHERE id = ?",
                (qty, product_id),
            )
    finally:
        conn.close()


def process_transaction(
    cashier_id: int,
    items: List[Dict[str, Any]],
    paid: float,
    datetime_str: Optional[str] = None,
    db_path: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Memproses transaksi penjualan secara atomik:
    1. Validasi keranjang belanja (tidak boleh kosong).
    2. Cek kecukupan stok seluruh item. Jika ada yang kurang -> tolak & rollback.
    3. Hitung total belanja.
    4. Cek uang bayar >= total. Jika kurang -> tolak & rollback.
    5. Hitung uang kembalian.
    6. Simpan header transaksi dan rincian item transaksi.
    7. Kurangi stok produk secara langsung.
    """
    if not items:
        raise ValueError("Keranjang belanja tidak boleh kosong.")

    conn = get_db_connection(db_path)
    try:
        with conn:
            cur = conn.cursor()

            # 1. Validasi user kasir
            cur.execute("SELECT id FROM users WHERE id = ?", (cashier_id,))
            if not cur.fetchone():
                raise ValueError(f"Kasir dengan ID {cashier_id} tidak valid.")

            # 2. Periksa ketersediaan stok tiap produk
            total = 0.0
            validated_items = []
            for item in items:
                prod_id = item["product_id"]
                qty = item["qty"]
                if qty <= 0:
                    raise ValueError(f"Kuantitas item {prod_id} harus lebih dari 0.")

                cur.execute("SELECT id, name, sell_price, stock FROM products WHERE id = ?", (prod_id,))
                prod = cur.fetchone()
                if not prod:
                    raise ValueError(f"Produk ID {prod_id} tidak ditemukan.")

                if prod["stock"] < qty:
                    raise ValueError(
                        f"Stok untuk '{prod['name']}' tidak mencukupi! Tersedia: {prod['stock']}, Diminta: {qty}"
                    )

                price = float(item.get("price", prod["sell_price"]))
                item_subtotal = price * qty
                total += item_subtotal
                validated_items.append({
                    "product_id": prod_id,
                    "name": prod["name"],
                    "qty": qty,
                    "price": price,
                    "subtotal": item_subtotal,
                })

            # 3. Validasi pembayaran
            if paid < total:
                raise ValueError(
                    f"Uang pembayaran tidak mencukupi! Total: {format_rupiah(total)}, Dibayar: {format_rupiah(paid)}"
                )

            change = paid - total
            dt = datetime_str or datetime.now().strftime("%Y-%m-%d %H:%M:%S")

            # 4. Insert transaksi
            cur.execute(
                """
                INSERT INTO transactions (datetime, cashier_id, total, paid, change)
                VALUES (?, ?, ?, ?, ?)
                """,
                (dt, cashier_id, total, paid, change),
            )
            tx_id = cur.lastrowid

            # 5. Insert item dan kurangi stok
            for v_item in validated_items:
                cur.execute(
                    """
                    INSERT INTO transaction_items (transaction_id, product_id, qty, price)
                    VALUES (?, ?, ?, ?)
                    """,
                    (tx_id, v_item["product_id"], v_item["qty"], v_item["price"]),
                )
                cur.execute(
                    """
                    UPDATE products SET stock = stock - ? WHERE id = ?
                    """,
                    (v_item["qty"], v_item["product_id"]),
                )

            return {
                "transaction_id": tx_id,
                "datetime": dt,
                "cashier_id": cashier_id,
                "total": total,
                "paid": paid,
                "change": change,
                "items": validated_items,
            }
    finally:
        conn.close()


def get_transaction_receipt(transaction_id: int, db_path: Optional[str] = None) -> Optional[Dict[str, Any]]:
    """Mengambil rincian transaksi lengkap untuk pencetakan/unduhan struk."""
    conn = get_db_connection(db_path)
    try:
        cur = conn.cursor()
        cur.execute(
            """
            SELECT t.id, t.datetime, t.total, t.paid, t.change, u.username as cashier_name
            FROM transactions t
            JOIN users u ON t.cashier_id = u.id
            WHERE t.id = ?
            """,
            (transaction_id,),
        )
        tx_row = cur.fetchone()
        if not tx_row:
            return None

        cur.execute(
            """
            SELECT ti.product_id, p.code, p.name, ti.qty, ti.price, (ti.qty * ti.price) as subtotal
            FROM transaction_items ti
            JOIN products p ON ti.product_id = p.id
            WHERE ti.transaction_id = ?
            ORDER BY ti.id ASC
            """,
            (transaction_id,),
        )
        items = [dict(r) for r in cur.fetchall()]
        res = dict(tx_row)
        res["items"] = items
        return res
    finally:
        conn.close()


def generate_receipt_text(receipt_data: Dict[str, Any], store_name: str = "MINIMARKET KASIR PINTAR") -> str:
    """Menghasilkan representasi teks struk belanja berformat bersih."""
    lines = [
        "=" * 40,
        f"{store_name:^40}",
        f"{'Jl. Raya Utama No. 88, Kota':^40}",
        f"{'Telp: (021) 555-0199':^40}",
        "=" * 40,
        f"No. Transaksi : #{receipt_data['id']}",
        f"Tanggal/Waktu : {receipt_data['datetime']}",
        f"Kasir         : {receipt_data['cashier_name']}",
        "-" * 40,
    ]

    for it in receipt_data["items"]:
        lines.append(f"{it['name'][:24]:<24} {it['qty']:>3}x {it['price']:>10,.0f}".replace(",", "."))
        lines.append(f"{'Subtotal:':>28} {format_rupiah(it['subtotal']):>11}")

    lines.extend([
        "-" * 40,
        f"TOTAL         : {format_rupiah(receipt_data['total']):>24}",
        f"TUNAI         : {format_rupiah(receipt_data['paid']):>24}",
        f"KEMBALIAN     : {format_rupiah(receipt_data['change']):>24}",
        "=" * 40,
        f"{'Terima Kasih Atas Kunjungan Anda':^40}",
        f"{'Barang yang sudah dibeli':^40}",
        f"{'tidak dapat ditukar/dikembalikan':^40}",
        "=" * 40,
    ])
    return "\n".join(lines)


def is_database_empty(db_path: Optional[str] = None) -> bool:
    """Mengecek apakah database masih kosong (belum ada produk atau user)."""
    conn = get_db_connection(db_path)
    try:
        cur = conn.cursor()
        cur.execute("SELECT count(*) as cnt FROM products")
        p_cnt = cur.fetchone()["cnt"]
        cur.execute("SELECT count(*) as cnt FROM users")
        u_cnt = cur.fetchone()["cnt"]
        return p_cnt == 0 or u_cnt == 0
    except sqlite3.OperationalError:
        return True
    finally:
        conn.close()


def reset_database(db_path: Optional[str] = None) -> None:
    """Menghapus seluruh isi tabel dan menginisialisasi ulang."""
    conn = get_db_connection(db_path)
    try:
        with conn:
            conn.executescript("""
                DROP TABLE IF EXISTS model_evaluation;
                DROP TABLE IF EXISTS transaction_items;
                DROP TABLE IF EXISTS transactions;
                DROP TABLE IF EXISTS stock_in;
                DROP TABLE IF EXISTS products;
                DROP TABLE IF EXISTS users;
            """)
    finally:
        conn.close()
    init_db(db_path)
