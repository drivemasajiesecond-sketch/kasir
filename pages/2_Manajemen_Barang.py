"""
Halaman Manajemen Barang: Tambah, Ubah, Hapus, Restok Manual, Riwayat Stok Masuk, dan Impor CSV.
Hanya dapat diakses oleh Pengguna dengan Peran Administrator.
"""

import streamlit as st
import pandas as pd

from database import (
    add_stock,
    create_product,
    delete_product,
    format_rupiah,
    get_all_products,
    get_db_connection,
    update_product,
)
from demo_engine import mark_demo_step
from components import kartu_kpi, render_app_sidebar, render_demo_banner_if_active

st.set_page_config(page_title="Manajemen Barang - Kasir Pintar", page_icon="📦", layout="wide")

render_app_sidebar("barang")

if "logged_in" not in st.session_state or not st.session_state["logged_in"]:
    st.warning("⚠️ Anda harus masuk terlebih dahulu untuk mengakses halaman ini.")
    st.page_link("app.py", label="Kembali ke Halaman Login", icon="🔐")
    st.stop()

if st.session_state["user"]["role"] != "admin":
    st.error("⛔ Akses Ditolak! Halaman Manajemen Barang hanya dapat dibuka oleh Administrator.")
    st.page_link("pages/1_Kasir.py", label="Kembali ke Halaman Kasir", icon="💳")
    st.stop()

mark_demo_step("step2_stock")
render_demo_banner_if_active()

st.title("📦 Manajemen Barang & Inventori")
st.caption("Kelola data master barang, pantau perubahan stok turun setelah transaksi, restok manual, dan impor CSV.")

tab_list, tab_add, tab_edit, tab_restock, tab_stock_history, tab_import = st.tabs([
    "📋 Daftar Barang",
    "➕ Tambah Barang Baru",
    "✏️ Ubah / Hapus Barang",
    "📥 Restok Manual",
    "📜 Riwayat Stok Masuk",
    "📁 Impor CSV",
])

with tab_list:
    products = get_all_products()
    if not products:
        st.info("Belum ada barang di basis data.")
    else:
        df_p = pd.DataFrame(products)

        c_filter1, c_filter2 = st.columns([1, 2])
        with c_filter1:
            all_cats = ["Semua Kategori"] + sorted(list(df_p["category"].unique()))
            selected_cat = st.selectbox("Filter Kategori:", all_cats)
        with c_filter2:
            search_query = st.text_input("Cari Nama atau Kode Barang:", placeholder="Ketik kata kunci...")

        df_filtered = df_p.copy()
        if selected_cat != "Semua Kategori":
            df_filtered = df_filtered[df_filtered["category"] == selected_cat]
        if search_query.strip():
            q = search_query.strip().lower()
            df_filtered = df_filtered[
                df_filtered["name"].str.lower().str.contains(q) | df_filtered["code"].str.lower().str.contains(q)
            ]

        low_stock_cnt = len(df_filtered[df_filtered["stock"] <= df_filtered["min_stock"]])
        total_asset_val = (df_filtered["stock"] * df_filtered["buy_price"]).sum()
        kartu_kpi([
            {"label": "Total Produk", "value": len(df_filtered), "suffix": " item", "icon": "📦", "icon_bg": "rgba(29,78,216,0.12)", "icon_color": "#1D4ED8", "delta": "SKU terfilter", "delta_dir": "flat"},
            {"label": "Total Unit Fisik", "value": int(df_filtered["stock"].sum()), "suffix": " unit", "icon": "🏷️", "icon_bg": "rgba(13,148,136,0.13)", "icon_color": "#0D9488", "delta": "Siap dijual", "delta_dir": "up"},
            {"label": "Stok Tipis (<= Min)", "value": low_stock_cnt, "suffix": " item", "icon": "⚠️", "icon_bg": "rgba(249,115,22,0.14)", "icon_color": "#F97316", "delta": "Perlu perhatian", "delta_dir": "down" if low_stock_cnt > 0 else "flat"},
            {"label": "Nilai Aset Stok", "value": total_asset_val, "prefix": "Rp ", "icon": "💰", "icon_bg": "rgba(251,191,36,0.22)", "icon_color": "#D97706", "delta": "Berdasarkan harga beli", "delta_dir": "flat"},
        ])

        display_df = df_filtered.copy()
        display_df["Status Stok"] = display_df.apply(
            lambda r: "🔴 Habis/Kritis" if r["stock"] <= 5 else ("🟡 Tipis" if r["stock"] <= r["min_stock"] else "🟢 Aman"),
            axis=1,
        )
        display_df["Harga Beli"] = display_df["buy_price"].apply(format_rupiah)
        display_df["Harga Jual"] = display_df["sell_price"].apply(format_rupiah)
        display_df = display_df[[
            "code", "name", "category", "Harga Beli", "Harga Jual", "stock", "min_stock", "lead_time_days", "Status Stok"
        ]].rename(columns={
            "code": "Kode",
            "name": "Nama Barang",
            "category": "Kategori",
            "stock": "Stok Saat Ini",
            "min_stock": "Stok Minimum",
            "lead_time_days": "Lead Time (Hari)",
        })

        st.dataframe(display_df, use_container_width=True, hide_index=True)

