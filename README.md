# 🛒 Kasir Pintar dengan Prediksi Stok & Machine Learning

Aplikasi web modern untuk operasional kasir dan manajemen persediaan minimarket yang dilengkapi modul **Machine Learning canggih** berbasis **LightGBM**, **Facebook Prophet**, **Random Forest Classifier**, dan **K-Means Clustering**.

---

## 🌟 Fitur Utama & Modul Machine Learning

### 1. 🔮 Prediksi Permintaan Multi-Model (Hybrid ML Engine)
- **Model Global LightGBM (`ml_forecast.py`)**:
  - Model *gradient boosting* tunggal untuk seluruh inventori toko dengan fitur kategorikal (`product_id`, `category_enc`).
  - Memanfaatkan fitur kontekstual lengkap: `product_id`, kategori, hari dalam minggu, indikator akhir pekan, indikator periode gajian (tanggal 25 s.d. 2), interaksi gajian x Sembako, hari dalam bulan, indeks waktu tren (`time_idx`), fitur *lag* (1, 7, 14 hari), *rolling mean* (7 & 14 hari), *rolling median* 14 hari, *EWM mean* 7 hari, serta harga jual.
  - Proyeksi 14 hari ke depan dilakukan secara **rekursif** (*recursive multi-step forecasting*), di mana prediksi hari ke-$n$ otomatis dijadikan fitur *lag* untuk memprediksi hari ke-$(n+1)$. Seluruh nilai prediksi dipastikan non-negatif.
  - Dilengkapi metrik **Akurasi Training (%)** dan **Akurasi Testing (%)** ($100\% - \text{WAPE}$) yang ditampilkan pada halaman **Evaluasi Model**.
- **Facebook Prophet (`forecast.py`)**:
  - Model deret waktu aditif untuk menangkap komponen tren dan pola musiman mingguan per barang.
- **Moving Average 7-Hari (Baseline & Fallback)**:
  - Model cadangan yang andal untuk barang baru dengan riwayat data $< 30$ hari atau saat terjadi kendala komputasi.
- **Pemilihan Model Otomatis Berbasis WAPE**:
  - Sistem mengevaluasi performa ketiga model melalui *backtesting* temporal 14 hari terakhir.
  - Setiap barang secara cerdas menggunakan model dengan nilai **WAPE (Weighted Absolute Percentage Error)** terendah.

### 2. 🧪 Evaluasi Model & Backtesting (`evaluation.py` & `pages/5_Evaluasi_Model.py`)
- **Pembagian Data Temporal Kronologis**:
  - Data dipisah secara ketat berdasarkan waktu (data lama untuk pelatihan, 14 hari terakhir untuk pengujian) tanpa pembagian acak guna mencegah kebocoran data (*data leakage*).
- **Metrik Evaluasi**:
  - **MAE (Mean Absolute Error)**: Rata-rata selisih absolut antara penjualan aktual dan prediksi.
  - **RMSE (Root Mean Squared Error)**: Penalti lebih berat untuk deviasi ekstrem.
  - **WAPE (Weighted Absolute Percentage Error)**: Persentase kesalahan berbobot volume penjualan ($\frac{\sum |y - \hat{y}|}{\sum y}$).
- **Antarmuka Evaluasi Model**:
  - Tabel perbandingan error ketiga model per produk dan keseluruhan (*overall*).
  - Grafik interaktif aktual vs prediksi ketiga model pada masa uji.
  - Diagram batang *Feature Importance* model LightGBM.
  - Tombol **"Latih Ulang Model"** untuk memperbarui bobot model dan hasil evaluasi.

### 3. 🚨 Klasifikasi Risiko Kehabisan Stok (Stockout Classifier)
- Model **Random Forest Classifier** memprediksi kemungkinan stok fisik suatu produk habis dalam 7 hari ke depan.
- Menampilkan kolom **"Probabilitas Habis (%)"** bergradasi pada tabel rekomendasi stok "Perlu Dipesan Hari Ini" untuk memudahkan prioritas pemesanan kasir dan manajer toko.

