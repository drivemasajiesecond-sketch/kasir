"""
Halaman Kasir: Kartu Produk Berikon & Badge Stok, Keranjang Interaktif,
Tombol Nominal Cepat, dan Struk Digital Rapi.
Dapat diakses oleh Kasir maupun Administrator.
"""

import streamlit as st
import pandas as pd

from database import (
    format_rupiah,
    generate_receipt_text,
    get_all_products,
    get_transaction_receipt,
    process_transaction,
)
from demo_engine import mark_demo_step
from components import badge_status, render_app_sidebar, render_demo_banner_if_active

st.set_page_config(page_title="Kasir - Kasir Pintar", page_icon="💳", layout="wide")

render_app_sidebar("kasir")

if "logged_in" not in st.session_state or not st.session_state["logged_in"]:
    st.warning("⚠️ Anda harus masuk (login) terlebih dahulu untuk mengakses halaman ini.")
    st.page_link("app.py", label="Kembali ke Halaman Login", icon="🔐")
    st.stop()

if "cart" not in st.session_state:
    st.session_state["cart"] = []
if "last_receipt_text" not in st.session_state:
    st.session_state["last_receipt_text"] = None
if "last_tx_id" not in st.session_state:
    st.session_state["last_tx_id"] = None
if "kasir_paid_input" not in st.session_state:
    st.session_state["kasir_paid_input"] = 0.0

CATEGORY_ICONS = {
    "Makanan Instan": "🍜",
    "Minuman": "🥤",
    "Sembako": "🌾",
    "Snack": "🍪",
    "Kebutuhan Rumah": "🧴",
    "Rokok & Lainnya": "🚬",
}

render_demo_banner_if_active()

st.title("💳 Kasir Pintar — Penjualan Cepat")
st.caption(f"Kasir bertugas: **{st.session_state['user']['username']}** | Klik kartu barang untuk menambahkan ke keranjang.")

products = get_all_products()
if not products:
    st.error("Belum ada produk yang terdaftar di basis data!")
    st.stop()


def _add_to_cart(prod: dict, qty_add: int = 1) -> None:
    """Menambahkan produk ke keranjang dengan tetap memvalidasi stok tersedia."""
    stock_val = int(prod["stock"])
    existing_in_cart = sum(it["qty"] for it in st.session_state["cart"] if it["product_id"] == prod["id"])
    if existing_in_cart + qty_add > stock_val:
        st.toast(
            f"Stok '{prod['name']}' tidak cukup! Tersedia: {stock_val}, di keranjang: {existing_in_cart}.",
            icon="⚠️",
        )
        return

    found = False
    for item in st.session_state["cart"]:
        if item["product_id"] == prod["id"]:
            item["qty"] += qty_add
            item["subtotal"] = item["qty"] * item["price"]
            item["available_stock"] = stock_val
            found = True
            break

    if not found:
        st.session_state["cart"].append({
            "product_id": prod["id"],
            "code": prod["code"],
            "name": prod["name"],
            "category": prod["category"],
            "price": float(prod["sell_price"]),
            "qty": int(qty_add),
            "subtotal": float(prod["sell_price"] * qty_add),
            "available_stock": stock_val,
        })
    st.toast(f"+{qty_add} {prod['name']} masuk ke keranjang", icon="🛒")


col_left, col_right = st.columns([1.65, 1.15], gap="large")

