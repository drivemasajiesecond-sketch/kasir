"""
Modul Ekspor Ringkasan Demo ke PDF 1 Halaman menggunakan fpdf2.
Menghasilkan laporan ringkas siap cetak/bagikan untuk juri lomba.
"""

from datetime import datetime
from typing import Any, Dict, Optional

from fpdf import FPDF

from database import format_rupiah


def _ascii_safe(text: str) -> str:
    """Membersihkan karakter non-Latin-1 agar font standar Helvetica FPDF bebas error."""
    return str(text).encode("latin-1", errors="ignore").decode("latin-1")


def generate_demo_summary_pdf(
    kpi_summary: Dict[str, Any],
    restock_summary: Dict[str, Any],
    impact_summary: Dict[str, Any],
    model_perf: Dict[str, Any],
) -> bytes:
    """
    Membuat PDF ringkasan 1 halaman berisi hasil demo Kasir Pintar:
    - KPI Toko & Persediaan
    - Daftar Barang Kritis / Segera Restok Teratas
    - Hasil Simulasi Dampak pada Data Dummy (Manual vs Prediksi AI)
    - Akurasi Model AI
    """
    pdf = FPDF(orientation="P", unit="mm", format="A4")
    pdf.set_auto_page_break(auto=False)
    pdf.add_page()

    # Header Biru Modern
    pdf.set_fill_color(37, 99, 235)
    pdf.rect(0, 0, 210, 28, style="F")
    pdf.set_text_color(255, 255, 255)
    pdf.set_font("Helvetica", "B", 18)
    pdf.set_xy(12, 7)
    pdf.cell(0, 8, "KASIR PINTAR - RINGKASAN HASIL DEMO", ln=1)
    pdf.set_font("Helvetica", "", 10)
    pdf.set_x(12)
    pdf.cell(
        0,
        6,
        _ascii_safe(
            f"Sistem Kasir & Prediksi Stok Minimarket Berbasis AI | Dicetak: {datetime.now().strftime('%d-%m-%Y %H:%M')}"
        ),
    )

    pdf.set_text_color(30, 41, 59)
    pdf.set_xy(12, 34)

    # 1. Ringkasan KPI
    pdf.set_font("Helvetica", "B", 12)
    pdf.cell(0, 7, "1. Ringkasan Kinerja & Persediaan Saat Ini", ln=1)
    pdf.set_font("Helvetica", "", 10)
    pdf.cell(
        95,
        6,
        _ascii_safe(f"- Total Omzet Periode: {format_rupiah(kpi_summary.get('total_omzet', 0))}"),
    )
    pdf.cell(
        95,
        6,
        _ascii_safe(f"- Estimasi Laba Bersih: {format_rupiah(kpi_summary.get('total_laba', 0))}"),
        ln=1,
    )
    pdf.cell(
        95,
        6,
        _ascii_safe(f"- Total Transaksi: {kpi_summary.get('total_tx', 0):,} transaksi"),
    )
    pdf.cell(
        95,
        6,
        _ascii_safe(
            f"- Status Stok: {restock_summary.get('kritis', 0)} Kritis | {restock_summary.get('segera_restok', 0)} Segera Restok | {restock_summary.get('aman', 0)} Aman"
        ),
        ln=1,
    )

    pdf.ln(3)

    # 2. Top Barang Perlu Dipesan
    pdf.set_font("Helvetica", "B", 12)
    pdf.cell(0, 7, "2. Prioritas Barang Perlu Dipesan Hari Ini (Top 6)", ln=1)
    pdf.set_font("Helvetica", "B", 9)
    pdf.set_fill_color(241, 245, 249)
    pdf.cell(75, 6, "Nama Produk", border=1, fill=True)
    pdf.cell(25, 6, "Stok Kini", border=1, align="C", fill=True)
    pdf.cell(35, 6, "Saran Pesan", border=1, align="C", fill=True)
    pdf.cell(25, 6, "Risiko 7H", border=1, align="C", fill=True)
    pdf.cell(26, 6, "Status", border=1, align="C", fill=True, ln=1)

    pdf.set_font("Helvetica", "", 9)
    urgent_items = restock_summary.get("top_urgent", [])[:6]
    if not urgent_items:
        pdf.cell(186, 6, "Semua stok barang dalam kondisi aman.", border=1, ln=1)
    else:
        for it in urgent_items:
            pdf.cell(75, 6, _ascii_safe(str(it.get("name", ""))[:36]), border=1)
            pdf.cell(25, 6, f"{int(it.get('current_stock', 0))} unit", border=1, align="C")
            pdf.cell(35, 6, f"+{int(it.get('suggested_restock', 0))} unit", border=1, align="C")
            pdf.cell(25, 6, f"{float(it.get('stockout_prob_pct', 0)):.1f}%", border=1, align="C")
            pdf.cell(26, 6, _ascii_safe(str(it.get("status", "-"))), border=1, align="C", ln=1)

    pdf.ln(4)

    # 3. Dampak Simulasi (Jujur: Data Dummy)
    pdf.set_font("Helvetica", "B", 12)
    pdf.cell(
        0,
        7,
        _ascii_safe(
            f"3. Simulasi Dampak ({impact_summary.get('window_days', 30)} Hari) - Hasil Simulasi pada Data Dummy"
        ),
        ln=1,
    )
    pdf.set_font("Helvetica", "I", 8.5)
    pdf.set_text_color(180, 83, 9)
    pdf.cell(
        0,
        5,
        _ascii_safe("*Catatan Kejujuran: Angka berikut adalah hasil simulasi pada data dummy, bukan data toko nyata."),
        ln=1,
    )
    pdf.set_text_color(30, 41, 59)

    m_res = impact_summary.get("manual", {})
    a_res = impact_summary.get("ai", {})

    pdf.set_font("Helvetica", "B", 9)
    pdf.cell(68, 6, "Metrik Perbandingan", border=1, fill=True)
    pdf.cell(59, 6, "Restok Manual Sederhana", border=1, align="C", fill=True)
    pdf.cell(59, 6, "Restok Prediksi AI", border=1, align="C", fill=True, ln=1)

    pdf.set_font("Helvetica", "", 9)
    pdf.cell(68, 6, "Kejadian Stok Habis (Stockout)", border=1)
    pdf.cell(59, 6, f"{m_res.get('stockout_events', 0)} kejadian", border=1, align="C")
    pdf.cell(59, 6, f"{a_res.get('stockout_events', 0)} kejadian", border=1, align="C", ln=1)

    pdf.cell(68, 6, "Nilai Penjualan Hilang (Lost Sales)", border=1)
    pdf.cell(59, 6, _ascii_safe(format_rupiah(m_res.get("lost_sales_rp", 0))), border=1, align="C")
    pdf.cell(59, 6, _ascii_safe(format_rupiah(a_res.get("lost_sales_rp", 0))), border=1, align="C", ln=1)

    pdf.cell(68, 6, "Rata-rata Nilai Stok Mengendap", border=1)
    pdf.cell(59, 6, _ascii_safe(format_rupiah(m_res.get("excess_stock_value_rp", 0))), border=1, align="C")
    pdf.cell(59, 6, _ascii_safe(format_rupiah(a_res.get("excess_stock_value_rp", 0))), border=1, align="C", ln=1)

    pdf.ln(4)

    # 4. Performa Model AI
    pdf.set_font("Helvetica", "B", 12)
    pdf.cell(0, 7, "4. Akurasi Model Kecerdasan Buatan (Backtesting Temporal 14 Hari)", ln=1)
    pdf.set_font("Helvetica", "", 9.5)
    lgbm_info = model_perf.get("overall_forecast_models", {}).get("LightGBM", {})
    pdf.cell(
        0,
        6,
        _ascii_safe(
            f"- LightGBM Global: Akurasi Training {model_perf.get('lgbm_full_train_accuracy_pct', '-')}% | "
            f"Akurasi Testing {lgbm_info.get('test_accuracy_pct', '-')}% (WAPE {lgbm_info.get('wape_pct', '-')}%)"
        ),
        ln=1,
    )
    pdf.cell(
        0,
        6,
        _ascii_safe(
            f"- Random Forest Risiko Stok: Training {model_perf.get('stockout_rf_train_accuracy_pct', '-')}% | "
            f"Testing {model_perf.get('stockout_rf_test_accuracy_pct', '-')}%"
        ),
        ln=1,
    )

    # Footer
    pdf.set_y(278)
    pdf.set_font("Helvetica", "I", 8)
    pdf.set_text_color(100, 116, 139)
    pdf.cell(0, 5, "Kasir Pintar - Teknologi: Streamlit, LightGBM, Facebook Prophet, Random Forest, K-Means, SQLite", align="C")

    return bytes(pdf.output())
