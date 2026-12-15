"""
Halaman Dataset Sistem: Menyajikan seluruh dataset yang ada di aplikasi
(Master Produk, Riwayat Stok Masuk, Detail Item Transaksi, Header Transaksi,
Pengguna, Evaluasi Model, serta Dataset Fitur Harian untuk Machine Learning).
Hanya dapat diakses oleh Pengguna dengan Peran Administrator.
"""

import io
import os
import streamlit as st
import pandas as pd
import plotly.express as px

from database import get_db_connection, format_rupiah
from ml_forecast import get_all_daily_sales_dataset, create_ml_features
from components import get_plotly_template, render_app_sidebar, render_demo_banner_if_active

st.set_page_config(page_title="Dataset Sistem - Kasir Pintar", page_icon="📂", layout="wide")

render_app_sidebar("dataset")

if "logged_in" not in st.session_state or not st.session_state["logged_in"]:
    st.warning("⚠️ Anda harus masuk terlebih dahulu untuk mengakses halaman ini.")
    st.page_link("app.py", label="Kembali ke Halaman Login", icon="🔐")
    st.stop()

if st.session_state["user"]["role"] != "admin":
    st.error("⛔ Akses Ditolak! Halaman Dataset Sistem hanya dapat dibuka oleh Administrator.")
    st.page_link("pages/1_Kasir.py", label="Kembali ke Halaman Kasir", icon="💳")
    st.stop()

render_demo_banner_if_active()

st.title("📂 Eksplorasi Seluruh Dataset Sistem")
st.caption(
    "Menampilkan seluruh himpunan data (dataset) yang tersimpan di basis data SQLite, folder CSV `data/`, "
    "serta dataset fitur harian yang digunakan untuk melatih model AI — bukan hanya data transaksi saja."
)


@st.cache_data(ttl=120, show_spinner=False)
def load_all_datasets():
    """Memuat seluruh tabel dataset dari SQLite dan membentuk dataset fitur ML harian."""
    conn = get_db_connection()
    try:
        df_products = pd.read_sql_query(
            "SELECT id, code, name, category, buy_price, sell_price, stock, min_stock, lead_time_days FROM products ORDER BY id",
            conn,
        )
        df_stock_in = pd.read_sql_query(
            """
            SELECT s.id, s.datetime, s.product_id, p.code AS product_code, p.name AS product_name,
                   p.category, s.qty, s.note
            FROM stock_in s
            JOIN products p ON s.product_id = p.id
            ORDER BY s.datetime DESC, s.id DESC
            """,
            conn,
        )
        df_tx = pd.read_sql_query(
            """
            SELECT t.id, t.datetime, t.cashier_id, u.username AS cashier_name,
                   t.total, t.paid, t.change
            FROM transactions t
            JOIN users u ON t.cashier_id = u.id
            ORDER BY t.datetime DESC, t.id DESC
            """,
            conn,
        )
        df_tx_items = pd.read_sql_query(
            """
            SELECT ti.id, ti.transaction_id, t.datetime, ti.product_id,
                   p.code AS product_code, p.name AS product_name, p.category,
                   ti.qty, ti.price, (ti.qty * ti.price) AS subtotal
            FROM transaction_items ti
            JOIN transactions t ON ti.transaction_id = t.id
            JOIN products p ON ti.product_id = p.id
            ORDER BY ti.id DESC
            """,
            conn,
        )
        df_users = pd.read_sql_query("SELECT id, username, password_hash, role FROM users ORDER BY id", conn)
        df_eval = pd.read_sql_query(
            """
            SELECT me.id, me.evaluation_date, me.product_id,
                   COALESCE(p.name, 'Keseluruhan (Overall)') AS product_name,
                   me.model_name, me.mae, me.rmse, me.wape, me.test_days
            FROM model_evaluation me
            LEFT JOIN products p ON me.product_id = p.id
            ORDER BY me.id DESC
            """,
            conn,
        )
    finally:
        conn.close()

    df_daily_raw, _ = get_all_daily_sales_dataset()
    if not df_daily_raw.empty:
        df_ml_features = create_ml_features(df_daily_raw)
        df_ml_features = df_ml_features.merge(
            df_products[["id", "code", "name"]],
            left_on="product_id",
            right_on="id",
            how="left",
        ).drop(columns=["id"])
    else:
        df_ml_features = pd.DataFrame()

    return {
        "products": df_products,
        "stock_in": df_stock_in,
        "transactions": df_tx,
        "transaction_items": df_tx_items,
        "users": df_users,
        "model_evaluation": df_eval,
        "ml_features": df_ml_features,
    }


