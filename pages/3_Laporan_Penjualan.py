"""
Halaman Dashboard & Laporan Penjualan Interaktif:
- Kartu KPI beranimasi dengan indikator naik/turun
- Filter rentang tanggal, filter kategori, & pilihan tampilan Harian/Mingguan
- Heatmap Jam x Hari untuk melihat jam paling ramai toko
- Grafik tren omzet/laba, Top 10 produk terlaris, Segmentasi K-Means & ABC, serta Ekspor CSV/Excel
Hanya dapat diakses oleh Pengguna dengan Peran Administrator.
"""

import io
from datetime import date, timedelta

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from database import format_rupiah, get_db_connection
from components import (
    get_plotly_template,
    kartu_kpi,
    render_app_sidebar,
    render_demo_banner_if_active,
)

st.set_page_config(page_title="Dashboard & Laporan - Kasir Pintar", page_icon="📊", layout="wide")

render_app_sidebar("laporan")

if "logged_in" not in st.session_state or not st.session_state["logged_in"]:
    st.warning("⚠️ Anda harus masuk terlebih dahulu untuk mengakses halaman ini.")
    st.page_link("app.py", label="Kembali ke Halaman Login", icon="🔐")
    st.stop()

if st.session_state["user"]["role"] != "admin":
    st.error("⛔ Akses Ditolak! Halaman Laporan Penjualan hanya dapat dibuka oleh Administrator.")
    st.page_link("pages/1_Kasir.py", label="Kembali ke Halaman Kasir", icon="💳")
    st.stop()

render_demo_banner_if_active()

st.title("📊 Dashboard Interaktif & Laporan Penjualan")
st.caption("Pantau kinerja omzet, estimasi laba, jam paling ramai toko, dan segmentasi inventori AI secara real-time.")

# Ambil tanggal referensi transaksi terakhir agar selalu informatif
conn_ref = get_db_connection()
try:
    cur_ref = conn_ref.cursor()
    cur_ref.execute("SELECT MAX(DATE(datetime)) as max_d, MIN(DATE(datetime)) as min_d FROM transactions")
    ref_row = cur_ref.fetchone()
    latest_tx_date = pd.to_datetime(ref_row["max_d"]).date() if ref_row and ref_row["max_d"] else date.today()
    earliest_tx_date = pd.to_datetime(ref_row["min_d"]).date() if ref_row and ref_row["min_d"] else date.today() - timedelta(days=89)
    cats_rows = cur_ref.execute("SELECT DISTINCT category FROM products ORDER BY category").fetchall()
    all_categories = [r["category"] for r in cats_rows]
finally:
    conn_ref.close()

with st.container(border=True):
    col_p, col_cat, col_gran = st.columns([1.4, 1.5, 1])

    with col_p:
        period_type = st.selectbox(
            "Filter Periode:",
            ["30 Hari Terakhir", "7 Hari Terakhir", "Hari Terakhir", "Seluruh Riwayat (90 Hari)", "Rentang Tanggal Kustom"],
        )
    with col_cat:
        selected_categories = st.multiselect(
            "Filter Kategori Barang:",
            options=all_categories,
            default=all_categories,
        )
    with col_gran:
        granularity = st.radio("Tampilan Tren:", ["Harian", "Mingguan"], horizontal=True)

    if period_type == "Hari Terakhir":
        start_date = latest_tx_date
        end_date = latest_tx_date
    elif period_type == "7 Hari Terakhir":
        start_date = latest_tx_date - timedelta(days=6)
        end_date = latest_tx_date
    elif period_type == "30 Hari Terakhir":
        start_date = latest_tx_date - timedelta(days=29)
        end_date = latest_tx_date
    elif period_type == "Seluruh Riwayat (90 Hari)":
        start_date = earliest_tx_date
        end_date = latest_tx_date
    else:
        col_d1, col_d2 = st.columns(2)
        with col_d1:
            start_date = st.date_input("Tanggal Awal:", value=max(earliest_tx_date, latest_tx_date - timedelta(days=30)))
        with col_d2:
            end_date = st.date_input("Tanggal Akhir:", value=latest_tx_date)

