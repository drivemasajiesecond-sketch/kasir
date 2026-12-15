"""
Halaman AI Agent Kasir Pintar:
Asisten agen otonom berbasis Tool-Calling untuk menganalisis stok kritis,
meramalkan permintaan barang, memantau laporan penjualan, memeriksa akurasi model AI,
serta menyusun dan mengeksekusi rencana restok (dengan konfirmasi admin).
Hanya dapat diakses oleh Pengguna dengan Peran Administrator.
"""

import os
import streamlit as st
import pandas as pd
import plotly.graph_objects as go

from ai_agent import KasirPintarAgent, execute_restock_plan
from database import format_rupiah
from components import get_plotly_template, render_app_sidebar, render_demo_banner_if_active

st.set_page_config(page_title="AI Agent Toko - Kasir Pintar", page_icon="🤖", layout="wide")

render_app_sidebar("agent")

if "logged_in" not in st.session_state or not st.session_state["logged_in"]:
    st.warning("⚠️ Anda harus masuk terlebih dahulu untuk mengakses halaman ini.")
    st.page_link("app.py", label="Kembali ke Halaman Login", icon="🔐")
    st.stop()

if st.session_state["user"]["role"] != "admin":
    st.error("⛔ Akses Ditolak! Halaman AI Agent hanya dapat dibuka oleh Administrator.")
    st.page_link("pages/1_Kasir.py", label="Kembali ke Halaman Kasir", icon="💳")
    st.stop()

if "agent_messages" not in st.session_state:
    st.session_state["agent_messages"] = []
if "agent_pending_plan" not in st.session_state:
    st.session_state["agent_pending_plan"] = None
if "gemini_api_key_ui" not in st.session_state:
    st.session_state["gemini_api_key_ui"] = os.environ.get("GEMINI_API_KEY", "")

render_demo_banner_if_active()

with st.expander("⚙️ Pengaturan Mode AI Agent (Opsional Gemini API Key)"):
    col_cfg1, col_cfg2 = st.columns([2, 1], vertical_alignment="bottom")
    with col_cfg1:
        gemini_key = st.text_input(
            "Gemini API Key (Opsional):",
            value=st.session_state["gemini_api_key_ui"],
            type="password",
            help="Kosongkan untuk memakai Agen Otonom Lokal (100% offline/gratis). Isi jika ingin mengaktifkan penalaran Gemini LLM.",
        )
        st.session_state["gemini_api_key_ui"] = gemini_key
    with col_cfg2:
        if st.button("🧹 Bersihkan Riwayat Chat", use_container_width=True):
            st.session_state["agent_messages"] = []
            st.session_state["agent_pending_plan"] = None
            st.rerun()

    if gemini_key.strip():
        st.success("Mode Aktif: **Gemini Function-Calling + Fallback Lokal**")
    else:
        st.info("Mode Aktif: **Agen Otonom Lokal** *(berjalan penuh tanpa API key)*")

st.title("🤖 AI Agent Asisten Toko Minimarket")
st.caption(
    "Agen cerdas dengan kemampuan *Tool-Calling* langsung ke basis data SQLite & model AI (LightGBM, Prophet, Random Forest, K-Means) "
    "untuk membantu keputusan stok, laporan omzet, dan eksekusi restok."
)

agent = KasirPintarAgent(gemini_api_key=st.session_state["gemini_api_key_ui"])


def _handle_prompt(prompt_text: str) -> None:
    """Mengirim prompt ke AI Agent dan menyimpan hasil beserta metadata ke session state."""
    st.session_state["agent_messages"].append({"role": "user", "content": prompt_text})
    res = agent.ask(prompt_text)
    if res.get("action_plan") and res["action_plan"].get("items"):
        st.session_state["agent_pending_plan"] = res["action_plan"]
    st.session_state["agent_messages"].append({
        "role": "assistant",
        "content": res["answer"],
        "mode": res.get("mode", "AI Agent"),
        "trace": res.get("trace", []),
        "table": res.get("table"),
        "chart_df": res.get("chart_df"),
    })


st.markdown("##### ⚡ Perintah Cepat ke AI Agent:")
q_cols = st.columns(4)
quick_prompts = [
    ("📋 Audit Toko Hari Ini", "Jalankan audit kondisi toko hari ini"),
    ("🔴 Cek Stok Kritis", "Barang apa saja yang stoknya kritis dan perlu dipesan?"),
    ("🔮 Prediksi Indomie", "Prediksi stok Indomie Goreng 14 hari ke depan"),
    ("💰 Omzet & Laba 7H", "Berapa omzet, laba, dan produk terlaris 7 hari terakhir?"),
]
for col, (btn_label, prompt_val) in zip(q_cols, quick_prompts):
    if col.button(btn_label, use_container_width=True):
        with st.spinner("AI Agent sedang menganalisis data toko..."):
            _handle_prompt(prompt_val)
        st.rerun()

q_cols2 = st.columns(3)
quick_prompts2 = [
    ("⏳ Cek Barang Slow-Moving", "Cek barang slow-moving dan segmentasi K-Means / ABC"),
    ("🧪 Cek Akurasi Model AI", "Bagaimana akurasi training dan testing model AI saat ini?"),
    ("🛒 Buat Rencana Restok Kritis", "Buatkan rencana restok untuk semua barang kritis"),
]
for col, (btn_label, prompt_val) in zip(q_cols2, quick_prompts2):
    if col.button(btn_label, use_container_width=True):
        with st.spinner("AI Agent sedang menjalankan tools..."):
            _handle_prompt(prompt_val)
        st.rerun()