with tab_add:
    st.subheader("Tambah Produk Baru ke Database")
    with st.form("form_add_product", clear_on_submit=True):
        col1, col2 = st.columns(2)
        with col1:
            code = st.text_input("Kode Barang (Harus Unik)*", placeholder="Contoh: MIK-010")
            name = st.text_input("Nama Barang*", placeholder="Contoh: Indomie Seblak Hot")
            category = st.selectbox(
                "Kategori Barang*",
                ["Makanan Instan", "Minuman", "Sembako", "Snack", "Kebutuhan Rumah", "Rokok & Lainnya", "Lain-lain"],
            )
        with col2:
            buy_price = st.number_input("Harga Beli (Rp)*", min_value=0.0, step=500.0, value=3000.0)
            sell_price = st.number_input("Harga Jual (Rp)*", min_value=0.0, step=500.0, value=3800.0)
            stock = st.number_input("Stok Awal*", min_value=0, step=1, value=50)
            min_stock = st.number_input("Stok Minimum (Safety Stock)*", min_value=1, step=1, value=20)
            lead_time = st.number_input("Lead Time Pemasok (Hari)*", min_value=1, max_value=30, step=1, value=2)

        submit_add = st.form_submit_button("💾 Simpan Produk Baru", type="primary")

    if submit_add:
        if not code.strip() or not name.strip():
            st.error("Kode barang dan nama barang wajib diisi!")
        else:
            try:
                new_id = create_product(
                    code=code,
                    name=name,
                    category=category,
                    buy_price=buy_price,
                    sell_price=sell_price,
                    stock=stock,
                    min_stock=min_stock,
                    lead_time_days=lead_time,
                )
                st.cache_data.clear()
                st.toast(f"Produk '{name}' ditambahkan (#{new_id})!", icon="✅")
                st.rerun()
            except Exception as e:
                st.error(f"Gagal menambahkan produk: {str(e)}")