if not selected_categories:
    st.warning("Pilih minimal satu kategori untuk menampilkan laporan.")
    st.stop()

period_days = max(1, (end_date - start_date).days + 1)
prev_end = start_date - timedelta(days=1)
prev_start = prev_end - timedelta(days=period_days - 1)

start_str = f"{start_date} 00:00:00"
end_str = f"{end_date} 23:59:59"
prev_start_str = f"{prev_start} 00:00:00"
prev_end_str = f"{prev_end} 23:59:59"

conn = get_db_connection()
try:
    tx_query = """
        SELECT t.id, t.datetime, t.total, t.paid, t.change, u.username as cashier_name
        FROM transactions t
        JOIN users u ON t.cashier_id = u.id
        WHERE t.datetime BETWEEN ? AND ?
        ORDER BY t.datetime DESC
    """
    df_tx = pd.read_sql_query(tx_query, conn, params=(start_str, end_str))

    item_query = """
        SELECT ti.transaction_id, t.datetime, ti.product_id, p.code, p.name, p.category,
               ti.qty, ti.price, p.buy_price,
               (ti.qty * ti.price) as subtotal_revenue,
               (ti.qty * (ti.price - p.buy_price)) as estimated_profit
        FROM transaction_items ti
        JOIN transactions t ON ti.transaction_id = t.id
        JOIN products p ON ti.product_id = p.id
        WHERE t.datetime BETWEEN ? AND ?
    """
    df_items_all = pd.read_sql_query(item_query, conn, params=(start_str, end_str))
    df_items_prev_all = pd.read_sql_query(item_query, conn, params=(prev_start_str, prev_end_str))
finally:
    conn.close()

df_items = df_items_all[df_items_all["category"].isin(selected_categories)].copy()
df_items_prev = df_items_prev_all[df_items_prev_all["category"].isin(selected_categories)].copy()

if df_items.empty:
    st.info(f"Tidak ada penjualan kategori terpilih pada periode {start_date} s.d. {end_date}.")
    st.stop()

# Hitung KPI utama & perbandingan vs periode sebelumnya
total_omzet = float(df_items["subtotal_revenue"].sum())
total_laba = float(df_items["estimated_profit"].sum())
total_transaksi = int(df_items["transaction_id"].nunique())
total_unit_terjual = int(df_items["qty"].sum())
rata_rata_keranjang = total_omzet / total_transaksi if total_transaksi > 0 else 0.0
margin_laba = (total_laba / total_omzet * 100.0) if total_omzet > 0 else 0.0

prev_omzet = float(df_items_prev["subtotal_revenue"].sum()) if not df_items_prev.empty else 0.0
prev_laba = float(df_items_prev["estimated_profit"].sum()) if not df_items_prev.empty else 0.0
prev_tx = int(df_items_prev["transaction_id"].nunique()) if not df_items_prev.empty else 0
prev_units = int(df_items_prev["qty"].sum()) if not df_items_prev.empty else 0


def _calc_delta(cur: float, prev: float) -> tuple:
    if prev <= 0:
        return (f"Periode {period_days}H", "flat")
    pct = ((cur - prev) / prev) * 100.0
    direction = "up" if pct >= 0 else "down"
    return (f"{pct:+.1f}% vs {period_days}H lalu", direction)


d_omzet, dir_omzet = _calc_delta(total_omzet, prev_omzet)
d_laba, dir_laba = _calc_delta(total_laba, prev_laba)
d_tx, dir_tx = _calc_delta(total_transaksi, prev_tx)
d_unit, dir_unit = _calc_delta(total_unit_terjual, prev_units)