# ==============================================================================
# KOLOM KIRI: FILTER + KARTU PRODUK INTERAKTIF
# ==============================================================================
with col_left:
    st.markdown("### 🛍️ Katalog Barang")
    cf1, cf2 = st.columns([1.4, 1])
    with cf1:
        search_txt = st.text_input("Cari Nama atau Kode Barang:", placeholder="Ketik misal: Indomie, Aqua, atau MIK-001...")
    with cf2:
        cats = ["Semua Kategori"] + sorted(list({p["category"] for p in products}))
        sel_cat = st.selectbox("Kategori:", cats)

    filtered_prods = products
    if sel_cat != "Semua Kategori":
        filtered_prods = [p for p in filtered_prods if p["category"] == sel_cat]
    if search_txt.strip():
        q = search_txt.strip().lower()
        filtered_prods = [p for p in filtered_prods if q in p["name"].lower() or q in p["code"].lower()]

    if not filtered_prods:
        st.info("Tidak ada produk yang cocok dengan pencarian Anda.")
    else:
        st.caption(f"Menampilkan **{len(filtered_prods)}** produk. Klik **+ Tambah** pada kartu.")
        # Tampilkan dalam grid 3 kolom agar nyaman di layar laptop (1366px) & proyektor (1920px)
        cols_per_row = 3
        for row_start in range(0, len(filtered_prods), cols_per_row):
            row_items = filtered_prods[row_start : row_start + cols_per_row]
            grid_cols = st.columns(cols_per_row, gap="small")
            for c_obj, prod in zip(grid_cols, row_items):
                with c_obj:
                    with st.container(border=True):
                        icon_cat = CATEGORY_ICONS.get(prod["category"], "📦")
                        stk = int(prod["stock"])
                        min_stk = int(prod["min_stock"])
                        if stk <= 0:
                            badge_html = f'{badge_status("Kritis")} <span class="kp-muted">(0)</span>'
                        elif stk <= min_stk:
                            badge_html = f'{badge_status("Segera restok")} <span class="kp-muted">({stk})</span>'
                        else:
                            badge_html = f'{badge_status("Aman")} <span class="kp-muted">({stk})</span>'

                        st.markdown(
                            f"""
                            <div style="min-height:94px;">
                                <div style="font-size:0.78rem;opacity:0.78;">{icon_cat} {prod['category']} · <code>{prod['code']}</code></div>
                                <div style="font-weight:700;font-size:0.95rem;margin:4px 0 6px 0;line-height:1.25;color:var(--kp-text);">{prod['name']}</div>
                                <div style="font-size:1.05rem;font-weight:800;color:var(--kp-primary);margin-bottom:6px;">{format_rupiah(prod['sell_price'])}</div>
                                <div>{badge_html}</div>
                            </div>
                            """,
                            unsafe_allow_html=True,
                        )
                        if st.button(
                            "➕ Tambah" if stk > 0 else "Stok Kosong",
                            key=f"card_add_{prod['id']}",
                            type="primary" if stk > 0 else "secondary",
                            disabled=(stk <= 0),
                            use_container_width=True,
                        ):
                            _add_to_cart(prod, 1)
                            st.rerun()