with tab_edit:
    st.subheader("Perbarui Informasi atau Hapus Produk")
    products = get_all_products()
    if not products:
        st.info("Belum ada produk yang dapat diubah.")
    else:
        prod_select_map = {f"[{p['code']}] {p['name']}": p for p in products}
        selected_prod_label = st.selectbox("Pilih Produk yang Ingin Dikelola:", options=list(prod_select_map.keys()))
        target_prod = prod_select_map[selected_prod_label]

        col_edit_form, col_del = st.columns([2, 1], gap="medium")

        with col_edit_form:
            with st.form("form_edit_product"):
                st.markdown(f"**Ubah Data Produk: #{target_prod['id']}**")
                e_code = st.text_input("Kode Barang", value=target_prod["code"])
                e_name = st.text_input("Nama Barang", value=target_prod["name"])
                cat_options = ["Makanan Instan", "Minuman", "Sembako", "Snack", "Kebutuhan Rumah", "Rokok & Lainnya", "Lain-lain"]
                cur_cat_idx = cat_options.index(target_prod["category"]) if target_prod["category"] in cat_options else 0
                e_category = st.selectbox("Kategori", cat_options, index=cur_cat_idx)
                e_buy = st.number_input("Harga Beli (Rp)", min_value=0.0, value=float(target_prod["buy_price"]), step=500.0)
                e_sell = st.number_input("Harga Jual (Rp)", min_value=0.0, value=float(target_prod["sell_price"]), step=500.0)
                e_stock = st.number_input("Stok Fisik", min_value=0, value=int(target_prod["stock"]), step=1)
                e_min = st.number_input("Stok Minimum", min_value=1, value=int(target_prod["min_stock"]), step=1)
                e_lt = st.number_input("Lead Time (Hari)", min_value=1, value=int(target_prod["lead_time_days"]), step=1)

                btn_update = st.form_submit_button("💾 Perbarui Data", type="primary")

            if btn_update:
                try:
                    update_product(
                        product_id=target_prod["id"],
                        code=e_code,
                        name=e_name,
                        category=e_category,
                        buy_price=e_buy,
                        sell_price=e_sell,
                        stock=e_stock,
                        min_stock=e_min,
                        lead_time_days=e_lt,
                    )
                    st.cache_data.clear()
                    st.toast(f"Data produk '{e_name}' diperbarui!", icon="💾")
                    st.rerun()
                except Exception as e:
                    st.error(f"Gagal memperbarui produk: {str(e)}")

        with col_del:
            with st.container(border=True):
                st.markdown("#### 🗑️ Hapus Produk")
                st.warning(f"Apakah Anda yakin ingin menghapus produk **{target_prod['name']}**?")
                st.caption("Catatan: Menghapus produk dapat memengaruhi data riwayat jika berelasi.")
                if st.button("Hapus Produk Ini", type="secondary", use_container_width=True):
                    try:
                        delete_product(target_prod["id"])
                        st.cache_data.clear()
                        st.toast(f"Produk '{target_prod['name']}' dihapus.", icon="🗑️")
                        st.rerun()
                    except Exception as e:
                        st.error(f"Gagal menghapus produk: {str(e)}")

with tab_restock:
    st.subheader("Pencatatan Stok Masuk (Restok Manual)")
    products = get_all_products()
    if not products:
        st.info("Belum ada produk.")
    else:
        restock_map = {f"[{p['code']}] {p['name']} (Sisa: {p['stock']} unit)": p for p in products}
        selected_for_restock = st.selectbox("Pilih Produk untuk Direstok:", options=list(restock_map.keys()))
        prod_to_restock = restock_map[selected_for_restock]

        with st.form("form_restock_manual", clear_on_submit=True):
            r_qty = st.number_input("Jumlah Stok Masuk (Unit)*", min_value=1, max_value=5000, value=50, step=5)
            r_note = st.text_input("Catatan / Nama Supplier", placeholder="Contoh: Pengiriman rutin PT Sumber Rezeki")
            submit_restock = st.form_submit_button("📥 Tambah Stok Masuk", type="primary")

        if submit_restock:
            try:
                add_stock(
                    product_id=prod_to_restock["id"],
                    qty=int(r_qty),
                    note=r_note,
                )
                st.cache_data.clear()
                st.toast(f"+{r_qty} unit ditambahkan ke '{prod_to_restock['name']}'!", icon="📥")
                st.rerun()
            except Exception as e:
                st.error(f"Gagal restok: {str(e)}")

