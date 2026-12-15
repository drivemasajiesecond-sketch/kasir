"""
Aplikasi Web: Kasir Pintar dengan Prediksi Stok
Mengatur tampilan Landing Page modern, Halaman Login dua kolom (Kasir | Admin),
serta Beranda Dashboard setelah pengguna masuk.
"""

import textwrap

import streamlit as st
import streamlit.components.v1 as st_components

from components import (
    badge_status,
    ensure_session_defaults,
    get_landing_live_snapshot,
    hero,
    is_dark_mode,
    kartu_kpi,
    navbar,
    panel_login,
    render_app_sidebar,
    render_demo_banner_if_active,
)
from demo_engine import activate_demo_mode
from forecast import get_all_restock_recommendations
from generate_dummy_data import reset_and_reload_dummy_data
from styles import apply_global_styles

st.set_page_config(
    page_title="Kasir Pintar — POS & Prediksi Stok AI",
    page_icon="🛒",
    layout="wide",
    initial_sidebar_state="auto",
)

ensure_session_defaults()

# Sinkronkan navigasi view via st.query_params & st.session_state
qp_view = st.query_params.get("view")
if qp_view in ("landing", "login"):
    st.session_state["auth_view"] = qp_view
qp_sec = st.query_params.get("sec", "beranda")


def _scroll_to_anchor_if_set(anchor_id: str) -> None:
    """Menggulir halus ke bagian Landing (#fitur, #cara-kerja, #demo) bila dipilih."""
    if anchor_id in ("fitur", "cara_kerja", "demo"):
        dom_id = "cara-kerja" if anchor_id == "cara_kerja" else anchor_id
        st_components.html(
            f"""
            <script>
            setTimeout(function() {{
                try {{
                    var el = window.parent.document.getElementById("{dom_id}");
                    if (el) el.scrollIntoView({{behavior: "smooth", block: "start"}});
                }} catch(e) {{}}
            }}, 180);
            </script>
            """,
            height=0,
        )


