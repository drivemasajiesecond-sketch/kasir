"""
Halaman Prediksi Stok & Simulator "Bagaimana Jika?":
- Daftar Perlu Dipesan Hari Ini dengan indikator visual stok & perkiraan habis (hari)
- Penjelasan AI dalam bahasa manusia berbasis aturan + tombol "Mengapa prediksi ini?"
- Simulator "Bagaimana Jika?" (permintaan, lead time, stok pengaman) & grafik sebelum/sesudah
- Gauge stok per barang & grafik riwayat vs prediksi 14 hari
- Peringatan barang slow-moving
Hanya dapat diakses oleh Pengguna dengan Peran Administrator.
"""

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from database import add_stock, format_rupiah, get_all_products
from demo_engine import mark_demo_step
from forecast import (
    calculate_restock_recommendation,
    create_forecast_plot,
    forecast_product_demand,
    get_all_restock_recommendations,
    get_slow_moving_products,
)
from simulator import (
    generate_human_explanation,
    prepare_simulation_base,
    run_what_if_simulation,
)
from components import (
    badge_status,
    get_plotly_template,
    kartu_kpi,
    render_app_sidebar,
    render_demo_banner_if_active,
)

st.set_page_config(page_title="Prediksi & Simulator - Kasir Pintar", page_icon="🔮", layout="wide")

render_app_sidebar("prediksi")

if "logged_in" not in st.session_state or not st.session_state["logged_in"]:
    st.warning("⚠️ Anda harus masuk terlebih dahulu untuk mengakses halaman ini.")
    st.page_link("app.py", label="Kembali ke Halaman Login", icon="🔐")
    st.stop()

if st.session_state["user"]["role"] != "admin":
    st.error("⛔ Akses Ditolak! Halaman Prediksi Stok hanya dapat dibuka oleh Administrator.")
    st.page_link("pages/1_Kasir.py", label="Kembali ke Halaman Kasir", icon="💳")
    st.stop()

mark_demo_step("step3_pred")
mark_demo_step("step4_order")
render_demo_banner_if_active()

st.title("🔮 Prediksi Kebutuhan Stok & Simulator Bisnis")
st.caption(
    "Mengubah data transaksi menjadi peringatan stok habis, penjelasan bahasa manusia, daftar pesan otomatis, "
    "serta simulasi 'Bagaimana Jika?' secara instan."
)


@st.cache_data(ttl=600, show_spinner=False)
def _cached_all_restock():
    return get_all_restock_recommendations()


@st.cache_data(ttl=600, show_spinner=False)
def _cached_sim_base():
    return prepare_simulation_base()


@st.cache_data(ttl=600, show_spinner=False)
def _cached_slow_moving():
    return get_slow_moving_products(days_threshold=30)


@st.cache_data(ttl=600, show_spinner=False)
def _cached_single_forecast(product_id: int):
    return forecast_product_demand(product_id, horizon_days=14)


tpl = get_plotly_template()

tab_order_today, tab_simulator, tab_chart_detail, tab_slow_moving = st.tabs([
    "🚨 Perlu Dipesan Hari Ini",
    "🎛️ Simulator 'Bagaimana Jika?'",
    "📈 Gauge & Grafik Per Barang",
    "⏳ Peringatan Slow-Moving",
])

