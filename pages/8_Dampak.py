"""
Halaman Dampak: Membandingkan secara jujur dua skenario pada data simulasi yang sama:
(a) Restok Manual dengan aturan sederhana vs (b) Restok Berbasis Prediksi AI.
Wajib menampilkan label jelas 'Hasil simulasi pada data dummy' dan asumsi simulasinya.
Hanya dapat diakses oleh Pengguna dengan Peran Administrator.
"""

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from ai_agent import tool_get_inventory_status, tool_model_performance, tool_sales_summary
from database import format_rupiah
from demo_engine import mark_demo_step
from report_export import generate_demo_summary_pdf
from simulator import simulate_impact_comparison
from components import (
    get_plotly_template,
    kartu_kpi,
    render_app_sidebar,
    render_demo_banner_if_active,
)

st.set_page_config(page_title="Dampak Simulasi - Kasir Pintar", page_icon="🏆", layout="wide")

render_app_sidebar("dampak")

if "logged_in" not in st.session_state or not st.session_state["logged_in"]:
    st.warning("⚠️ Anda harus masuk terlebih dahulu untuk mengakses halaman ini.")
    st.page_link("app.py", label="Kembali ke Halaman Login", icon="🔐")
    st.stop()

if st.session_state["user"]["role"] != "admin":
    st.error("⛔ Akses Ditolak! Halaman Dampak hanya dapat dibuka oleh Administrator.")
    st.page_link("pages/1_Kasir.py", label="Kembali ke Halaman Kasir", icon="💳")
    st.stop()

mark_demo_step("step4_order")
render_demo_banner_if_active()

st.title("🏆 Dampak yang Dapat Diukur: Restok Manual vs Prediksi AI")
st.warning(
    "⚠️ **DISCLAIMER TRANSPARANSI: Seluruh angka di halaman ini adalah HASIL SIMULASI PADA DATA DUMMY (bukan data toko nyata).** "
    "Dua strategi dijalankan berdampingan di atas histori permintaan 30 barang yang persis sama."
)


@st.cache_data(ttl=600, show_spinner=False)
def _cached_impact(window_days: int, manual_qty: int, manual_rop: int):
    return simulate_impact_comparison(
        window_days=window_days,
        manual_fixed_order_qty=manual_qty,
        manual_reorder_point=manual_rop,
    )


tpl = get_plotly_template()

with st.container(border=True):
    st.markdown("#### ⚙️ Parameter Simulasi (Transparan & Dapat Diatur)")
    p1, p2, p3 = st.columns(3)
    with p1:
        window_days = st.selectbox("Periode Uji Simulasi (Data Dummy):", [30, 60, 75], index=0)
    with p2:
        manual_rop = st.slider("Skenario (a) Manual - Batas Pesan Tetap (Unit):", 10, 60, 25, step=5)
    with p3:
        manual_qty = st.slider("Skenario (a) Manual - Jumlah Pesan Tetap (Unit):", 20, 100, 45, step=5)

with st.spinner("Menjalankan simulasi komparasi pada data dummy..."):
    impact = _cached_impact(window_days, manual_qty, manual_rop)

if impact.get("empty"):
    st.info("Data simulasi belum tersedia.")
    st.stop()

m_res = impact["manual"]
a_res = impact["ai"]

# ==============================================================================
# KARTU PERBANDINGAN METRIK DAMPAK UTAMA
# ==============================================================================
st.markdown(f"### 📊 Hasil Simulasi pada Data Dummy ({impact['start_date']} s.d. {impact['end_date']})")
c1, c2, c3 = st.columns(3, gap="medium")

so_saved = m_res["stockout_events"] - a_res["stockout_events"]
lost_saved = m_res["lost_sales_rp"] - a_res["lost_sales_rp"]
excess_saved = m_res["excess_stock_value_rp"] - a_res["excess_stock_value_rp"]

with c1:
    with st.container(border=True):
        st.markdown("#### 1️⃣ Kejadian Stok Habis (*Stockout*)")
        sub1, sub2 = st.columns(2)
        sub1.metric("Manual Sederhana", f"{m_res['stockout_events']} kejadian")
        sub2.metric("Prediksi AI", f"{a_res['stockout_events']} kejadian", delta=f"{-so_saved:+d} kejadian", delta_color="inverse" if so_saved > 0 else "normal")
        st.caption("Jumlah hari × produk saat stok = 0 dan gagal memenuhi permintaan.")

with c2:
    with st.container(border=True):
        st.markdown("#### 2️⃣ Nilai Penjualan Hilang (*Lost Sales*)")
        sub1, sub2 = st.columns(2)
        sub1.metric("Manual Sederhana", format_rupiah(m_res["lost_sales_rp"]))
        sub2.metric("Prediksi AI", format_rupiah(a_res["lost_sales_rp"]), delta=f"Hemat {format_rupiah(max(0, lost_saved))}")
        st.caption("Estimasi omzet gagal diraih karena barang kosong.")