### 4. 🧩 Segmentasi Barang: K-Means Clustering & Analisis ABC
- **K-Means Clustering (3 Klaster)**:
  - Mengelompokkan barang berdasarkan rata-rata penjualan harian, total nilai omzet, dan variasi penjualan (*standard deviation*).
  - Mengelompokkan produk menjadi 3 klaster dinamis: **Cepat laku**, **Sedang**, dan **Lambat**.
- **Analisis Pareto ABC**:
  - **Kelas A**: Produk penyumbang 80% omzet terbesar toko.
  - **Kelas B**: Produk penyumbang 15% omzet berikutnya.
  - **Kelas C**: Produk penyumbang 5% omzet terbawah.
  - Ditampilkan dalam bentuk scatter plot interaktif dan tabel ringkasan pada halaman **Laporan Penjualan**.

### 5. 🤖 AI Agent Toko (`ai_agent.py` & `pages/7_AI_Agent.py`)
- **Asisten Agen Berbasis Tool-Calling**:
  - Mampu memanggil tools nyata ke SQLite & model ML untuk audit stok kritis, peramalan permintaan 14 hari per produk, laporan omzet & laba, barang *slow-moving*, serta evaluasi akurasi model.
  - Mendukung **Mode Agen Otonom Lokal** (100% tanpa API key eksternal) dan **Mode Gemini Function Calling** (opsional dengan `GEMINI_API_KEY`).
  - Menyediakan **Rencana Aksi Restok Otomatis** yang dapat dieksekusi langsung ke basis data setelah konfirmasi admin.

### 6. 🎬 Fitur Presentasi & Mode Demo Interaktif (`ui_theme.py`, `demo_engine.py`, `simulator.py`, `report_export.py`)
- **Halaman Pembuka (Landing Hero)**: Menjelaskan *Masalah → Solusi → Cara Kerja* & alur 4 langkah lengkap dengan animasi Lottie lokal (offline-safe) dan tombol **Mulai Demo**.
- **Mode Demo Skenario "Senin Pagi di Minimarket"**: Stepper 4 langkah di sidebar, tombol **Simulasikan Hari Ramai** (transaksi bertahap + progress bar + live counter), dan **Reset Demo**.
- **Dashboard Interaktif (`pages/3_Laporan_Penjualan.py`)**: Kartu KPI beranimasi (angka naik dari 0), filter kategori/rentang tanggal, tampilan Harian/Mingguan, dan **Heatmap Jam × Hari**.
- **Simulator "Bagaimana Jika?" & Penjelasan AI (`pages/4_Prediksi_Stok.py`)**: Slider perubahan permintaan (promo/Lebaran), lead time, dan stok pengaman; grafik sebelum vs sesudah; Gauge stok; serta kalimat penjelasan AI bahasa manusia + tombol **"Mengapa prediksi ini?"**.
- **Halaman Dampak (`pages/8_Dampak.py`)**: Perbandingan terukur antara restok manual aturan sederhana vs restok berbasis prediksi AI pada data simulasi yang sama (disertai label jujur *"Hasil simulasi pada data dummy"* dan asumsi transparan).
- **Kasir Berbasis Kartu & Mode Terang/Gelap (`pages/1_Kasir.py`)**: Grid kartu berikon kategori & badge warna stok, klik tambah cepat ke keranjang, tombol nominal cepat, struk digital rapi, serta sakelar Mode Terang/Gelap.
- **Halaman Tentang Proyek & Ekspor PDF (`pages/9_Tentang_Proyek.py`)**: Diagram arsitektur, roadmap pengembangan, serta tombol **Unduh Ringkasan Demo (PDF 1 Halaman)**.

---

## 🎤 Skrip Demo 3 Menit (Untuk Presentasi Lomba)

Ikuti urutan klik berikut saat mendemokan aplikasi di hadapan juri:

1. **0:00 – 0:30 | Halaman Pembuka (`Beranda`)**
   - Tunjukkan **Hero Banner** & 3 blok (*Masalah Toko Kecil → Solusi Kasir Pintar → Cara Kerja*).
   - Klik tombol besar **`🚀 Mulai Demo`** di kanan atas untuk mengaktifkan skenario *"Senin Pagi di Minimarket"*.