# ==============================================================================
# TAB 1: PERLU DIPESAN HARI INI + PENJELASAN AI BAHASA MANUSIA
# ==============================================================================
with tab_order_today:
    st.subheader("Daftar Rekomendasi Pemesanan Barang (Restok Hari Ini)")

    with st.spinner("Menghitung peramalan permintaan dan status stok seluruh barang..."):
        df_rec = _cached_all_restock()
        sim_base = _cached_sim_base()
        base_map = {b["product_id"]: b for b in sim_base}

    if df_rec.empty:
        st.info("Belum ada data barang untuk dianalisis.")
    else:
        df_rec = df_rec.copy()
        # Hitung indikator visual & perkiraan stok habis dalam X hari
        est_days_list = []
        color_badge_list = []
        for _, r in df_rec.iterrows():
            pid = int(r["product_id"])
            base_it = base_map.get(pid, {})
            yhat_list = base_it.get("yhat_14d", [])
            avg_d = sum(yhat_list) / len(yhat_list) if yhat_list else 0.0
            days_left = round(int(r["current_stock"]) / avg_d, 1) if avg_d > 0.05 else 999.0
            est_days_list.append("Slow / >90h" if days_left >= 90 else f"{days_left:.1f} hari")

            if r["status"] == "Kritis":
                color_badge_list.append("🔴 Kritis")
            elif r["status"] == "Segera restok":
                color_badge_list.append("🟡 Segera restok")
            else:
                color_badge_list.append("🟢 Aman")

        df_rec["Indikator"] = color_badge_list
        df_rec["Perkiraan Habis"] = est_days_list

        kritis_df = df_rec[df_rec["status"] == "Kritis"]
        reorder_df = df_rec[df_rec["status"] == "Segera restok"]
        aman_df = df_rec[df_rec["status"] == "Aman"]

        kartu_kpi([
            {"label": "Stok Kritis (Mendesak)", "value": len(kritis_df), "suffix": " barang", "icon": "🚨", "icon_bg": "rgba(220,38,38,0.14)", "icon_color": "#DC2626", "delta": "Pesan Sekarang", "delta_dir": "down" if len(kritis_df) > 0 else "flat"},
            {"label": "Segera Restok", "value": len(reorder_df), "suffix": " barang", "icon": "⏳", "icon_bg": "rgba(249,115,22,0.14)", "icon_color": "#F97316", "delta": "Siapkan PO", "delta_dir": "flat"},
            {"label": "Stok Aman", "value": len(aman_df), "suffix": " barang", "icon": "✅", "icon_bg": "rgba(22,163,74,0.14)", "icon_color": "#16A34A", "delta": "Terkendali", "delta_dir": "up"},
            {"label": "Total Unit Disarankan", "value": int(df_rec["suggested_restock"].sum()), "suffix": " unit", "icon": "📦", "icon_bg": "rgba(29,78,216,0.12)", "icon_color": "#1D4ED8", "delta": "Rekomendasi total PO", "delta_dir": "flat"},
        ])

        # Penjelasan AI Bahasa Manusia untuk barang prioritas teratas
        products_all = {p["id"]: p for p in get_all_products()}
        st.markdown("#### 💬 Penjelasan AI dalam Bahasa Manusia (Prioritas Teratas)")
        top_priority_rows = df_rec.head(3)
        if not top_priority_rows.empty:
            exp_cols = st.columns(len(top_priority_rows), gap="medium")
            for col_e, (_, r_top) in zip(exp_cols, top_priority_rows.iterrows()):
                pid_top = int(r_top["product_id"])
                prod_obj = products_all.get(pid_top, {"id": pid_top, "name": r_top["name"], "buy_price": 0})
                fc_top = _cached_single_forecast(pid_top)
                expl = generate_human_explanation(prod_obj, fc_top, dict(r_top))
                with col_e:
                    with st.container(border=True):
                        st.markdown(f"{badge_status(r_top['status'])} &nbsp; **{r_top['name']}**", unsafe_allow_html=True)
                        st.write(expl["summary_sentence"])
                        with st.expander("💡 Mengapa prediksi ini?"):
                            st.caption(f"Metode terpilih: `{r_top['method']}` | Probabilitas habis 7 hari: **{r_top['stockout_prob_pct']}%**")
                            st.dataframe(pd.DataFrame(expl["factors"]), use_container_width=True, hide_index=True)
                            if expl["model_comparison"]:
                                st.markdown("**Perbandingan Akurasi Model Barang Ini:**")
                                st.dataframe(pd.DataFrame(expl["model_comparison"]), use_container_width=True, hide_index=True)

        st.divider()

        filter_status = st.multiselect(
            "Filter Status Restok:",
            options=["Kritis", "Segera restok", "Aman"],
            default=["Kritis", "Segera restok"],
        )

        df_display = df_rec[df_rec["status"].isin(filter_status)].copy()
        display_cols = df_display[[
            "code", "name", "category", "current_stock", "Perkiraan Habis",
            "lead_time_days", "predicted_lead_time_demand", "safety_stock",
            "reorder_point", "suggested_restock", "stockout_prob_pct", "Indikator", "method"
        ]].rename(columns={
            "code": "Kode",
            "name": "Nama Produk",
            "category": "Kategori",
            "current_stock": "Stok Kini",
            "lead_time_days": "Lead Time (H)",
            "predicted_lead_time_demand": "Prediksi LT",
            "safety_stock": "Stok Pengaman",
            "reorder_point": "Reorder Point",
            "suggested_restock": "Saran Pesan (Unit)",
            "stockout_prob_pct": "Probabilitas Habis (%)",
            "Indikator": "Status",
            "method": "Metode Prediksi",
        })

        st.markdown(f"Menampilkan **{len(display_cols)}** barang:")
        st.dataframe(
            display_cols,
            use_container_width=True,
            hide_index=True,
            column_config={
                "Probabilitas Habis (%)": st.column_config.ProgressColumn(
                    "Probabilitas Habis (%)",
                    help="Estimasi risiko stok habis dalam 7 hari ke depan (Random Forest Classifier)",
                    format="%.1f%%",
                    min_value=0,
                    max_value=100,
                ),
            },
        )

        st.divider()

        st.markdown("#### ⚡ Aksi Cepat: Lakukan Restok Barang")
        with st.form("form_quick_restock"):
            c_r1, c_r2, c_r3 = st.columns([2, 1, 1])
            with c_r1:
                urgent_prods = df_rec[df_rec["status"].isin(["Kritis", "Segera restok"])]
                prod_choices = {
                    f"[{r['code']}] {r['name']} (Sisa: {r['current_stock']} | Saran: +{r['suggested_restock']} unit)": r
                    for _, r in urgent_prods.iterrows()
                }
                if not prod_choices:
                    prod_choices = {
                        f"[{r['code']}] {r['name']} (Sisa: {r['current_stock']} | Saran: +{r['suggested_restock']} unit)": r
                        for _, r in df_rec.iterrows()
                    }
                selected_quick_label = st.selectbox("Pilih Barang:", list(prod_choices.keys()))
                chosen_rec = prod_choices[selected_quick_label]

            with c_r2:
                default_qty = max(10, int(chosen_rec["suggested_restock"]))
                quick_qty = st.number_input("Jumlah Restok (Unit):", min_value=1, value=default_qty, step=5)

            with c_r3:
                quick_note = st.text_input("Catatan:", value="Restok cerdas sesuai rekomendasi prediksi")

            btn_do_restock = st.form_submit_button("📥 Konfirmasi Restok Sekarang", type="primary")

        if btn_do_restock:
            try:
                add_stock(
                    product_id=int(chosen_rec["product_id"]),
                    qty=int(quick_qty),
                    note=quick_note,
                )
                st.cache_data.clear()
                st.toast(f"+{quick_qty} unit berhasil direstok untuk '{chosen_rec['name']}'!", icon="📥")
                st.rerun()
            except Exception as e:
                st.error(f"Gagal restok: {str(e)}")