# ==============================================================================
# MODE PUBLIK (SEBELUM LOGIN): LANDING PAGE ATAU HALAMAN LOGIN DUA KOLOM
# ==============================================================================
if not st.session_state.get("logged_in", False):
    current_view = st.session_state.get("auth_view", "landing")

    if current_view == "login":
        apply_global_styles(dark=is_dark_mode(), page_mode="login")
        navbar(active_section="beranda")
        panel_login()
    else:
        apply_global_styles(dark=is_dark_mode(), page_mode="landing")
        active_sec = qp_sec if qp_sec in ("beranda", "fitur", "cara_kerja", "demo") else "beranda"
        navbar(active_section=active_sec)

        with st.spinner("Menyiapkan ringkasan data toko & model AI..."):
            snapshot = get_landing_live_snapshot()

        hero(snapshot)

        # Baris 4 Kartu Statistik di bawah Hero (angka nyata dari SQLite)
        st.markdown('<div style="margin-top:18px;"></div>', unsafe_allow_html=True)
        kartu_kpi([
            {
                "label": "Transaksi Simulasi",
                "value": snapshot["tx_count"],
                "suffix": " struk",
                "icon": "🧾",
                "icon_bg": "rgba(29, 78, 216, 0.12)",
                "icon_color": "#1D4ED8",
                "delta": "Tercatat otomatis di SQLite",
                "delta_dir": "up",
            },
            {
                "label": "Produk Terkelola",
                "value": snapshot["prod_count"],
                "suffix": " SKU",
                "icon": "📦",
                "icon_bg": "rgba(249, 115, 22, 0.13)",
                "icon_color": "#F97316",
                "delta": "6 kategori minimarket",
                "delta_dir": "flat",
            },
            {
                "label": "Cakupan Data Historis",
                "value": snapshot["day_count"],
                "suffix": " hari",
                "icon": "📅",
                "icon_bg": "rgba(13, 148, 136, 0.13)",
                "icon_color": "#0D9488",
                "delta": "Pola akhir pekan & gajian",
                "delta_dir": "up",
            },
            {
                "label": "Mesin Prediksi AI",
                "value_text": "LightGBM + Prophet",
                "icon": "🧠",
                "icon_bg": "rgba(251, 191, 36, 0.22)",
                "icon_color": "#D97706",
                "delta": f"Akurasi uji {snapshot['acc_pct']:.1f}% ({snapshot['acc_source']})",
                "delta_dir": "up",
            },
        ])

        # Bagian FITUR UNGGULAN (4 Kartu Ikon)
        st.markdown('<div id="fitur" style="padding-top:34px;"></div>', unsafe_allow_html=True)
        st.markdown(
            textwrap.dedent(
                """
                <div class="kp-section-kicker">FITUR UNGGULAN</div>
                <h2 style="font-size:clamp(26px, 3vw, 36px);margin:0 0 8px 0;">Dirancang untuk Toko Kecil, Didukung AI Akurat</h2>
                <p class="kp-muted" style="max-width:680px;margin-bottom:20px;">
                    Setiap fitur memadukan kecepatan transaksi kasir dengan kecerdasan prediksi permintaan agar pemilik toko mengambil keputusan berdasar data.
                </p>
                """
            ).strip(),
            unsafe_allow_html=True,
        )

        f1, f2, f3, f4 = st.columns(4, gap="medium")
        feature_cards = [
            (
                f1,
                "💳",
                "rgba(29, 78, 216, 0.12)",
                "#1D4ED8",
                "Kasir Cepat & Struk Digital",
                "Kartu produk berikon kategori, badge stok otomatis, nominal cepat, dan cetak struk instan.",
            ),
            (
                f2,
                "🔮",
                "rgba(249, 115, 22, 0.14)",
                "#F97316",
                "Prediksi Stok 14 Hari",
                "Memilih model terbaik per produk (LightGBM, Prophet, atau MA-7) dan menghitung kapan stok habis.",
            ),
            (
                f3,
                "🎛️",
                "rgba(13, 148, 136, 0.14)",
                "#0D9488",
                "Simulator 'Bagaimana Jika?'",
                "Uji lonjakan promo, Lebaran, atau keterlambatan pemasok lewat slider interaktif secara langsung.",
            ),
            (
                f4,
                "🏆",
                "rgba(251, 191, 36, 0.22)",
                "#D97706",
                "Penjelasan AI & Dampak Jujur",
                "Alasan rekomendasi dalam bahasa manusia serta perbandingan simulasi restok manual vs AI pada data dummy.",
            ),
        ]
        for col_obj, icon_f, bg_f, col_f, title_f, desc_f in feature_cards:
            with col_obj:
                st.markdown(
                    textwrap.dedent(
                        f"""
                        <div class="kp-card">
                            <div class="kp-icon-circle" style="background:{bg_f};color:{col_f};">{icon_f}</div>
                            <h4 style="margin:0 0 8px 0;font-size:1.05rem;">{title_f}</h4>
                            <p class="kp-muted" style="margin:0;font-size:0.89rem;line-height:1.55;">{desc_f}</p>
                        </div>
                        """
                    ).strip(),
                    unsafe_allow_html=True,
                )

        # Bagian CARA KERJA (4 Langkah: Kasir -> Data -> Prediksi -> Rekomendasi pesan)
        st.markdown('<div id="cara-kerja" style="padding-top:38px;"></div>', unsafe_allow_html=True)
        st.markdown(
            textwrap.dedent(
                """
                <div class="kp-section-kicker">CARA KERJA SISTEM</div>
                <h2 style="font-size:clamp(26px, 3vw, 36px);margin:0 0 8px 0;">Dari Struk Kasir Menjadi Daftar Pesanan Cerdas</h2>
                <p class="kp-muted" style="max-width:660px;margin-bottom:20px;">
                    Empat langkah otomatis yang berjalan di latar belakang tanpa memerlukan keahlian ilmu data dari kasir maupun pemilik toko.
                </p>
                """
            ).strip(),
            unsafe_allow_html=True,
        )

        w1, w2, w3, w4 = st.columns(4, gap="medium")
        steps_flow = [
            (w1, "01", "Kasir", "Kasir melayani pembeli seperti biasa; stok fisik berkurang otomatis secara atomik."),
            (w2, "02", "Data", "Setiap transaksi memperbarui riwayat harian, hari gajian, dan tren mingguan di SQLite."),
            (w3, "03", "Prediksi", "AI meramalkan kebutuhan 14 hari ke depan dan risiko habis stok 7 hari (Random Forest)."),
            (w4, "04", "Rekomendasi Pesan", "Sistem menampilkan daftar barang kritis beserta jumlah PO optimal dan penjelasan bahasa manusia."),
        ]
        for col_w, num_w, title_w, desc_w in steps_flow:
            with col_w:
                st.markdown(
                    textwrap.dedent(
                        f"""
                        <div class="kp-card">
                            <div style="display:flex;align-items:center;justify-content:space-between;margin-bottom:12px;">
                                <span style="padding:4px 12px;border-radius:999px;background:rgba(29,78,216,0.12);color:#1D4ED8;font-weight:800;font-size:0.8rem;">LANGKAH {num_w}</span>
                                <span style="color:#F97316;font-weight:800;">➔</span>
                            </div>
                            <h4 style="margin:0 0 8px 0;font-size:1.08rem;">{title_w}</h4>
                            <p class="kp-muted" style="margin:0;font-size:0.89rem;line-height:1.55;">{desc_w}</p>
                        </div>
                        """
                    ).strip(),
                    unsafe_allow_html=True,
                )

        # Bagian DEMO INTERAKTIF (#demo)
        st.markdown('<div id="demo" style="padding-top:38px;"></div>', unsafe_allow_html=True)
        with st.container(border=True):
            d_left, d_right = st.columns([1.8, 1], vertical_alignment="center", gap="large")
            with d_left:
                st.markdown(
                    textwrap.dedent(
                        """
                        <div class="kp-section-kicker">SIAP PRESENTASI 3 MENIT</div>
                        <h3 style="margin:0 0 8px 0;font-size:1.65rem;">Uji Skenario "Senin Pagi di Minimarket" Sekarang</h3>
                        <p class="kp-muted" style="margin:0;">
                            Masuk ke Mode Demo tanpa mengetik password, simulasikan hari ramai dengan live counter,
                            ubah slider Simulator "Bagaimana Jika?", lalu lihat perbandingan dampaknya secara jujur.
                        </p>
                        """
                    ).strip(),
                    unsafe_allow_html=True,
                )
            with d_right:
                if st.button("➔ Coba Demo Interaktif", key="landing_bottom_demo", type="primary", use_container_width=True):
                    activate_demo_mode()
                    st.toast("Mode Demo aktif! Ikuti panduan langkah di sidebar.", icon="🎬")
                    st.switch_page("pages/1_Kasir.py")
                if st.button("🔒 Masuk Portal Akun", key="landing_bottom_login", type="secondary", use_container_width=True):
                    st.session_state["auth_view"] = "login"
                    st.query_params["view"] = "login"
                    st.rerun()

        _scroll_to_anchor_if_set(qp_sec)

