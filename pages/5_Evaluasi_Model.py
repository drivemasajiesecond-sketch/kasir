"""
Halaman Evaluasi Model Machine Learning:
Perbandingan Metrik Error (Moving Average vs Prophet vs LightGBM),
Grafik Aktual vs Prediksi pada Periode Uji, Feature Importance, dan Pelatihan Ulang.
Khusus untuk Administrator.
"""

import streamlit as st
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go

from database import get_db_connection
from evaluation import run_backtesting
from ml_forecast import train_global_ml_model, train_stockout_classifier
from components import get_plotly_template, render_app_sidebar, render_demo_banner_if_active

st.set_page_config(page_title="Evaluasi Model ML - Kasir Pintar", page_icon="🧪", layout="wide")

render_app_sidebar("evaluasi")

if "logged_in" not in st.session_state or not st.session_state["logged_in"]:
    st.warning("⚠️ Anda harus masuk terlebih dahulu untuk mengakses halaman ini.")
    st.page_link("app.py", label="Kembali ke Halaman Login", icon="🔐")
    st.stop()

if st.session_state["user"]["role"] != "admin":
    st.error("⛔ Akses Ditolak! Halaman Evaluasi Model hanya dapat dibuka oleh Administrator.")
    st.page_link("pages/1_Kasir.py", label="Kembali ke Halaman Kasir", icon="💳")
    st.stop()

render_demo_banner_if_active()

st.title("🧪 Evaluasi & Perbandingan Model Machine Learning")
st.caption(
    "Backtesting temporal 14 hari terakhir untuk mengevaluasi akurasi Moving Average 7-Hari, Facebook Prophet, "
    "dan LightGBM secara objektif tanpa kebocoran data (*data leakage*)."
)


@st.cache_data(ttl=3600, show_spinner=False)
def get_cached_backtesting_results():
    return run_backtesting(test_days=14, save_to_db=True)


col_title, col_btn = st.columns([3, 1])
with col_btn:
    if st.button("🔄 Latih Ulang Model Sekarang", type="primary", use_container_width=True, help="Jalankan kembali pelatihan model LightGBM dan backtesting"):
        st.cache_data.clear()
        with st.spinner("Melatih ulang model Machine Learning dan mengevaluasi data..."):
            train_global_ml_model(save_model=True)
            train_stockout_classifier(save_model=True)
            run_backtesting(test_days=14, save_to_db=True)
        st.success("Model berhasil dilatih ulang dan hasil backtesting diperbarui!")
        st.rerun()

with st.spinner("Memuat hasil evaluasi dan perbandingan model..."):
    results = get_cached_backtesting_results()

st.markdown("### 📊 Perbandingan Performa Keseluruhan (Training vs Testing)")
st.caption("Akurasi peramalan dihitung sebagai `100% - WAPE` pada data latih dan periode uji 14 hari terakhir (tanpa kebocoran data).")

overall = results["overall_metrics"]
train_m = results.get("train_metrics", {})
stockout_m = results.get("stockout_metrics", {})

col_m1, col_m2, col_m3, col_m4 = st.columns(4)

with col_m1:
    with st.container(border=True):
        st.markdown("#### 1️⃣ Moving Average (7H)")
        st.metric("Akurasi Testing", f"{overall['Moving Average']['accuracy_pct']:.2f}%")
        st.metric("Akurasi Training", f"{train_m.get('Moving Average', {}).get('accuracy_pct', 0.0):.2f}%")
        c1, c2 = st.columns(2)
        c1.metric("WAPE Uji", f"{overall['Moving Average']['wape'] * 100:.2f}%")
        c2.metric("MAE", f"{overall['Moving Average']['mae']:.2f}")

with col_m2:
    with st.container(border=True):
        st.markdown("#### 2️⃣ Facebook Prophet")
        st.metric("Akurasi Testing", f"{overall['Prophet']['accuracy_pct']:.2f}%")
        st.metric("Akurasi Training", f"{train_m.get('Prophet', {}).get('accuracy_pct', 0.0):.2f}%")
        c1, c2 = st.columns(2)
        c1.metric("WAPE Uji", f"{overall['Prophet']['wape'] * 100:.2f}%")
        c2.metric("MAE", f"{overall['Prophet']['mae']:.2f}")

with col_m3:
    with st.container(border=True):
        st.markdown("#### 3️⃣ LightGBM (Global)")
        st.metric("Akurasi Testing", f"{overall['LightGBM']['accuracy_pct']:.2f}%")
        st.metric("Akurasi Training", f"{train_m.get('LightGBM', {}).get('accuracy_pct', 0.0):.2f}%")
        c1, c2 = st.columns(2)
        c1.metric("WAPE Uji", f"{overall['LightGBM']['wape'] * 100:.2f}%")
        c2.metric("MAE", f"{overall['LightGBM']['mae']:.2f}")