# Kartu KPI putih membulat dengan ikon bulat berwarna & indikator naik/turun
kartu_kpi([
    {"label": "Total Omzet", "value": total_omzet, "prefix": "Rp ", "icon": "💰", "icon_bg": "rgba(29,78,216,0.12)", "icon_color": "#1D4ED8", "delta": d_omzet, "delta_dir": dir_omzet},
    {"label": "Estimasi Laba Bersih", "value": total_laba, "prefix": "Rp ", "icon": "📈", "icon_bg": "rgba(22,163,74,0.13)", "icon_color": "#16A34A", "delta": f"Margin {margin_laba:.1f}% ({d_laba})", "delta_dir": dir_laba},
    {"label": "Total Transaksi", "value": total_transaksi, "suffix": " tx", "icon": "🧾", "icon_bg": "rgba(249,115,22,0.13)", "icon_color": "#F97316", "delta": d_tx, "delta_dir": dir_tx},
    {"label": "Barang Terjual", "value": total_unit_terjual, "suffix": " unit", "icon": "📦", "icon_bg": "rgba(13,148,136,0.13)", "icon_color": "#0D9488", "delta": d_unit, "delta_dir": dir_unit},
    {"label": "Rata-Rata Struk", "value": rata_rata_keranjang, "prefix": "Rp ", "icon": "💳", "icon_bg": "rgba(251,191,36,0.22)", "icon_color": "#D97706", "delta": f"{start_date} s.d. {end_date}", "delta_dir": "flat"},
])

tpl = get_plotly_template()
st.divider()

# ==============================================================================
# GRAFIK TREN (HARIAN / MINGGUAN) & KOMPOSISI KATEGORI
# ==============================================================================
c_chart1, c_chart2 = st.columns([1.55, 1], gap="medium")

with c_chart1:
    st.markdown(f"#### 📈 Tren Omzet & Laba ({granularity})")
    df_items["dt"] = pd.to_datetime(df_items["datetime"])
    if granularity == "Mingguan":
        df_items["period_key"] = df_items["dt"].dt.to_period("W").apply(lambda p: p.start_time.date())
    else:
        df_items["period_key"] = df_items["dt"].dt.date

    trend_df = (
        df_items.groupby("period_key")
        .agg(omzet=("subtotal_revenue", "sum"), laba=("estimated_profit", "sum"))
        .reset_index()
        .sort_values(by="period_key")
    )

    fig_trend = go.Figure()
    fig_trend.add_trace(go.Scatter(
        x=trend_df["period_key"],
        y=trend_df["omzet"],
        mode="lines+markers",
        name="Omzet (Penjualan)",
        line=dict(color="#1D4ED8", width=2.8),
        hovertemplate="Periode: %{x}<br>Omzet: Rp %{y:,.0f}<extra></extra>",
    ))
    fig_trend.add_trace(go.Bar(
        x=trend_df["period_key"],
        y=trend_df["laba"],
        name="Estimasi Laba",
        marker_color="rgba(13, 148, 136, 0.65)",
        hovertemplate="Periode: %{x}<br>Laba: Rp %{y:,.0f}<extra></extra>",
    ))
    fig_trend.update_layout(
        template=tpl,
        hovermode="x unified",
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
        margin=dict(l=20, r=20, t=30, b=20),
    )
    st.plotly_chart(fig_trend, use_container_width=True)

with c_chart2:
    st.markdown("#### 🍕 Proporsi Omzet per Kategori")
    cat_summary = df_items.groupby("category")["subtotal_revenue"].sum().reset_index()
    fig_pie = px.pie(
        cat_summary,
        names="category",
        values="subtotal_revenue",
        hole=0.45,
        color_discrete_sequence=["#2563EB", "#0D9488", "#F59E0B", "#10B981", "#6366F1", "#EC4899"],
        template=tpl,
    )
    fig_pie.update_layout(margin=dict(l=10, r=10, t=30, b=10))
    st.plotly_chart(fig_pie, use_container_width=True)

# ==============================================================================
# HEATMAP JAM x HARI (KAPAN TOKO PALING RAMAI) & TOP 10 PRODUK TERLARIS
# ==============================================================================
col_heat, col_top = st.columns([1.15, 1.15], gap="medium")