# ==============================================================================
# MODE APLIKASI (SETELAH LOGIN): BERANDA DASHBOARD & NAVIGASI PERAN
# ==============================================================================
else:
    render_app_sidebar("beranda")
    render_demo_banner_if_active()

    user = st.session_state["user"]
    role = user["role"]
    role_text = "Administrator" if role == "admin" else "Kasir"

    st.markdown(
        f'<div class="kp-section-kicker">BERANDA {role_text.upper()}</div>',
        unsafe_allow_html=True,
    )
    st.title(f"Selamat Datang, {user['username'].capitalize()}")
    st.caption("Pilih modul di bawah ini atau gunakan menu navigasi di sidebar kiri.")

    if role == "admin":
        @st.cache_data(ttl=120, show_spinner=False)
        def _home_admin_snapshot():
            snap = get_landing_live_snapshot()
            df_rec = get_all_restock_recommendations()
            kritis_n = int((df_rec["status"] == "Kritis").sum()) if not df_rec.empty else 0
            reorder_n = int((df_rec["status"] == "Segera restok").sum()) if not df_rec.empty else 0
            aman_n = int((df_rec["status"] == "Aman").sum()) if not df_rec.empty else 0
            return snap, kritis_n, reorder_n, aman_n

        snap, kritis_n, reorder_n, aman_n = _home_admin_snapshot()
        kartu_kpi([
            {
                "label": "Total Transaksi",
                "value": snap["tx_count"],
                "suffix": " tx",
                "icon": "🧾",
                "icon_bg": "rgba(29, 78, 216, 0.12)",
                "icon_color": "#1D4ED8",
                "delta": f"{snap['day_count']} hari data aktif",
                "delta_dir": "up",
            },
            {
                "label": "Stok Kritis",
                "value": kritis_n,
                "suffix": " SKU",
                "icon": "🚨",
                "icon_bg": "rgba(220, 38, 38, 0.13)",
                "icon_color": "#DC2626",
                "delta": "Perlu dipesan hari ini",
                "delta_dir": "down" if kritis_n > 0 else "flat",
            },
            {
                "label": "Segera Restok",
                "value": reorder_n,
                "suffix": " SKU",
                "icon": "⏳",
                "icon_bg": "rgba(249, 115, 22, 0.14)",
                "icon_color": "#F97316",
                "delta": "Mendekati reorder point",
                "delta_dir": "flat",
            },
            {
                "label": "Stok Aman",
                "value": aman_n,
                "suffix": " SKU",
                "icon": "✅",
                "icon_bg": "rgba(22, 163, 74, 0.14)",
                "icon_color": "#16A34A",
                "delta": f"Dari total {snap['prod_count']} barang",
                "delta_dir": "up",
            },
        ])

        st.markdown(
            f'<div style="display:flex;gap:8px;flex-wrap:wrap;margin:6px 0 18px 0;">'
            f'{badge_status("Aman")} {badge_status("Segera restok")} {badge_status("Kritis")}'
            f'</div>',
            unsafe_allow_html=True,
        )

        r1_c1, r1_c2, r1_c3, r1_c4 = st.columns(4)
        with r1_c1:
            with st.container(border=True):
                st.markdown("#### 💳 Kasir")
                st.caption("Kartu produk berikon, keranjang interaktif, nominal cepat, dan struk digital.")
                st.page_link("pages/1_Kasir.py", label="Buka Kasir", icon="🛒")
        with r1_c2:
            with st.container(border=True):
                st.markdown("#### 📊 Dashboard & Laporan")
                st.caption("KPI beranimasi, filter mingguan/kategori, dan heatmap jam ramai.")
                st.page_link("pages/3_Laporan_Penjualan.py", label="Buka Dashboard", icon="📈")
        with r1_c3:
            with st.container(border=True):
                st.markdown("#### 🔮 Prediksi & Simulator")
                st.caption("Gauge stok, penjelasan bahasa manusia, & Simulator 'Bagaimana Jika?'.")
                st.page_link("pages/4_Prediksi_Stok.py", label="Buka Prediksi", icon="💡")
        with r1_c4:
            with st.container(border=True):
                st.markdown("#### 🏆 Dampak Simulasi")
                st.caption("Bandingkan restok manual vs AI pada data simulasi secara jujur.")
                st.page_link("pages/8_Dampak.py", label="Lihat Dampak", icon="📊")

        r2_c1, r2_c2, r2_c3, r2_c4 = st.columns(4)
        with r2_c1:
            with st.container(border=True):
                st.markdown("#### 📦 Manajemen Barang")
                st.caption("CRUD barang, restok manual, log stok masuk, dan impor CSV.")
                st.page_link("pages/2_Manajemen_Barang.py", label="Kelola Barang", icon="📋")
        with r2_c2:
            with st.container(border=True):
                st.markdown("#### 🧪 Evaluasi Model AI")
                st.caption("Akurasi training/testing LightGBM, Prophet, Moving Average, & RF.")
                st.page_link("pages/5_Evaluasi_Model.py", label="Evaluasi AI", icon="🔬")
        with r2_c3:
            with st.container(border=True):
                st.markdown("#### 🤖 AI Agent Toko")
                st.caption("Asisten agen tool-calling untuk audit toko dan rencana PO otomatis.")
                st.page_link("pages/7_AI_Agent.py", label="Buka AI Agent", icon="🤖")
        with r2_c4:
            with st.container(border=True):
                st.markdown("#### ℹ️ Tentang & PDF")
                st.caption("Arsitektur sistem, rencana pengembangan, & unduh ringkasan PDF.")
                st.page_link("pages/9_Tentang_Proyek.py", label="Tentang Proyek", icon="📄")

        with st.expander("⚙️ Alat Admin: Reset Data Dummy (Seed 42)"):
            st.caption("Mengembalikan seluruh transaksi & stok ke data simulasi awal 90 hari.")
            if st.button("🔄 Reset Data Dummy Sekarang", use_container_width=False):
                with st.spinner("Mereset basis data ke kondisi awal..."):
                    summary = reset_and_reload_dummy_data()
                    st.cache_data.clear()
                st.toast(f"Basis data di-reset ({summary['total_transaksi']:,} transaksi).", icon="✅")
                st.rerun()
    else:
        c_k1, c_k2 = st.columns([1.2, 1.8])
        with c_k1:
            with st.container(border=True):
                st.markdown("### 💳 Kasir")
                st.write("Proses transaksi penjualan, pilih barang dengan kartu interaktif, dan cetak struk.")
                st.page_link("pages/1_Kasir.py", label="Buka Halaman Kasir", icon="🛒")
        with c_k2:
            with st.container(border=True):
                st.markdown("### 🔒 Akses Terbatas")
                st.write(
                    "Sesuai hak akses peran Kasir, menu laporan, prediksi stok, dan pengaturan hanya dapat dibuka oleh Administrator."
                )