with col_m4:
    with st.container(border=True):
        st.markdown("#### 4️⃣ Risiko Stok (RF)")
        st.metric("Akurasi Testing", f"{stockout_m.get('test_accuracy', 0.0):.2f}%")
        st.metric("Akurasi Training", f"{stockout_m.get('train_accuracy', 0.0):.2f}%")
        st.caption("Klasifikasi stok habis dalam 7 hari (Random Forest Classifier)")

st.divider()

st.markdown("### 🔍 Kepentingan Fitur (Feature Importance) - Model Global")
st.caption("Menunjukkan faktor-faktor yang paling memengaruhi prediksi penjualan harian.")

feat_imp = results["feature_importances"]
if feat_imp:
    df_feat = pd.DataFrame([
        {"Fitur": k, "Tingkat Kepentingan": v} for k, v in feat_imp.items()
    ]).sort_values(by="Tingkat Kepentingan", ascending=True)

    fig_imp = px.bar(
        df_feat,
        x="Tingkat Kepentingan",
        y="Fitur",
        orientation="h",
        color="Tingkat Kepentingan",
        color_continuous_scale="Blues",
        labels={"Fitur": "Nama Fitur", "Tingkat Kepentingan": "Skor Kepentingan (Gain / Splits)"},
        template=get_plotly_template(),
    )
    fig_imp.update_layout(margin=dict(l=20, r=20, t=20, b=20), height=380)
    st.plotly_chart(fig_imp, use_container_width=True)

st.divider()

st.markdown("### 📈 Visualisasi Aktual vs Prediksi pada Periode Uji (14 Hari)")

df_avp = results["actual_vs_pred"]
if not df_avp.empty:
    prod_options = sorted(list(df_avp["product_name"].unique()))
    selected_prod_for_avp = st.selectbox("Pilih Produk untuk Dilihat Grafiknya:", prod_options)

    prod_avp = df_avp[df_avp["product_name"] == selected_prod_for_avp].sort_values(by="date")

    fig_avp = go.Figure()
    fig_avp.add_trace(go.Scatter(
        x=prod_avp["date"],
        y=prod_avp["actual"],
        mode="lines+markers",
        name="Data Aktual (Kenyataan)",
        line=dict(color="#198754", width=3),
        marker=dict(size=8, symbol="circle"),
    ))
    fig_avp.add_trace(go.Scatter(
        x=prod_avp["date"],
        y=prod_avp["pred_ma"],
        mode="lines+markers",
        name="Prediksi Moving Average 7H",
        line=dict(color="#6c757d", width=2, dash="dot"),
    ))
    fig_avp.add_trace(go.Scatter(
        x=prod_avp["date"],
        y=prod_avp["pred_prophet"],
        mode="lines+markers",
        name="Prediksi Prophet",
        line=dict(color="#fd7e14", width=2, dash="dash"),
    ))
    fig_avp.add_trace(go.Scatter(
        x=prod_avp["date"],
        y=prod_avp["pred_lgbm"],
        mode="lines+markers",
        name="Prediksi LightGBM",
        line=dict(color="#0d6efd", width=2.5),
        marker=dict(size=6, symbol="diamond"),
    ))

    fig_avp.update_layout(
        title=f"Perbandingan Aktual vs Prediksi Model: {selected_prod_for_avp}",
        xaxis_title="Tanggal Uji (14 Hari Terakhir)",
        yaxis_title="Kuantitas Terjual (Unit)",
        template=get_plotly_template(),
        hovermode="x unified",
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
        margin=dict(l=20, r=20, t=50, b=20),
    )
    st.plotly_chart(fig_avp, use_container_width=True)

st.divider()

st.markdown("### 📋 Tabel Perbandingan WAPE & Model Terbaik Per Barang")
st.caption("Model dengan WAPE terendah akan dipilih secara otomatis untuk peramalan produk terkait.")

df_comp = results["comparison_table"].copy()
if not df_comp.empty:
    df_comp["WAPE MA (%)"] = (df_comp["ma_wape"] * 100).round(1)
    df_comp["WAPE Prophet (%)"] = (df_comp["prophet_wape"] * 100).round(1)
    df_comp["WAPE LightGBM (%)"] = (df_comp["lgbm_wape"] * 100).round(1)
    df_comp["Akurasi LightGBM (%)"] = (100.0 - df_comp["lgbm_wape"] * 100).clip(lower=0.0).round(1)

    display_comp = df_comp[[
        "product_name", "category", "WAPE MA (%)", "WAPE Prophet (%)", "WAPE LightGBM (%)", "Akurasi LightGBM (%)", "best_model"
    ]].rename(columns={
        "product_name": "Nama Produk",
        "category": "Kategori",
        "best_model": "Model Terbaik Terpilih",
    })

    st.dataframe(
        display_comp,
        use_container_width=True,
        hide_index=True,
    )