col_top1, col_top2 = st.columns([4, 1])
with col_top2:
    if st.button("🔄 Muat Ulang Dataset", use_container_width=True):
        st.cache_data.clear()
        st.rerun()

with st.spinner("Memuat seluruh dataset sistem..."):
    datasets = load_all_datasets()

df_products = datasets["products"]
df_stock_in = datasets["stock_in"]
df_tx = datasets["transactions"]
df_tx_items = datasets["transaction_items"]
df_users = datasets["users"]
df_eval = datasets["model_evaluation"]
df_ml_features = datasets["ml_features"]

# Ringkasan Metrik Semua Dataset
m1, m2, m3, m4, m5, m6 = st.columns(6)
m1.metric("📦 Master Produk", f"{len(df_products):,} baris", f"{len(df_products.columns)} kolom")
m2.metric("📥 Stok Masuk", f"{len(df_stock_in):,} baris", f"{len(df_stock_in.columns)} kolom")
m3.metric("💳 Transaksi", f"{len(df_tx):,} baris", f"{len(df_tx.columns)} kolom")
m4.metric("🧾 Item Transaksi", f"{len(df_tx_items):,} baris", f"{len(df_tx_items.columns)} kolom")
m5.metric("🤖 Fitur Harian ML", f"{len(df_ml_features):,} baris", f"{len(df_ml_features.columns)} kolom")
m6.metric("🧪 Evaluasi Model", f"{len(df_eval):,} baris", f"{len(df_eval.columns)} kolom")

with st.expander("📋 Ringkasan Katalog Dataset, Skema & File Sumber CSV", expanded=True):
    catalog_rows = [
        {
            "Nama Dataset": "1. Master Barang (products)",
            "Sumber Tabel / CSV": "SQLite: products | CSV: data/products.csv",
            "Jumlah Baris": len(df_products),
            "Kolom Utama": "id, code, name, category, buy_price, sell_price, stock, min_stock, lead_time_days",
            "Kegunaan": "Katalog barang, harga modal & jual, stok fisik, batas minimum, & lead time pemasok.",
        },
        {
            "Nama Dataset": "2. Riwayat Stok Masuk (stock_in)",
            "Sumber Tabel / CSV": "SQLite: stock_in | CSV: data/stock_in.csv",
            "Jumlah Baris": len(df_stock_in),
            "Kolom Utama": "id, product_id, qty, datetime, note",
            "Kegunaan": "Log pengisian ulang stok (restok) berkala dari pemasok beserta catatan pengiriman.",
        },
        {
            "Nama Dataset": "3. Header Transaksi (transactions)",
            "Sumber Tabel / CSV": "SQLite: transactions | CSV: data/transactions.csv",
            "Jumlah Baris": len(df_tx),
            "Kolom Utama": "id, datetime, cashier_id, total, paid, change",
            "Kegunaan": "Catatan struk pembayaran pelanggan, waktu belanja, nama kasir, dan nominal.",
        },
        {
            "Nama Dataset": "4. Detail Item Transaksi (transaction_items)",
            "Sumber Tabel / CSV": "SQLite: transaction_items | CSV: data/transaction_items.csv",
            "Jumlah Baris": len(df_tx_items),
            "Kolom Utama": "id, transaction_id, product_id, qty, price",
            "Kegunaan": "Rincian barang yang dibeli pada setiap struk transaksi (komposisi keranjang).",
        },
        {
            "Nama Dataset": "5. Dataset Fitur AI Harian (Derived ML)",
            "Sumber Tabel / CSV": "Agregasi SQLite (harian x produk)",
            "Jumlah Baris": len(df_ml_features),
            "Kolom Utama": "product_id, date, qty, is_weekend, is_payday, lag_1/7/14, rolling_mean_7/14",
            "Kegunaan": "Dataset deret waktu berfitur lengkap untuk melatih model LightGBM & evaluasi.",
        },
        {
            "Nama Dataset": "6. Pengguna Sistem (users)",
            "Sumber Tabel / CSV": "SQLite: users | CSV: data/users.csv",
            "Jumlah Baris": len(df_users),
            "Kolom Utama": "id, username, password_hash (bcrypt), role",
            "Kegunaan": "Autentikasi login berbasis peran (Admin dan Kasir).",
        },
        {
            "Nama Dataset": "7. Log Evaluasi Model (model_evaluation)",
            "Sumber Tabel / CSV": "SQLite: model_evaluation",
            "Jumlah Baris": len(df_eval),
            "Kolom Utama": "evaluation_date, product_id, model_name, mae, rmse, wape, test_days",
            "Kegunaan": "Hasil backtesting temporal untuk memilih model terbaik per barang otomatis.",
        },
    ]
    st.dataframe(pd.DataFrame(catalog_rows), use_container_width=True, hide_index=True)

    # Tombol ekspor gabungan non-transaksi & transaksi ke satu file Excel multi-sheet
    excel_all = io.BytesIO()
    with pd.ExcelWriter(excel_all, engine="openpyxl") as writer:
        df_products.to_excel(writer, sheet_name="Master_Produk", index=False)
        df_stock_in.to_excel(writer, sheet_name="Riwayat_Stok_Masuk", index=False)
        df_tx.head(5000).to_excel(writer, sheet_name="Transaksi_5000", index=False)
        df_tx_items.head(5000).to_excel(writer, sheet_name="Item_Transaksi_5000", index=False)
        df_eval.to_excel(writer, sheet_name="Evaluasi_Model", index=False)
    excel_all.seek(0)
    st.download_button(
        label="📗 Unduh Paket Dataset Utama (.xlsx Multi-Sheet: Produk, Stok Masuk, Transaksi, Evaluasi)",
        data=excel_all.getvalue(),
        file_name="dataset_lengkap_kasir_pintar.xlsx",
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        type="primary",
    )