2. **0:30 – 1:10 | Kasir & Simulasi Hari Ramai (`Kasir`)**
   - Buka menu **`Kasir`**, klik kartu produk **`➕ Tambah`** pada 2–3 barang (misal *Indomie Goreng* / *Aqua*), klik nominal cepat **`Uang Pas`**, lalu klik **`✅ Proses Transaksi`** *(perayaan balon muncul di transaksi pertama demo!)*.
   - Atau klik **`⚡ Simulasikan Hari Ramai`** di sidebar untuk menambah 12 transaksi acak bertahap dengan *live counter* — perhatikan langkah 1 & 2 di stepper sidebar otomatis tercentang.
3. **1:10 – 1:45 | Dashboard Jam Ramai (`Dashboard & Laporan`)**
   - Klik **`Dashboard & Laporan`** di sidebar: tunjukkan **KPI beranimasi**, filter Harian/Mingguan, dan **Heatmap Jam × Hari** yang membuktikan jam sibuk minimarket (`07–09`, `12–13`, `16–20` & akhir pekan).
4. **1:45 – 2:30 | Prediksi, Penjelasan AI, & Simulator What-If (`Prediksi & Simulator`)**
   - Klik **`Prediksi & Simulator`**: tunjukkan daftar **`Perlu Dipesan Hari Ini`** (barang 🔴 Kritis) dan baca **Penjelasan AI Bahasa Manusia** + klik **`💡 Mengapa prediksi ini?`**.
   - Pindah ke tab **`🎛️ Simulator 'Bagaimana Jika?'`**: geser slider permintaan ke **`+60%` (Lebaran/Promo)** dan lead time `+2 hari` — tunjukkan barang yang berubah kritis, saran pesanan baru, dan grafik sebelum vs sesudah.
5. **2:30 – 3:00 | Dampak Terukur & Ringkasan PDF (`Dampak` & `Tentang Proyek`)**
   - Klik **`Dampak`**: tunjukkan perbandingan jujur pada data dummy *(Stockout Manual vs AI, Penjualan Hilang, dan Nilai Stok Mengendap)* sambil menekankan banner asumsi simulasi.
   - Klik **`📥 Unduh Ringkasan Demo (.pdf)`** di halaman **`Dampak`** atau **`Tentang Proyek`**.
   - Jika ingin mengulang demo dari nol untuk juri berikutnya, cukup klik **`🔄 Reset Demo`** di sidebar.

---

## 👥 Akun Pengujian Default

| Peran (Role) | Username | Password | Hak Akses |
|---|---|---|---|
| **Administrator** | `admin` | `admin123` | Seluruh menu (termasuk Mode Demo, Dampak, Simulator, AI Agent, Tentang Proyek) |
| **Kasir 1** | `kasir1` | `kasir123` | Transaksi kasir & cetak struk |
| **Kasir 2** | `kasir2` | `kasir123` | Transaksi kasir & cetak struk |

---

## 🚀 Panduan Menjalankan & Melatih AI

### 1. Pasang Dependensi
```bash
pip install -r requirements.txt
```

### 2. Buat Dataset Dummy (90 Hari, 30 Produk)
```bash
python generate_dummy_data.py
```

### 3. Cara Melatih AI
Tersedia dua cara untuk melatih model Machine Learning:
- **Cara 1 (Melalui Terminal / Skrip CLI)**:
  ```bash
  python train.py
  ```
  Skrip ini akan melatih Model Global LightGBM, Random Forest Stockout Classifier, K-Means Clustering, dan menjalankan Backtesting Temporal 14 Hari secara otomatis.
- **Cara 2 (Melalui Antarmuka Web)**:
  1. Masuk sebagai **Admin** (`admin` / `admin123`).
  2. Buka menu **🧪 Evaluasi Model** di panel samping kiri.
  3. Klik tombol **🔄 Latih Ulang Model Sekarang**.

### 4. Jalankan Aplikasi Web
```bash
streamlit run app.py
```
Aplikasi dapat dibuka pada penjelajah web di alamat `http://localhost:8501`.

---

## 🧪 Menjalankan Pengujian Otomatis (`pytest`)

Suite pengujian mencakup 26 unit test lengkap (kasir, database, dummy data, forecasting, ML & akurasi >=90%, AI agent, simulator, dampak, demo engine, dan ekspor PDF):
```bash
python -m pytest -v
```