# ==============================================================================
# TAB 2: SIMULATOR "BAGAIMANA JIKA?" (FITUR UNGGULAN)
# ==============================================================================
with tab_simulator:
    st.subheader("🎛️ Simulator 'Bagaimana Jika?' — Simulasi Skenario Bisnis")
    st.caption(
        "Uji ketahanan stok toko Anda jika terjadi promo besar, musim Lebaran, keterlambatan pemasok, "
        "atau perubahan batas stok pengaman. Perubahan dihitung langsung tanpa mengubah data asli."
    )

    with st.container(border=True):
        s_col1, s_col2, s_col3 = st.columns(3, gap="medium")
        with s_col1:
            demand_change_pct = st.slider(
                "📈 Perubahan Permintaan (%)",
                min_value=-30,
                max_value=150,
                value=40,
                step=5,
                help="Contoh: +40% saat akhir pekan ramai/promo atau +80% menjelang Lebaran.",
            )
        with s_col2:
            lead_time_delta = st.slider(
                "🚚 Perubahan Lead Time Pemasok (Hari)",
                min_value=-1,
                max_value=7,
                value=1,
                step=1,
                help="Simulasi jika pengiriman pemasok terlambat +1 s.d. +7 hari.",
            )
        with s_col3:
            safety_mult = st.slider(
                "🛡️ Pengali Stok Pengaman (Safety Stock)",
                min_value=0.5,
                max_value=3.0,
                value=1.2,
                step=0.1,
                help="1.0x adalah batas min_stock saat ini; naikkan untuk berjaga-jaga.",
            )

    sim_base_items = _cached_sim_base()
    sim_res = run_what_if_simulation(
        base_items=sim_base_items,
        demand_change_pct=float(demand_change_pct),
        lead_time_delta_days=int(lead_time_delta),
        safety_stock_multiplier=float(safety_mult),
    )

    b_sum = sim_res["baseline_summary"]
    s_sum = sim_res["sim_summary"]
    df_sim = sim_res["comparison_df"]

    k1, k2, k3, k4 = st.columns(4)
    diff_kritis = s_sum["kritis"] - b_sum["kritis"]
    k1.metric(
        "🔴 Barang Menjadi Kritis",
        f"{s_sum['kritis']} barang",
        delta=f"{diff_kritis:+d} dari kondisi normal ({b_sum['kritis']})",
        delta_color="inverse" if diff_kritis > 0 else "normal",
    )
    diff_reorder = s_sum["segera_restok"] - b_sum["segera_restok"]
    k2.metric(
        "🟡 Segera Restok",
        f"{s_sum['segera_restok']} barang",
        delta=f"{diff_reorder:+d} dari normal ({b_sum['segera_restok']})",
        delta_color="off",
    )
    diff_units = s_sum["total_units"] - b_sum["total_units"]
    k3.metric(
        "📦 Total Pesanan Disarankan",
        f"{s_sum['total_units']:,} unit",
        delta=f"{diff_units:+,d} unit vs normal",
    )
    diff_rp = s_sum["total_value_rp"] - b_sum["total_value_rp"]
    k4.metric(
        "💵 Estimasi Nilai Pesanan (Modal)",
        format_rupiah(s_sum["total_value_rp"]),
        delta=f"{'+' if diff_rp >= 0 else ''}{format_rupiah(diff_rp)}",
    )

    if sim_res["newly_critical_names"]:
        st.warning(
            f"⚠️ **{len(sim_res['newly_critical_names'])} barang baru berubah menjadi KRITIS** pada skenario ini: "
            + ", ".join(f"**{n}**" for n in sim_res["newly_critical_names"][:8])
            + ("..." if len(sim_res["newly_critical_names"]) > 8 else "")
        )

    # Grafik Perbandingan Sebelum dan Sesudah (Top 10 barang dengan pesanan terbesar)
    if not df_sim.empty:
        top_sim = df_sim.head(10).copy()
        fig_sim = go.Figure()
        fig_sim.add_trace(go.Bar(
            x=top_sim["name"],
            y=top_sim["base_restock"],
            name="Sebelum (Kondisi Normal)",
            marker_color="#64748B",
        ))
        fig_sim.add_trace(go.Bar(
            x=top_sim["name"],
            y=top_sim["sim_restock"],
            name=f"Sesudah Simulasi ({demand_change_pct:+d}%, LT {lead_time_delta:+d}h, SS {safety_mult:.1f}x)",
            marker_color="#1D4ED8",
        ))
        fig_sim.update_layout(
            barmode="group",
            title="Perbandingan Saran Pesanan: Sebelum vs Sesudah Simulasi (Top 10 Terdampak)",
            xaxis_title="Produk",
            yaxis_title="Jumlah Pesanan Disarankan (Unit)",
            template=tpl,
            legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
            margin=dict(l=20, r=20, t=55, b=40),
        )
        st.plotly_chart(fig_sim, use_container_width=True)

        sim_view = df_sim[[
            "code", "name", "current_stock", "base_status", "sim_status",
            "base_restock", "sim_restock", "delta_restock", "sim_order_rp", "days_to_empty"
        ]].copy()
        sim_view["Nilai Pesanan (Rp)"] = sim_view["sim_order_rp"].apply(format_rupiah)
        sim_view["Habis Dalam"] = sim_view["days_to_empty"].apply(lambda d: "Slow / >90h" if d >= 90 else f"{d:.1f} hari")
        sim_view = sim_view.drop(columns=["sim_order_rp", "days_to_empty"]).rename(columns={
            "code": "Kode",
            "name": "Nama Barang",
            "current_stock": "Stok Kini",
            "base_status": "Status Awal",
            "sim_status": "Status Simulasi",
            "base_restock": "Pesan Awal",
            "sim_restock": "Pesan Simulasi",
            "delta_restock": "Selisih Unit",
        })
        st.dataframe(sim_view, use_container_width=True, hide_index=True, height=340)