st.divider()

if not st.session_state["agent_messages"]:
    with st.chat_message("assistant", avatar="🤖"):
        st.markdown(
            "Halo! Saya **AI Agent Kasir Pintar**. Anda dapat menanyakan kondisi stok, prediksi penjualan produk tertentu, "
            "omzet & laba, barang *slow-moving*, performa akurasi AI, atau meminta saya membuatkan **rencana restok otomatis**.\n\n"
            "Klik salah satu tombol **Perintah Cepat** di atas atau ketik pertanyaan Anda di bawah."
        )

for idx, msg in enumerate(st.session_state["agent_messages"]):
    avatar = "🧑‍💼" if msg["role"] == "user" else "🤖"
    with st.chat_message(msg["role"], avatar=avatar):
        st.markdown(msg["content"])

        if msg["role"] == "assistant":
            trace = msg.get("trace") or []
            if trace:
                with st.expander(f"🛠️ Jejak Pemanggilan Tool ({msg.get('mode', 'AI Agent')})"):
                    for step_i, t in enumerate(trace, start=1):
                        st.markdown(f"**Langkah {step_i}:** `{t['tool']}` | Argumen: `{t.get('args', {})}` → _{t.get('summary', '')}_")

            chart_df = msg.get("chart_df")
            if isinstance(chart_df, pd.DataFrame) and not chart_df.empty:
                fig_fc = go.Figure()
                fig_fc.add_trace(go.Scatter(
                    x=chart_df["tanggal"],
                    y=chart_df["prediksi_unit"],
                    mode="lines+markers",
                    name="Prediksi Permintaan",
                    line=dict(color="#0d6efd", width=2.5),
                ))
                fig_fc.add_trace(go.Scatter(
                    x=chart_df["tanggal"],
                    y=chart_df["batas_atas"],
                    mode="lines",
                    line=dict(width=0),
                    showlegend=False,
                ))
                fig_fc.add_trace(go.Scatter(
                    x=chart_df["tanggal"],
                    y=chart_df["batas_bawah"],
                    mode="lines",
                    line=dict(width=0),
                    fill="tonexty",
                    fillcolor="rgba(13, 110, 253, 0.15)",
                    name="Rentang Keyakinan (80%)",
                ))
                fig_fc.update_layout(
                    title="Proyeksi Permintaan 14 Hari ke Depan",
                    xaxis_title="Tanggal",
                    yaxis_title="Unit",
                    template=get_plotly_template(),
                    height=320,
                    margin=dict(l=20, r=20, t=40, b=20),
                )
                st.plotly_chart(fig_fc, use_container_width=True, key=f"agent_chart_{idx}")

            tbl = msg.get("table")
            if isinstance(tbl, pd.DataFrame) and not tbl.empty:
                st.dataframe(tbl, use_container_width=True, hide_index=True)

# Konfirmasi Aksi Otonom (Eksekusi Restok) jika ada rencana restok tertunda
pending_plan = st.session_state.get("agent_pending_plan")
if pending_plan and pending_plan.get("items"):
    with st.container(border=True):
        st.markdown("#### ⚡ Konfirmasi Aksi AI Agent: Eksekusi Restok Otomatis")
        st.write(
            f"Agen menyiapkan restok untuk **{len(pending_plan['items'])} produk** "
            f"(Total: **{pending_plan['total_units']:,} unit** | "
            f"Estimasi Modal: **{format_rupiah(pending_plan['total_estimated_cost'])}**)."
        )
        c_act1, c_act2 = st.columns([1.5, 1])
        with c_act1:
            if st.button("✅ Eksekusi Restok Sekarang (Simpan ke SQLite)", type="primary", use_container_width=True):
                res_exec = execute_restock_plan(pending_plan["items"])
                st.cache_data.clear()
                st.session_state["agent_pending_plan"] = None
                st.session_state["agent_messages"].append({
                    "role": "assistant",
                    "content": (
                        f"✅ **Aksi Restok Berhasil Dieksekusi!**\n"
                        f"- Jumlah SKU diperbarui: **{res_exec['executed']} barang**\n"
                        f"- Total unit masuk ke stok fisik & log `stock_in`: **+{res_exec['total_units']:,} unit**"
                    ),
                    "mode": "Eksekusi Aksi AI Agent",
                    "trace": [{"tool": "execute_restock_plan", "args": {"items_count": res_exec["executed"]}, "summary": f"+{res_exec['total_units']} unit masuk ke SQLite"}],
                })
                st.rerun()
        with c_act2:
            if st.button("❌ Abaikan Rencana Ini", type="secondary", use_container_width=True):
                st.session_state["agent_pending_plan"] = None
                st.rerun()

user_prompt = st.chat_input("Tanyakan sesuatu pada AI Agent... (contoh: Prediksi Air Mineral Aqua, atau Cek stok kritis)")
if user_prompt:
    with st.spinner("AI Agent sedang berpikir dan memanggil tools..."):
        _handle_prompt(user_prompt)
    st.rerun()