with c3:
    with st.container(border=True):
        st.markdown("#### 3️⃣ Nilai Stok Menumpuk (*Overstock*)")
        sub1, sub2 = st.columns(2)
        sub1.metric("Manual Sederhana", format_rupiah(m_res["excess_stock_value_rp"]))
        sub2.metric("Prediksi AI", format_rupiah(a_res["excess_stock_value_rp"]), delta=f"Turun {format_rupiah(max(0, excess_saved))}")
        st.caption("Rata-rata nilai modal barang berlebih di atas kebutuhan 14 hari.")

st.divider()

# ==============================================================================
# GRAFIK PERBANDINGAN DUA SKENARIO
# ==============================================================================
col_g1, col_g2 = st.columns(2, gap="medium")

with col_g1:
    fig_imp_so = go.Figure(data=[
        go.Bar(name="Restok Manual Sederhana", x=["Kejadian Stockout", "Unit Gagal Terjual"], y=[m_res["stockout_events"], m_res["lost_units"]], marker_color="#94A3B8"),
        go.Bar(name="Restok Prediksi AI", x=["Kejadian Stockout", "Unit Gagal Terjual"], y=[a_res["stockout_events"], a_res["lost_units"]], marker_color="#1D4ED8"),
    ])
    fig_imp_so.update_layout(
        barmode="group",
        title="Perbandingan Risiko Kehabisan Stok (Data Simulasi Dummy)",
        template=tpl,
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
        margin=dict(l=20, r=20, t=55, b=20),
    )
    st.plotly_chart(fig_imp_so, use_container_width=True)

with col_g2:
    fig_imp_rp = go.Figure(data=[
        go.Bar(name="Restok Manual Sederhana", x=["Penjualan Hilang (Rp)", "Nilai Stok Mengendap (Rp)"], y=[m_res["lost_sales_rp"], m_res["excess_stock_value_rp"]], marker_color="#F97316"),
        go.Bar(name="Restok Prediksi AI", x=["Penjualan Hilang (Rp)", "Nilai Stok Mengendap (Rp)"], y=[a_res["lost_sales_rp"], a_res["excess_stock_value_rp"]], marker_color="#1D4ED8"),
    ])
    fig_imp_rp.update_layout(
        barmode="group",
        title="Perbandingan Dampak Finansial (Data Simulasi Dummy)",
        yaxis_title="Rupiah (Rp)",
        template=tpl,
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
        margin=dict(l=20, r=20, t=55, b=20),
    )
    st.plotly_chart(fig_imp_rp, use_container_width=True)

# ==============================================================================
# ASUMSI JUJUR & RINCIAN PER BARANG + EKSPOR PDF RINGKASAN
# ==============================================================================
with st.expander("📝 Asumsi & Metodologi Simulasi (Wajib Dibaca)", expanded=True):
    st.markdown(
        f"""
        - **Sumber Data:** {impact['disclaimer']}
        - **Skenario (a) Restok Manual Sederhana:** {impact['assumptions']['manual_rule']} (tidak membedakan barang cepat laku vs lambat laku).
        - **Skenario (b) Restok Berbasis Prediksi AI:** {impact['assumptions']['ai_rule']}
        - **Definisi Stok Menumpuk:** {impact['assumptions']['excess_definition']}
        - **Kondisi Awal Identik:** Kedua skenario memulai periode uji dari level stok awal yang sama persis dan melayani kurva permintaan aktual harian yang sama.
        """
    )

df_prod_imp = impact["per_product_df"].copy()
if not df_prod_imp.empty:
    with st.expander("📋 Lihat Rincian Simulasi Per Barang (30 Produk)"):
        st.dataframe(df_prod_imp, use_container_width=True, hide_index=True)

st.divider()
col_pdf_info, col_pdf_btn = st.columns([2.2, 1], vertical_alignment="center")
with col_pdf_info:
    st.markdown("#### 📄 Unduh Ringkasan Demo (PDF 1 Halaman)")
    st.caption("Berisi hasil demo saat ini: KPI penjualan, daftar barang prioritas, simulasi dampak pada data dummy, dan akurasi model AI.")
with col_pdf_btn:
    kpi_s = tool_sales_summary(days=30)
    inv_s = tool_get_inventory_status()
    inv_s["top_urgent"] = inv_s.get("items", [])
    perf_s = tool_model_performance()
    pdf_bytes = generate_demo_summary_pdf(kpi_s, inv_s, impact, perf_s)
    st.download_button(
        label="📥 Unduh Ringkasan Demo (.pdf)",
        data=pdf_bytes,
        file_name="ringkasan_demo_kasir_pintar.pdf",
        mime="application/pdf",
        type="primary",
        use_container_width=True,
    )