# ==============================================================================
# TAB 3: GAUGE STOK, PENJELASAN AI, & GRAFIK PER BARANG
# ==============================================================================
with tab_chart_detail:
    st.subheader("Gauge Kesehatan Stok & Peramalan 14 Hari Per Barang")
    products = get_all_products()
    if products:
        prod_map = {f"[{p['code']}] {p['name']} ({p['category']})": p for p in products}
        selected_p_label = st.selectbox("Pilih Produk untuk Dianalisis:", list(prod_map.keys()), key="select_prod_detail")
        sel_prod = prod_map[selected_p_label]

        with st.spinner("Memproses peramalan dan analisis faktor..."):
            fc_res = _cached_single_forecast(sel_prod["id"])
            rec_calc = calculate_restock_recommendation(sel_prod, fc_res)
            expl = generate_human_explanation(sel_prod, fc_res, rec_calc)

        days_txt = "Slow / >90 hari" if expl["days_left"] >= 90 else f"{expl['days_left']:.1f} hari"
        st.markdown(
            f"<div style='margin:6px 0 12px 0;'>Status Persediaan Terpilih: {badge_status(rec_calc['status'])}</div>",
            unsafe_allow_html=True,
        )
        kartu_kpi([
            {"label": "Metode Peramalan", "value_text": fc_res["method"], "icon": "🧠", "icon_bg": "rgba(29,78,216,0.12)", "icon_color": "#1D4ED8"},
            {"label": "Stok Saat Ini", "value": int(sel_prod["stock"]), "suffix": " unit", "icon": "📦", "icon_bg": "rgba(13,148,136,0.13)", "icon_color": "#0D9488"},
            {"label": "Prediksi Harian", "value": float(fc_res["avg_daily_forecast"]), "suffix": " unit/h", "decimals": 1, "icon": "📈", "icon_bg": "rgba(249,115,22,0.14)", "icon_color": "#F97316"},
            {"label": "Stok Habis Dalam", "value_text": days_txt, "icon": "⏳", "icon_bg": "rgba(251,191,36,0.22)", "icon_color": "#D97706"},
        ])

        # Gauge Indikator Stok (Hijau / Kuning / Merah) + Penjelasan Bahasa Manusia
        col_gauge, col_expl = st.columns([1, 1.5], gap="medium")
        with col_gauge:
            lt_dem = max(1.0, float(rec_calc["predicted_lead_time_demand"]))
            rop = max(lt_dem + 1.0, float(rec_calc["reorder_point"]))
            max_gauge = max(rop * 1.6, float(sel_prod["stock"]) * 1.2, 20.0)
            fig_gauge = go.Figure(go.Indicator(
                mode="gauge+number+delta",
                value=float(sel_prod["stock"]),
                delta={"reference": rop, "increasing": {"color": "#16A34A"}, "decreasing": {"color": "#DC2626"}},
                title={"text": f"Indikator Stok vs Reorder Point ({rop:.0f})"},
                gauge={
                    "axis": {"range": [0, max_gauge]},
                    "bar": {"color": "#1D4ED8"},
                    "steps": [
                        {"range": [0, lt_dem], "color": "rgba(220, 38, 38, 0.30)"},
                        {"range": [lt_dem, rop], "color": "rgba(217, 119, 6, 0.30)"},
                        {"range": [rop, max_gauge], "color": "rgba(22, 163, 74, 0.25)"},
                    ],
                    "threshold": {"line": {"color": "#0F172A", "width": 3}, "thickness": 0.8, "value": rop},
                },
            ))
            fig_gauge.update_layout(template=tpl, height=270, margin=dict(l=20, r=20, t=50, b=10))
            st.plotly_chart(fig_gauge, use_container_width=True)

        with col_expl:
            with st.container(border=True):
                st.markdown("#### 💬 Penjelasan AI dalam Bahasa Manusia")
                st.info(expl["summary_sentence"])
                with st.expander("💡 Mengapa prediksi ini?", expanded=True):
                    st.dataframe(pd.DataFrame(expl["factors"]), use_container_width=True, hide_index=True)
                    if expl["model_comparison"]:
                        st.markdown("**Perbandingan Akurasi Model Khusus Barang Ini:**")
                        st.dataframe(pd.DataFrame(expl["model_comparison"]), use_container_width=True, hide_index=True)

        fig_prod = create_forecast_plot(
            history_df=fc_res["history"],
            forecast_df=fc_res["forecast"],
            product_name=sel_prod["name"],
            method=fc_res["method"],
        )
        fig_prod.update_layout(template=tpl)
        st.plotly_chart(fig_prod, use_container_width=True)

        with st.expander("Lihat Rincian Angka Prediksi 14 Hari ke Depan"):
            if not fc_res["forecast"].empty:
                df_fc_table = fc_res["forecast"].copy()
                df_fc_table["Tanggal"] = pd.to_datetime(df_fc_table["ds"]).dt.strftime("%d %b %Y")
                df_fc_table["Prediksi (Unit)"] = df_fc_table["yhat"].round(1)
                df_fc_table["Batas Bawah (80%)"] = df_fc_table["yhat_lower"].round(1)
                df_fc_table["Batas Atas (80%)"] = df_fc_table["yhat_upper"].round(1)
                st.dataframe(
                    df_fc_table[["Tanggal", "Prediksi (Unit)", "Batas Bawah (80%)", "Batas Atas (80%)"]],
                    use_container_width=True,
                    hide_index=True,
                )

