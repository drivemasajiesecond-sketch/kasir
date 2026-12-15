"""
Halaman Tentang Proyek:
Menyajikan ringkasan Masalah, Solusi, Teknologi yang Dipakai, Diagram Arsitektur Sederhana,
Rencana Pengembangan, serta Tombol Unduh Ringkasan Demo 1 Halaman (PDF).
"""

import streamlit as st

from ai_agent import tool_get_inventory_status, tool_model_performance, tool_sales_summary
from simulator import simulate_impact_comparison
from report_export import generate_demo_summary_pdf
from components import is_dark_mode, render_app_sidebar, render_demo_banner_if_active

st.set_page_config(page_title="Tentang Proyek - Kasir Pintar", page_icon="ℹ️", layout="wide")

render_app_sidebar("tentang")

if "logged_in" not in st.session_state or not st.session_state["logged_in"]:
    st.warning("⚠️ Anda harus masuk terlebih dahulu (atau klik **Mulai Demo** di Beranda) untuk mengakses halaman ini.")
    st.page_link("app.py", label="Kembali ke Halaman Utama", icon="🏠")
    st.stop()

if st.session_state["user"]["role"] != "admin":
    st.error("⛔ Akses Ditolak! Kasir hanya dapat membuka halaman Kasir.")
    st.page_link("pages/1_Kasir.py", label="Kembali ke Halaman Kasir", icon="💳")
    st.stop()

render_demo_banner_if_active()

st.title("ℹ️ Tentang Proyek: Kasir Pintar dengan Prediksi Stok")
st.caption("Solusi cerdas untuk membantu toko kecil & minimarket menghindari stok habis sekaligus mencegah penumpukan barang.")

c1, c2 = st.columns(2, gap="medium")
with c1:
    with st.container(border=True):
        st.markdown("### 🔴 Masalah yang Diselesaikan")
        st.markdown(
            """
            1. **Kehabisan Stok (*Stockout*) Saat Jam/Hari Ramai:** Pemilik minimarket sering baru sadar barang habis saat pembeli mencari, sehingga kehilangan omzet harian.
            2. **Modal Beku pada Barang Menumpuk (*Overstock*):** Tanpa analisis pola laku, pemesanan ulang sering menyamaratakan jumlah pesan sehingga barang lambat laku menumpuk di gudang.
            3. **Sulit Membaca Pola Musiman:** Pengaruh akhir pekan (naik 30-50%) dan tanggal gajian (naik 20-30%) jarang dihitung saat membuat PO ke pemasok.
            """
        )

with c2:
    with st.container(border=True):
        st.markdown("### 💡 Solusi yang Kami Bangunkan")
        st.markdown(
            """
            1. **Kasir POS Terintegrasi AI:** Cukup gunakan kasir seperti biasa; setiap transaksi langsung mengurangi stok secara atomik dan memperkaya data historis.
            2. **Mesin Prediksi Hibrida Otomatis:** Sistem memilih model terbaik per barang (**LightGBM**, **Facebook Prophet**, atau **Moving Average 7-Hari** untuk produk baru `< 30` hari).
            3. **Simulator & Penjelasan Bahasa Manusia:** Pemilik toko dapat mensimulasikan skenario promo/Lebaran dan membaca alasan di balik setiap saran pesanan.
            """
        )

st.divider()

# ==============================================================================
# TEKNOLOGI YANG DIPAKAI
# ==============================================================================
st.markdown("### 🧰 Teknologi yang Dipakai")
t1, t2, t3, t4 = st.columns(4)
with t1:
    with st.container(border=True):
        st.markdown("#### 🎨 Frontend Web")
        st.write("**Streamlit + Plotly** untuk antarmuka interaktif, kartu kasir, heatmap keramaian, gauge stok, serta tema Terang/Gelap.")
with t2:
    with st.container(border=True):
        st.markdown("#### 🧠 Model Prediksi AI")
        st.write("**LightGBM + Facebook Prophet** untuk peramalan 14 hari (seleksi otomatis WAPE terendah) dan **Moving Average 7H** sebagai fallback.")
with t3:
    with st.container(border=True):
        st.markdown("#### 🔍 Risiko & Klaster")
        st.write("**Random Forest Classifier** untuk probabilitas habis 7 hari, serta **K-Means & Analisis ABC** untuk prioritas inventori.")
with t4:
    with st.container(border=True):
        st.markdown("#### 🗄️ Basis Data")
        st.write("**SQLite** (transaksi ACID & hash `bcrypt`) untuk demo lokal ringan, berarsitektur SQL siap migrasi ke **PostgreSQL** untuk produksi.")

st.divider()