st.divider()

# Tabs eksplorasi detail untuk setiap dataset
tabs = st.tabs([
    "📦 Master Produk",
    "📥 Riwayat Stok Masuk",
    "🤖 Dataset Fitur AI (ML)",
    "🧾 Detail Item Transaksi",
    "💳 Transaksi",
    "👤 Pengguna & 🧪 Evaluasi Model",
])

# 1. Master Produk
with tabs[0]:
    st.subheader(f"📦 Dataset Master Produk ({len(df_products)} Barang)")
    c1, c2 = st.columns([1, 2])
    with c1:
        cats = ["Semua"] + sorted(df_products["category"].unique().tolist())
        sel_cat = st.selectbox("Filter Kategori:", cats, key="ds_prod_cat")
    with c2:
        q_prod = st.text_input("Cari Kode / Nama Produk:", key="ds_prod_q", placeholder="Contoh: Indomie atau MIK-001")

    df_p_view = df_products.copy()
    if sel_cat != "Semua":
        df_p_view = df_p_view[df_p_view["category"] == sel_cat]
    if q_prod.strip():
        q = q_prod.strip().lower()
        df_p_view = df_p_view[
            df_p_view["name"].str.lower().str.contains(q) | df_p_view["code"].str.lower().str.contains(q)
        ]

    df_p_view["margin_pct"] = ((df_p_view["sell_price"] - df_p_view["buy_price"]) / df_p_view["sell_price"] * 100).round(1)
    st.dataframe(df_p_view, use_container_width=True, hide_index=True)

    c_chart, c_dl = st.columns([2, 1])
    with c_chart:
        cat_counts = df_products.groupby("category").agg(
            jumlah_produk=("id", "count"),
            total_stok=("stock", "sum"),
        ).reset_index()
        fig_p = px.bar(
            cat_counts,
            x="category",
            y="total_stok",
            color="category",
            text="jumlah_produk",
            title="Distribusi Total Stok Fisik & Jumlah SKU per Kategori",
            labels={"category": "Kategori", "total_stok": "Total Unit Stok", "jumlah_produk": "Jumlah SKU"},
            template=get_plotly_template(),
        )
        fig_p.update_traces(texttemplate="%{text} SKU", textposition="outside")
        fig_p.update_layout(showlegend=False, margin=dict(l=20, r=20, t=40, b=20))
        st.plotly_chart(fig_p, use_container_width=True)
    with c_dl:
        st.markdown("##### Ekspor Dataset Produk")
        st.write("Berisi seluruh kolom asli dari `products.csv` dan SQLite `products`.")
        st.download_button(
            "📥 Unduh products.csv",
            data=df_products.to_csv(index=False).encode("utf-8"),
            file_name="products.csv",
            mime="text/csv",
            use_container_width=True,
        )