with col_heat:
    st.markdown("#### 🔥 Heatmap Keramaian Toko (Jam × Hari)")
    st.caption("Warna lebih pekat menunjukkan jam dan hari dengan jumlah transaksi terbanyak.")
    df_hm = df_items[["transaction_id", "dt"]].drop_duplicates(subset=["transaction_id"]).copy()
    df_hm["hour"] = df_hm["dt"].dt.hour
    df_hm["dow"] = df_hm["dt"].dt.day_of_week

    day_names = ["Senin", "Selasa", "Rabu", "Kamis", "Jumat", "Sabtu", "Minggu"]
    hours_range = list(range(7, 23))
    pivot_hm = (
        df_hm.groupby(["dow", "hour"])["transaction_id"]
        .count()
        .unstack(fill_value=0)
        .reindex(index=range(7), columns=hours_range, fill_value=0)
    )
    fig_hm = go.Figure(
        data=go.Heatmap(
            z=pivot_hm.values,
            x=[f"{h:02d}:00" for h in hours_range],
            y=day_names,
            colorscale="Blues",
            hovertemplate="Hari: %{y}<br>Jam: %{x}<br>Transaksi: %{z} tx<extra></extra>",
        )
    )
    fig_hm.update_layout(
        template=tpl,
        margin=dict(l=20, r=20, t=20, b=20),
        height=370,
        yaxis=dict(autorange="reversed"),
    )
    st.plotly_chart(fig_hm, use_container_width=True)

with col_top:
    st.markdown("#### 🏆 10 Produk Terlaris (Kuantitas Terjual)")
    st.caption("Hover batang grafik untuk melihat rincian unit dan total omzet produk.")
    top_10 = (
        df_items.groupby(["name", "category"])
        .agg(qty_terjual=("qty", "sum"), omzet=("subtotal_revenue", "sum"))
        .reset_index()
        .sort_values(by="qty_terjual", ascending=True)
        .tail(10)
    )
    fig_bar = px.bar(
        top_10,
        x="qty_terjual",
        y="name",
        orientation="h",
        color="category",
        hover_data={"omzet": ":,.0f"},
        labels={"qty_terjual": "Jumlah Terjual (Unit)", "name": "Nama Produk", "category": "Kategori", "omzet": "Omzet (Rp)"},
        text="qty_terjual",
        template=tpl,
    )
    fig_bar.update_traces(textposition="outside")
    fig_bar.update_layout(margin=dict(l=20, r=30, t=20, b=20), height=370, yaxis=dict(title=""))
    st.plotly_chart(fig_bar, use_container_width=True)

st.divider()

# ==============================================================================
# SEGMENTASI BARANG: K-MEANS & ANALISIS ABC
# ==============================================================================
st.markdown("### 🧩 Segmentasi Barang: K-Means Clustering & Analisis ABC")
st.caption(
    "Pengelompokan ilmiah menggunakan algoritma K-Means (rata-rata penjualan, omzet, variasi) "
    "serta Analisis Pareto ABC (80/15/5%) untuk prioritas pengelolaan inventori."
)


@st.cache_data(ttl=1800, show_spinner=False)
def get_cached_cluster_data():
    from ml_forecast import cluster_and_classify_products
    return cluster_and_classify_products()