# ==============================================================================
# DIAGRAM ARSITEKTUR SEDERHANA (SVG/HTML OFFLINE-SAFE)
# ==============================================================================
st.markdown("### 🏗️ Arsitektur Sistem Sederhana")
dark = is_dark_mode()
box_bg = "#1E293B" if dark else "#FFFFFF"
box_border = "#334155" if dark else "#CBD5E1"
txt_col = "#F8FAFC" if dark else "#0F172A"
sub_col = "#94A3B8" if dark else "#475569"

st.markdown(
    f"""
    <div style="background:{box_bg};border:1px solid {box_border};border-radius:14px;padding:18px;overflow-x:auto;">
        <div style="display:flex;align-items:center;justify-content:space-between;gap:12px;min-width:720px;text-align:center;">
            <div style="flex:1;padding:14px;border-radius:12px;border:2px solid #2563EB;">
                <div style="font-size:1.5rem;">💳</div>
                <div style="font-weight:700;color:{txt_col};">1. Antarmuka Kasir &amp; Admin</div>
                <div style="font-size:0.8rem;color:{sub_col};">Streamlit UI · RBAC (bcrypt)<br>Kartu Produk · Demo &amp; Simulator</div>
            </div>
            <div style="font-size:1.4rem;font-weight:800;color:#2563EB;">➔</div>
            <div style="flex:1;padding:14px;border-radius:12px;border:2px solid #0D9488;">
                <div style="font-size:1.5rem;">🗄️</div>
                <div style="font-weight:700;color:{txt_col};">2. Basis Data Transaksional</div>
                <div style="font-size:0.8rem;color:{sub_col};">SQLite (siap PostgreSQL)<br>products, transactions, stock_in</div>
            </div>
            <div style="font-size:1.4rem;font-weight:800;color:#0D9488;">➔</div>
            <div style="flex:1;padding:14px;border-radius:12px;border:2px solid #F59E0B;">
                <div style="font-size:1.5rem;">🧠</div>
                <div style="font-weight:700;color:{txt_col};">3. Mesin AI &amp; Evaluasi</div>
                <div style="font-size:0.8rem;color:{sub_col};">LightGBM · Prophet · MA-7<br>Random Forest · K-Means</div>
            </div>
            <div style="font-size:1.4rem;font-weight:800;color:#16A34A;">➔</div>
            <div style="flex:1;padding:14px;border-radius:12px;border:2px solid #16A34A;">
                <div style="font-size:1.5rem;">📦</div>
                <div style="font-weight:700;color:{txt_col};">4. Keputusan &amp; Dampak</div>
                <div style="font-size:0.8rem;color:{sub_col};">Daftar Pesan Hari Ini<br>Penjelasan AI · AI Agent PO · PDF</div>
            </div>
        </div>
    </div>
    """,
    unsafe_allow_html=True,
)

st.divider()

col_road, col_pdf = st.columns([1.6, 1], gap="medium")
with col_road:
    with st.container(border=True):
        st.markdown("### 🚀 Rencana Pengembangan Ke Depan")
        st.markdown(
            """
            1. **Integrasi Barcode Scanner USB & Printer Thermal:** Mempercepat scan item kasir fisik dan cetak struk 58mm/80mm langsung.
            2. **Migrasi Multi-Cabang (PostgreSQL Cloud):** Sinkronisasi stok dan agregasi permintaan antar beberapa cabang minimarket.
            3. **Otomasi Pemesanan ke Supplier (WhatsApp/Email PO):** Mengirim daftar pesanan yang telah disetujui admin langsung ke pemasok.
            4. **Pembayaran Non-Tunai (QRIS Dinamis):** Pencatatan rekonsiliasi pembayaran digital secara otomatis di halaman kasir.
            """
        )

with col_pdf:
    with st.container(border=True):
        st.markdown("### 📄 Unduh Ringkasan Hasil Demo")
        st.write("Ekspor 1 halaman PDF siap presentasi berisi KPI terkini, barang kritis, hasil simulasi dampak pada data dummy, dan akurasi AI.")
        with st.spinner("Menyiapkan berkas PDF ringkasan..."):
            kpi_s = tool_sales_summary(days=30)
            inv_s = tool_get_inventory_status()
            inv_s["top_urgent"] = inv_s.get("items", [])
            imp_s = simulate_impact_comparison(window_days=30)
            perf_s = tool_model_performance()
            pdf_bytes = generate_demo_summary_pdf(kpi_s, inv_s, imp_s, perf_s)

        st.download_button(
            label="📥 Unduh Ringkasan (PDF 1 Halaman)",
            data=pdf_bytes,
            file_name="ringkasan_proyek_kasir_pintar.pdf",
            mime="application/pdf",
            type="primary",
            use_container_width=True,
        )