# ==============================================================================
# TAB 4: BARANG SLOW-MOVING
# ==============================================================================
with tab_slow_moving:
    st.subheader("Barang Tidak Laku / Bergerak Lambat (Slow-Moving)")
    st.markdown(
        """
        Barang slow-moving adalah barang yang **tidak mencatatkan transaksi penjualan sama sekali**
        dalam **30 hari terakhir**. Barang-barang ini berpotensi membekukan modal kerja atau kedaluwarsa.
        """
    )

    slow_prods = _cached_slow_moving()
    if not slow_prods:
        st.success("🎉 Tidak ada barang slow-moving! Seluruh barang mencatat transaksi dalam 30 hari terakhir.")
    else:
        st.warning(f"Ditemukan **{len(slow_prods)}** barang slow-moving dalam inventori:")

        df_slow = pd.DataFrame(slow_prods)
        df_slow["Nilai Stok Beku"] = (df_slow["stock"] * df_slow["sell_price"]).apply(format_rupiah)
        df_slow["Harga Jual"] = df_slow["sell_price"].apply(format_rupiah)

        display_slow = df_slow[[
            "code", "name", "category", "stock", "Harga Jual", "Nilai Stok Beku",
            "last_sale_date", "days_without_sales"
        ]].rename(columns={
            "code": "Kode",
            "name": "Nama Produk",
            "category": "Kategori",
            "stock": "Sisa Stok Fisik",
            "last_sale_date": "Terakhir Terjual",
            "days_without_sales": "Hari Tanpa Penjualan",
        })

        st.dataframe(display_slow, use_container_width=True, hide_index=True)

        st.info(
            "💡 **Saran Tindakan**: Pertimbangkan diskon bundle, promosi kasir (cross-selling), "
            "atau hentikan pemesanan ulang untuk produk di atas guna membebaskan arus kas."
        )
