"""
Skrip Pelatihan AI Kasir Pintar:
1. Melatih Model Global LightGBM untuk prediksi penjualan harian.
2. Melatih Model Random Forest Classifier untuk memprediksi risiko kehabisan stok 7 hari.
3. Menjalankan segmentasi inventori K-Means (3 klaster) dan Analisis Pareto ABC.
4. Menjalankan Backtesting Temporal 14 hari dan menyimpan evaluasi metrik ke basis data.
"""

import sys
from datetime import datetime
from database import init_db
from ml_forecast import (
    train_global_ml_model,
    train_stockout_classifier,
    cluster_and_classify_products,
)
from evaluation import run_backtesting


def train_all_models():
    print("=" * 60)
    print("🚀 MEMULAI PELATIHAN & EVALUASI MODEL AI KASIR PINTAR")
    print("=" * 60)

    # 0. Inisialisasi basis data
    init_db()

    # 1. Melatih Model Global Regressor (LightGBM)
    print("\n[1/4] Melatih Model Global LightGBM...")
    ml_bundle = train_global_ml_model(save_model=True)
    print(f"  ✓ Model tipe: {ml_bundle['model_type']}")
    print(f"  ✓ Akurasi Training Full: {ml_bundle['train_accuracy']:.2f}% (WAPE = {ml_bundle['train_wape']*100:.2f}%)")
    print(f"  ✓ Model berhasil disimpan di folder 'models/'")
    print(f"  ✓ Top 3 Fitur Terpenting:")
    sorted_feats = sorted(ml_bundle['feature_importances'].items(), key=lambda x: x[1], reverse=True)[:3]
    for feat, imp in sorted_feats:
        print(f"    - {feat}: {imp}")

    # 2. Melatih Classifier Risiko Kehabisan Stok
    print("\n[2/4] Melatih Random Forest Classifier (Risiko Kehabisan Stok 7 Hari)...")
    clf_bundle = train_stockout_classifier(save_model=True)
    print(f"  ✓ Model risiko kehabisan stok berhasil dilatih dan disimpan.")
    print(f"    - Akurasi Training : {clf_bundle['train_accuracy']:.2f}%")
    print(f"    - Akurasi Testing  : {clf_bundle['test_accuracy']:.2f}%")

    # 3. K-Means Clustering & Analisis ABC
    print("\n[3/4] Melakukan Segmentasi K-Means (3 Klaster) & Analisis ABC...")
    df_cluster = cluster_and_classify_products()
    cepat_cnt = len(df_cluster[df_cluster["label_kmeans"] == "Cepat laku"])
    sedang_cnt = len(df_cluster[df_cluster["label_kmeans"] == "Sedang"])
    lambat_cnt = len(df_cluster[df_cluster["label_kmeans"] == "Lambat"])
    kelas_a_cnt = len(df_cluster[df_cluster["kelas_abc"] == "Kelas A"])
    print(f"  ✓ Klaster Cepat laku : {cepat_cnt} produk")
    print(f"  ✓ Klaster Sedang      : {sedang_cnt} produk")
    print(f"  ✓ Klaster Lambat      : {lambat_cnt} produk")
    print(f"  ✓ Produk Kelas A (80% Omzet): {kelas_a_cnt} produk")

    # 4. Backtesting Temporal 14 Hari
    print("\n[4/4] Menjalankan Backtesting Temporal (Moving Average vs Prophet vs LightGBM)...")
    eval_res = run_backtesting(test_days=14, save_to_db=True)
    overall = eval_res["overall_metrics"]
    train_m = eval_res["train_metrics"]
    print("  ✓ Hasil Evaluasi Keseluruhan (Training vs Testing):")
    for m_key, m_label in [("Moving Average", "Moving Average 7H"), ("Prophet", "Facebook Prophet "), ("LightGBM", "LightGBM Global  ")]:
        tr_acc = train_m[m_key]["accuracy_pct"]
        te_acc = overall[m_key]["accuracy_pct"]
        te_wape = overall[m_key]["wape"] * 100
        te_mae = overall[m_key]["mae"]
        print(f"    - {m_label} : Train Acc = {tr_acc:.2f}% | Test Acc = {te_acc:.2f}% | WAPE = {te_wape:.2f}% | MAE = {te_mae:.2f}")
    print("  ✓ Riwayat evaluasi berhasil disimpan ke SQLite tabel 'model_evaluation'.")

    print("\n" + "=" * 60)
    print("✅ SELURUH MODEL AI TELAH SELESAI DILATIH & SIAP DIGUNAKAN!")
    print("=" * 60)


if __name__ == "__main__":
    train_all_models()