df_cluster = get_cached_cluster_data()
if not df_cluster.empty:
    cl1, cl2, cl3, cl4, cl5 = st.columns(5)
    cepat_cnt = len(df_cluster[df_cluster["label_kmeans"] == "Cepat laku"])
    sedang_cnt = len(df_cluster[df_cluster["label_kmeans"] == "Sedang"])
    lambat_cnt = len(df_cluster[df_cluster["label_kmeans"] == "Lambat"])
    cl1.metric("🚀 Klaster Cepat Laku", f"{cepat_cnt} produk")
    cl2.metric("⚖️ Klaster Sedang", f"{sedang_cnt} produk")
    cl3.metric("🐢 Klaster Lambat", f"{lambat_cnt} produk")

    kelas_a_cnt = len(df_cluster[df_cluster["kelas_abc"] == "Kelas A"])
    cl4.metric("⭐ Kelas A (80% Omzet)", f"{kelas_a_cnt} produk")
    cl5.metric("📦 Kelas B & C", f"{len(df_cluster) - kelas_a_cnt} produk")

    col_scat, col_tbl = st.columns([1.4, 1.2], gap="medium")
    with col_scat:
        fig_scatter = px.scatter(
            df_cluster,
            x="avg_daily_qty",
            y="total_revenue",
            color="label_kmeans",
            hover_name="name",
            size="stock",
            labels={
                "avg_daily_qty": "Rata-Rata Penjualan Harian (Unit)",
                "total_revenue": "Total Omzet (Rp)",
                "label_kmeans": "Klaster K-Means",
                "stock": "Sisa Stok Fisik",
            },
            color_discrete_map={
                "Cepat laku": "#2563EB",
                "Sedang": "#F59E0B",
                "Lambat": "#64748B",
            },
            template=tpl,
            title="Peta Sebaran Klaster K-Means (Ukuran Titik = Stok)",
        )
        fig_scatter.update_layout(margin=dict(l=10, r=10, t=40, b=10))
        st.plotly_chart(fig_scatter, use_container_width=True)

    with col_tbl:
        st.markdown("##### Tabel Hasil Klaster & Analisis ABC:")
        df_display_cl = df_cluster[[
            "code", "name", "category", "label_kmeans", "kelas_abc", "avg_daily_qty", "total_revenue"
        ]].copy()
        df_display_cl["avg_daily_qty"] = df_display_cl["avg_daily_qty"].round(1)
        df_display_cl["total_revenue"] = df_display_cl["total_revenue"].apply(format_rupiah)
        df_display_cl = df_display_cl.rename(columns={
            "code": "Kode",
            "name": "Nama Barang",
            "category": "Kategori",
            "label_kmeans": "Klaster",
            "kelas_abc": "Analisis ABC",
            "avg_daily_qty": "Avg/Hari",
            "total_revenue": "Omzet",
        })
        st.dataframe(df_display_cl, use_container_width=True, hide_index=True, height=350)

st.divider()

# ==============================================================================
# EKSPOR CSV / EXCEL & TABEL TRANSAKSI
# ==============================================================================
st.markdown("### 📋 Rincian Transaksi & Ekspor Data")
c_exp1, c_exp2 = st.columns(2)
with c_exp1:
    csv_data = df_tx.to_csv(index=False).encode("utf-8")
    st.download_button(
        label="📥 Ekspor Ringkasan Transaksi (CSV)",
        data=csv_data,
        file_name=f"laporan_transaksi_{start_date}_{end_date}.csv",
        mime="text/csv",
        use_container_width=True,
    )

with c_exp2:
    excel_buffer = io.BytesIO()
    with pd.ExcelWriter(excel_buffer, engine="openpyxl") as writer:
        df_tx.to_excel(writer, sheet_name="Transaksi", index=False)
        df_items.to_excel(writer, sheet_name="Rincian_Item", index=False)
    excel_buffer.seek(0)
    st.download_button(
        label="📗 Ekspor Lengkap ke Excel (.xlsx)",
        data=excel_buffer.getvalue(),
        file_name=f"laporan_penjualan_{start_date}_{end_date}.xlsx",
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        use_container_width=True,
    )

st.markdown("##### Tabel Riwayat Transaksi Terbaru (50 Terakhir):")
preview_tx = df_tx.head(50).copy()
preview_tx["total"] = preview_tx["total"].apply(format_rupiah)
preview_tx["paid"] = preview_tx["paid"].apply(format_rupiah)
preview_tx["change"] = preview_tx["change"].apply(format_rupiah)
preview_tx = preview_tx.rename(columns={
    "id": "ID Tx",
    "datetime": "Waktu Transaksi",
    "cashier_name": "Kasir",
    "total": "Total",
    "paid": "Dibayar",
    "change": "Kembalian",
})
st.dataframe(preview_tx, use_container_width=True, hide_index=True)