with tab_stock_history:
    st.subheader("📜 Riwayat Stok Masuk (Restok Supplier)")
    conn_sh = get_db_connection()
    try:
        df_sh = pd.read_sql_query(
            """
            SELECT s.id, s.datetime, p.code AS Kode, p.name AS Nama_Barang,
                   p.category AS Kategori, s.qty AS Jumlah_Masuk, s.note AS Catatan
            FROM stock_in s
            JOIN products p ON s.product_id = p.id
            ORDER BY s.datetime DESC, s.id DESC
            """,
            conn_sh,
        )
    finally:
        conn_sh.close()

    if df_sh.empty:
        st.info("Belum ada riwayat stok masuk yang tercatat.")
    else:
        sh_cats = ["Semua"] + sorted(df_sh["Kategori"].unique().tolist())
        sel_sh_cat = st.selectbox("Filter Kategori:", sh_cats, key="sh_cat_filter")
        df_sh_view = df_sh if sel_sh_cat == "Semua" else df_sh[df_sh["Kategori"] == sel_sh_cat]
        st.caption(f"Menampilkan {len(df_sh_view):,} catatan stok masuk.")
        st.dataframe(
            df_sh_view.rename(columns={
                "id": "ID",
                "datetime": "Waktu Masuk",
                "Nama_Barang": "Nama Barang",
                "Jumlah_Masuk": "Jumlah Masuk",
            }),
            use_container_width=True,
            hide_index=True,
        )

with tab_import:
    st.subheader("Impor Master Produk via Berkas CSV")
    st.markdown(
        """
        Berkas CSV harus memiliki header kolom berikut:
        `code,name,category,buy_price,sell_price,stock,min_stock,lead_time_days`
        """
    )
    uploaded_file = st.file_uploader("Unggah Berkas CSV:", type=["csv"])

    if uploaded_file is not None:
        try:
            df_csv = pd.read_csv(uploaded_file)
            st.markdown("##### Pratinjau Data:")
            st.dataframe(df_csv.head(10), use_container_width=True)

            required_cols = ["code", "name", "category", "buy_price", "sell_price", "stock", "min_stock", "lead_time_days"]
            missing_cols = [c for c in required_cols if c not in df_csv.columns]

            if missing_cols:
                st.error(f"Kolom wajib tidak lengkap! Kolom yang hilang: {missing_cols}")
            else:
                if st.button("🚀 Mulai Impor Data ke SQLite", type="primary"):
                    conn = get_db_connection()
                    success_count = 0
                    skip_count = 0
                    try:
                        with conn:
                            cur = conn.cursor()
                            for _, row in df_csv.iterrows():
                                try:
                                    cur.execute(
                                        """
                                        INSERT INTO products (code, name, category, buy_price, sell_price, stock, min_stock, lead_time_days)
                                        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                                        ON CONFLICT(code) DO UPDATE SET
                                            name = excluded.name,
                                            category = excluded.category,
                                            buy_price = excluded.buy_price,
                                            sell_price = excluded.sell_price,
                                            stock = excluded.stock,
                                            min_stock = excluded.min_stock,
                                            lead_time_days = excluded.lead_time_days
                                        """,
                                        (
                                            str(row["code"]).strip(),
                                            str(row["name"]).strip(),
                                            str(row["category"]).strip(),
                                            float(row["buy_price"]),
                                            float(row["sell_price"]),
                                            int(row["stock"]),
                                            int(row["min_stock"]),
                                            int(row["lead_time_days"]),
                                        ),
                                    )
                                    success_count += 1
                                except Exception:
                                    skip_count += 1
                        st.cache_data.clear()
                        st.toast(f"Berhasil mengimpor {success_count} produk!", icon="🚀")
                        st.rerun()
                    finally:
                        conn.close()
        except Exception as e:
            st.error(f"Gagal membaca file CSV: {str(e)}")