# 2. Riwayat Stok Masuk (stock_in)
with tabs[1]:
    st.subheader(f"📥 Dataset Riwayat Stok Masuk / Restok Supplier ({len(df_stock_in)} Catatan)")
    if df_stock_in.empty:
        st.info("Belum ada riwayat stok masuk.")
    else:
        cs1, cs2 = st.columns([1.5, 2])
        with cs1:
            prod_opts = ["Semua Produk"] + sorted(df_stock_in["product_name"].unique().tolist())
            sel_s_prod = st.selectbox("Filter Produk:", prod_opts, key="ds_stock_prod")
        with cs2:
            q_note = st.text_input("Cari Catatan / Supplier:", key="ds_stock_note", placeholder="Contoh: Restok rutin atau pembukaan")

        df_s_view = df_stock_in.copy()
        if sel_s_prod != "Semua Produk":
            df_s_view = df_s_view[df_s_view["product_name"] == sel_s_prod]
        if q_note.strip():
            qn = q_note.strip().lower()
            df_s_view = df_s_view[df_s_view["note"].fillna("").str.lower().str.contains(qn)]

        ks1, ks2, ks3 = st.columns(3)
        ks1.metric("Jumlah Catatan Restok", f"{len(df_s_view):,} log")
        ks2.metric("Total Unit Masuk", f"{df_s_view['qty'].sum():,} unit")
        ks3.metric("Produk Tercatat", f"{df_s_view['product_id'].nunique()} SKU")

        st.dataframe(df_s_view, use_container_width=True, hide_index=True, height=360)

        st.download_button(
            "📥 Unduh stock_in.csv",
            data=df_s_view.to_csv(index=False).encode("utf-8"),
            file_name="stock_in.csv",
            mime="text/csv",
        )

# 3. Dataset Fitur AI Harian (ML)
with tabs[2]:
    st.subheader(f"🤖 Dataset Fitur Harian untuk Machine Learning ({len(df_ml_features):,} Baris)")
    st.markdown(
        "Dataset ini dibentuk dari agregasi penjualan harian setiap barang (termasuk hari dengan penjualan 0), "
        "lalu diperkaya dengan **12 fitur prediktif** (*lag*, *rolling mean*, akhir pekan, dan periode gajian) untuk LightGBM."
    )
    if df_ml_features.empty:
        st.info("Dataset fitur ML belum tersedia.")
    else:
        ml_prods = sorted(df_ml_features["name"].dropna().unique().tolist())
        sel_ml_prod = st.selectbox("Pilih Produk untuk Melihat Sampel Data Latih Harian:", ml_prods, key="ds_ml_prod")
        df_ml_view = df_ml_features[df_ml_features["name"] == sel_ml_prod].sort_values(by="date", ascending=False).copy()
        df_ml_view["date"] = pd.to_datetime(df_ml_view["date"]).dt.strftime("%Y-%m-%d")

        cols_order = [
            "date", "product_id", "code", "name", "category", "qty",
            "day_of_week", "is_weekend", "is_payday", "day_of_month",
            "lag_1", "lag_7", "lag_14", "rolling_mean_7", "rolling_mean_14", "sell_price",
        ]
        cols_order = [c for c in cols_order if c in df_ml_view.columns]
        st.dataframe(df_ml_view[cols_order], use_container_width=True, hide_index=True, height=380)

        st.download_button(
            f"📥 Unduh Dataset Fitur AI ({sel_ml_prod}).csv",
            data=df_ml_view[cols_order].to_csv(index=False).encode("utf-8"),
            file_name="dataset_fitur_ml_harian.csv",
            mime="text/csv",
        )