# ==============================================================================
# KOLOM KANAN: KERANJANG, TOTAL BESAR, NOMINAL CEPAT, & STRUK DIGITAL
# ==============================================================================
with col_right:
    st.markdown("### 🛒 Keranjang & Pembayaran")
    with st.container(border=True):
        if not st.session_state["cart"]:
            st.info("Keranjang masih kosong. Klik tombol **➕ Tambah** pada kartu produk di sebelah kiri.")
        else:
            # Daftar item keranjang dengan kontrol cepat (- / + / hapus)
            for idx, it in enumerate(list(st.session_state["cart"])):
                c_name, c_minus, c_qty, c_plus, c_del = st.columns([2.6, 0.7, 0.7, 0.7, 0.7], vertical_alignment="center")
                with c_name:
                    st.markdown(f"**{it['name']}**\n\n<span class='kp-muted'>{format_rupiah(it['price'])} × {it['qty']} = <b>{format_rupiah(it['subtotal'])}</b></span>", unsafe_allow_html=True)
                with c_minus:
                    if st.button("➖", key=f"cart_dec_{it['product_id']}", use_container_width=True):
                        if it["qty"] > 1:
                            it["qty"] -= 1
                            it["subtotal"] = it["qty"] * it["price"]
                        else:
                            st.session_state["cart"].pop(idx)
                        st.rerun()
                with c_qty:
                    st.markdown(f"<div style='text-align:center;font-weight:700;'>{it['qty']}</div>", unsafe_allow_html=True)
                with c_plus:
                    if st.button("➕", key=f"cart_inc_{it['product_id']}", use_container_width=True):
                        if it["qty"] + 1 <= it["available_stock"]:
                            it["qty"] += 1
                            it["subtotal"] = it["qty"] * it["price"]
                            st.rerun()
                        else:
                            st.toast(f"Batas stok maksimal ({it['available_stock']}) tercapai!", icon="⚠️")
                with c_del:
                    if st.button("🗑️", key=f"cart_del_{it['product_id']}", use_container_width=True):
                        st.session_state["cart"].pop(idx)
                        st.rerun()

            if st.button("🗑️ Kosongkan Keranjang", type="secondary", use_container_width=True):
                st.session_state["cart"] = []
                st.session_state["kasir_paid_input"] = 0.0
                st.rerun()

        st.divider()
        total_belanja = sum(it["subtotal"] for it in st.session_state["cart"])
        st.markdown(
            f"""
            <div style="text-align:center;padding:8px 0;">
                <div class="kp-muted">TOTAL BELANJA</div>
                <div style="font-size:2.15rem;font-weight:800;color:var(--kp-primary);">{format_rupiah(total_belanja)}</div>
            </div>
            """,
            unsafe_allow_html=True,
        )

        # Tombol nominal cepat (mengisi kasir_paid_input sebelum number_input dirender)
        if total_belanja > 0:
            if st.session_state["kasir_paid_input"] < total_belanja:
                st.session_state["kasir_paid_input"] = float(total_belanja)

            st.caption("⚡ Pilih Nominal Pembayaran Cepat:")
            next_20k = float(int((total_belanja + 19999) // 20000 * 20000))
            next_50k = float(int((total_belanja + 49999) // 50000 * 50000))
            next_100k = float(int((total_belanja + 99999) // 100000 * 100000))

            cp1, cp2, cp3, cp4 = st.columns(4)
            with cp1:
                if st.button("Uang Pas", use_container_width=True):
                    st.session_state["kasir_paid_input"] = float(total_belanja)
                    st.rerun()
            with cp2:
                if st.button(format_rupiah(next_20k), use_container_width=True):
                    st.session_state["kasir_paid_input"] = next_20k
                    st.rerun()
            with cp3:
                if st.button(format_rupiah(next_50k), use_container_width=True):
                    st.session_state["kasir_paid_input"] = next_50k
                    st.rerun()
            with cp4:
                if st.button(format_rupiah(next_100k), use_container_width=True):
                    st.session_state["kasir_paid_input"] = next_100k
                    st.rerun()

        paid_amount = st.number_input(
            "Uang Diterima dari Pembeli (Rp):",
            min_value=0.0,
            step=5000.0,
            format="%.0f",
            key="kasir_paid_input",
            disabled=(len(st.session_state["cart"]) == 0),
        )

        kembalian = paid_amount - total_belanja
        if total_belanja > 0:
            if kembalian >= 0:
                st.success(f"**Kembalian:** {format_rupiah(kembalian)}")
            else:
                st.error(f"**Uang Kurang:** {format_rupiah(abs(kembalian))}")

        can_checkout = len(st.session_state["cart"]) > 0 and paid_amount >= total_belanja > 0
        if st.button("✅ Proses Transaksi & Cetak Struk", type="primary", use_container_width=True, disabled=not can_checkout):
            try:
                tx_items = [
                    {"product_id": it["product_id"], "qty": it["qty"], "price": it["price"]}
                    for it in st.session_state["cart"]
                ]
                cashier_id = st.session_state["user"]["id"]

                res = process_transaction(
                    cashier_id=cashier_id,
                    items=tx_items,
                    paid=paid_amount,
                )

                receipt_data = get_transaction_receipt(res["transaction_id"])
                receipt_txt = generate_receipt_text(receipt_data)

                st.session_state["last_receipt_text"] = receipt_txt
                st.session_state["last_tx_id"] = res["transaction_id"]
                st.session_state["cart"] = []
                st.session_state["kasir_paid_input"] = 0.0

                # Tandai langkah demo & rayakan transaksi pertama di Mode Demo
                mark_demo_step("step1_sale")
                if st.session_state.get("demo_mode") and not st.session_state.get("demo_first_tx_celebrated"):
                    st.balloons()
                    st.session_state["demo_first_tx_celebrated"] = True

                st.cache_data.clear()
                st.toast(f"Transaksi #{res['transaction_id']} berhasil disimpan!", icon="✅")
                st.rerun()
            except Exception as e:
                st.error(f"Gagal memproses transaksi: {str(e)}")

    if st.session_state["last_receipt_text"]:
        with st.container(border=True):
            st.markdown(f"#### 🧾 Struk Digital (Transaksi #{st.session_state['last_tx_id']})")
            st.code(st.session_state["last_receipt_text"], language="text")
            st.download_button(
                label="📥 Unduh Struk Transaksi (.txt)",
                data=st.session_state["last_receipt_text"],
                file_name=f"struk_transaksi_{st.session_state['last_tx_id']}.txt",
                mime="text/plain",
                use_container_width=True,
            )