# 4. Detail Item Transaksi
with tabs[3]:
    st.subheader(f"🧾 Dataset Detail Item Transaksi ({len(df_tx_items):,} Baris)")
    ci1, ci2 = st.columns([1.5, 1])
    with ci1:
        item_prods = ["Semua Produk"] + sorted(df_tx_items["product_name"].unique().tolist())
        sel_ti_prod = st.selectbox("Filter Berdasarkan Barang:", item_prods, key="ds_ti_prod")
    with ci2:
        limit_ti = st.slider("Jumlah Baris Ditampilkan:", min_value=50, max_value=2000, value=300, step=50, key="ds_ti_limit")

    df_ti_view = df_tx_items.copy()
    if sel_ti_prod != "Semua Produk":
        df_ti_view = df_ti_view[df_ti_view["product_name"] == sel_ti_prod]

    st.caption(f"Menampilkan {min(limit_ti, len(df_ti_view)):,} dari total {len(df_ti_view):,} baris item.")
    st.dataframe(df_ti_view.head(limit_ti), use_container_width=True, hide_index=True, height=380)

    st.download_button(
        "📥 Unduh Sampel Item Transaksi (maks. 10.000 baris).csv",
        data=df_ti_view.head(10000).to_csv(index=False).encode("utf-8"),
        file_name="transaction_items_sample.csv",
        mime="text/csv",
    )

# 5. Header Transaksi
with tabs[4]:
    st.subheader(f"💳 Dataset Header Transaksi ({len(df_tx):,} Transaksi)")
    ct1, ct2 = st.columns([1.5, 1])
    with ct1:
        cashier_opts = ["Semua Kasir"] + sorted(df_tx["cashier_name"].unique().tolist())
        sel_cashier = st.selectbox("Filter Kasir:", cashier_opts, key="ds_tx_cashier")
    with ct2:
        limit_tx = st.slider("Jumlah Baris Ditampilkan:", min_value=50, max_value=2000, value=300, step=50, key="ds_tx_limit")

    df_tx_view = df_tx.copy()
    if sel_cashier != "Semua Kasir":
        df_tx_view = df_tx_view[df_tx_view["cashier_name"] == sel_cashier]

    st.caption(f"Menampilkan {min(limit_tx, len(df_tx_view)):,} dari total {len(df_tx_view):,} transaksi.")
    st.dataframe(df_tx_view.head(limit_tx), use_container_width=True, hide_index=True, height=380)

    st.download_button(
        "📥 Unduh Sampel Transaksi (maks. 10.000 baris).csv",
        data=df_tx_view.head(10000).to_csv(index=False).encode("utf-8"),
        file_name="transactions_sample.csv",
        mime="text/csv",
    )

# 6. Pengguna & Evaluasi Model
with tabs[5]:
    col_u, col_e = st.columns([1, 1.8], gap="medium")
    with col_u:
        st.subheader(f"👤 Dataset Pengguna ({len(df_users)} Akun)")
        df_u_safe = df_users.copy()
        df_u_safe["password_hash"] = df_u_safe["password_hash"].apply(
            lambda h: f"{str(h)[:14]}... (bcrypt)" if pd.notna(h) else ""
        )
        st.dataframe(df_u_safe, use_container_width=True, hide_index=True)

        st.markdown("##### Berkas CSV Fisik di Folder `data/`")
        data_dir = "data"
        if os.path.isdir(data_dir):
            file_rows = []
            for fname in sorted(os.listdir(data_dir)):
                fpath = os.path.join(data_dir, fname)
                if os.path.isfile(fpath):
                    size_kb = os.path.getsize(fpath) / 1024.0
                    file_rows.append({"Nama File": f"data/{fname}", "Ukuran (KB)": round(size_kb, 1)})
            st.dataframe(pd.DataFrame(file_rows), use_container_width=True, hide_index=True)

    with col_e:
        st.subheader(f"🧪 Dataset Evaluasi Model ({len(df_eval)} Catatan)")
        if df_eval.empty:
            st.info("Belum ada hasil evaluasi model tersimpan.")
        else:
            st.dataframe(df_eval, use_container_width=True, hide_index=True, height=360)
            st.download_button(
                "📥 Unduh model_evaluation.csv",
                data=df_eval.to_csv(index=False).encode("utf-8"),
                file_name="model_evaluation.csv",
                mime="text/csv",
            )
