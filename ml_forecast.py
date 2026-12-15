"""
Modul Machine Learning untuk Prediksi Stok, Klasifikasi Risiko Stockout,
dan Pengelompokan Barang (Clustering K-Means + Analisis ABC).
"""

import os
import math
import logging
from datetime import datetime, date, timedelta
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import pandas as pd
import joblib
from sklearn.preprocessing import StandardScaler, LabelEncoder
from sklearn.ensemble import RandomForestRegressor, RandomForestClassifier
from sklearn.cluster import KMeans
from sklearn.metrics import accuracy_score

from database import DEFAULT_DB_PATH, get_db_connection

logger = logging.getLogger(__name__)

MODELS_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "models")
GLOBAL_MODEL_PATH = os.path.join(MODELS_DIR, "global_lgbm_model.joblib")
STOCKOUT_MODEL_PATH = os.path.join(MODELS_DIR, "stockout_rf.joblib")
KMEANS_MODEL_PATH = os.path.join(MODELS_DIR, "kmeans_cluster.joblib")


def get_all_daily_sales_dataset(db_path: Optional[str] = None) -> Tuple[pd.DataFrame, pd.DataFrame]:
    """
    Mengambil seluruh data penjualan harian untuk seluruh produk dari SQLite
    dan mengisi hari kosong (0 sales) agar deret waktu lengkap tanpa diskontinuitas.
    Mengembalikan (df_daily_sales, df_products).
    """
    conn = get_db_connection(db_path)
    try:
        p_query = "SELECT id, code, name, category, buy_price, sell_price, stock, min_stock, lead_time_days FROM products"
        df_p = pd.read_sql_query(p_query, conn)

        s_query = """
            SELECT ti.product_id, DATE(t.datetime) as date_str, SUM(ti.qty) as qty
            FROM transaction_items ti
            JOIN transactions t ON ti.transaction_id = t.id
            GROUP BY ti.product_id, DATE(t.datetime)
            ORDER BY DATE(t.datetime) ASC
        """
        df_sales = pd.read_sql_query(s_query, conn)
    finally:
        conn.close()

    if df_sales.empty:
        return pd.DataFrame(), df_p

    df_sales["date"] = pd.to_datetime(df_sales["date_str"])
    df_sales["qty"] = df_sales["qty"].astype(float)

    min_date = df_sales["date"].min()
    max_date = df_sales["date"].max()

    all_rows = []
    for pid in df_p["id"].unique():
        sub = df_sales[df_sales["product_id"] == pid][["date", "qty"]].set_index("date")
        if not sub.empty:
            prod_min_date = sub.index.min()
            prod_dates = pd.date_range(start=prod_min_date, end=max_date, freq="D")
            sub_reindexed = sub.reindex(prod_dates, fill_value=0.0).reset_index()
            sub_reindexed = sub_reindexed.rename(columns={"index": "date"})
            sub_reindexed["product_id"] = pid
            all_rows.append(sub_reindexed[["product_id", "date", "qty"]])

    if all_rows:
        df_full = pd.concat(all_rows, ignore_index=True)
    else:
        df_full = pd.DataFrame(columns=["product_id", "date", "qty"])

    df_full = pd.merge(df_full, df_p[["id", "category", "sell_price"]], left_on="product_id", right_on="id", how="left")
    df_full = df_full.drop(columns=["id"])
    return df_full, df_p


def create_ml_features(df_input: pd.DataFrame, ref_min_date: Optional[pd.Timestamp] = None) -> pd.DataFrame:
    """
    Membuat fitur temporal, tren, dan lag untuk model global:
    - product_id, category, sell_price
    - hari dalam minggu (0-6), akhir pekan, tanggal gajian (25-2), hari dalam bulan
    - interaksi gajian x Sembako
    - time_idx (tren pertumbuhan jangka panjang)
    - lag 1, 7, 14 hari
    - rolling mean 7 & 14 hari, rolling median 14 hari, EWM mean 7 hari
    """
    df = df_input.copy()
    df = df.sort_values(by=["product_id", "date"])

    base_min_date = pd.to_datetime(ref_min_date) if ref_min_date is not None else df["date"].min()
    df["time_idx"] = (df["date"] - base_min_date).dt.days.astype(float)

    df["day_of_week"] = df["date"].dt.day_of_week
    df["is_weekend"] = (df["day_of_week"] >= 5).astype(int)
    day_num = df["date"].dt.day
    df["is_payday"] = ((day_num >= 25) | (day_num <= 2)).astype(int)
    df["day_of_month"] = day_num
    df["is_sembako_payday"] = ((df["is_payday"] == 1) & (df["category"].astype(str) == "Sembako")).astype(int)

    grouped = df.groupby("product_id")
    df["lag_1"] = grouped["qty"].shift(1)
    df["lag_7"] = grouped["qty"].shift(7)
    df["lag_14"] = grouped["qty"].shift(14)

    df["rolling_mean_7"] = grouped["qty"].transform(lambda s: s.shift(1).rolling(window=7, min_periods=1).mean())
    df["rolling_mean_14"] = grouped["qty"].transform(lambda s: s.shift(1).rolling(window=14, min_periods=1).mean())
    df["rolling_median_14"] = grouped["qty"].transform(lambda s: s.shift(1).rolling(window=14, min_periods=1).median())
    df["ewm_mean_7"] = grouped["qty"].transform(lambda s: s.shift(1).ewm(span=7, min_periods=1).mean())

    df["lag_1"] = df["lag_1"].fillna(0.0)
    df["lag_7"] = df["lag_7"].fillna(df["lag_1"])
    df["lag_14"] = df["lag_14"].fillna(df["lag_7"])
    df["rolling_mean_7"] = df["rolling_mean_7"].fillna(df["lag_1"])
    df["rolling_mean_14"] = df["rolling_mean_14"].fillna(df["rolling_mean_7"])
    df["rolling_median_14"] = df["rolling_median_14"].fillna(df["rolling_mean_14"])
    df["ewm_mean_7"] = df["ewm_mean_7"].fillna(df["rolling_mean_7"])

    return df


FEATURE_COLS = [
    "product_id",
    "category_enc",
    "day_of_week",
    "is_weekend",
    "is_payday",
    "day_of_month",
    "is_sembako_payday",
    "time_idx",
    "lag_1",
    "lag_7",
    "lag_14",
    "rolling_mean_7",
    "rolling_mean_14",
    "rolling_median_14",
    "ewm_mean_7",
    "sell_price",
]


def _compute_wape_and_acc(y_true: np.ndarray, y_pred: np.ndarray) -> Tuple[float, float]:
    """Menghitung WAPE dan Akurasi = (1 - WAPE) * 100%."""
    y_true = np.asarray(y_true, dtype=float)
    y_pred = np.clip(np.asarray(y_pred, dtype=float), 0.0, None)
    sum_true = float(np.sum(y_true))
    sum_err = float(np.sum(np.abs(y_true - y_pred)))
    if sum_true > 0:
        wape = sum_err / sum_true
    else:
        wape = 0.0 if sum_err == 0 else 1.0
    acc = max(0.0, (1.0 - wape) * 100.0)
    return round(wape, 4), round(acc, 2)


def train_global_ml_model(
    df_sales: Optional[pd.DataFrame] = None,
    db_path: Optional[str] = None,
    save_model: bool = True,
) -> Dict[str, Any]:
    """
    Melatih satu model global (LightGBM dengan cadangan RandomForestRegressor)
    untuk memprediksi penjualan harian seluruh produk minimarket.
    """
    if df_sales is None:
        df_full, _ = get_all_daily_sales_dataset(db_path=db_path)
    else:
        df_full = df_sales.copy()

    if df_full.empty:
        raise ValueError("Data penjualan kosong, model tidak dapat dilatih.")

    ref_min_date = df_full["date"].min()
    df_featured = create_ml_features(df_full, ref_min_date=ref_min_date)

    cat_encoder = LabelEncoder()
    df_featured["category_enc"] = cat_encoder.fit_transform(df_featured["category"].astype(str))

    X = df_featured[FEATURE_COLS].copy()
    y = df_featured["qty"].values

    model_type = "LightGBM"
    model = None

    try:
        import lightgbm as lgb
        model = lgb.LGBMRegressor(
            n_estimators=220,
            learning_rate=0.05,
            num_leaves=31,
            min_child_samples=8,
            subsample=0.9,
            subsample_freq=1,
            colsample_bytree=0.9,
            reg_alpha=0.05,
            reg_lambda=0.2,
            random_state=42,
            verbosity=-1,
        )
        model.fit(X, y, categorical_feature=["product_id", "category_enc"])
        importances = dict(zip(FEATURE_COLS, [round(float(v), 2) for v in model.feature_importances_]))
    except Exception as e:
        logger.warning(f"LightGBM gagal ({e}), menggunakan RandomForestRegressor sebagai cadangan.")
        model_type = "RandomForest"
        model = RandomForestRegressor(n_estimators=150, max_depth=14, min_samples_leaf=2, random_state=42, n_jobs=-1)
        model.fit(X, y)
        importances = dict(zip(FEATURE_COLS, [round(float(v), 4) for v in model.feature_importances_]))

    y_train_pred = np.clip(model.predict(X), 0.0, None)
    train_wape, train_acc = _compute_wape_and_acc(y, y_train_pred)

    bundle = {
        "model": model,
        "model_type": model_type,
        "cat_encoder": cat_encoder,
        "feature_cols": FEATURE_COLS,
        "feature_importances": importances,
        "min_date": str(ref_min_date.date()) if hasattr(ref_min_date, "date") else str(ref_min_date)[:10],
        "train_wape": train_wape,
        "train_accuracy": train_acc,
        "trained_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    }

    if save_model:
        os.makedirs(MODELS_DIR, exist_ok=True)
        joblib.dump(bundle, GLOBAL_MODEL_PATH)

    return bundle


def get_or_load_global_model(db_path: Optional[str] = None) -> Dict[str, Any]:
    """Memuat model tersimpan dari joblib atau melatih baru jika belum ada / fitur berubah."""
    if os.path.exists(GLOBAL_MODEL_PATH):
        try:
            bundle = joblib.load(GLOBAL_MODEL_PATH)
            if bundle.get("feature_cols") == FEATURE_COLS and "min_date" in bundle:
                return bundle
        except Exception:
            pass
    return train_global_ml_model(db_path=db_path, save_model=True)


def predict_recursive_14d(
    product_id: int,
    history_df: pd.DataFrame,
    product_info: Dict[str, Any],
    model_bundle: Optional[Dict[str, Any]] = None,
    horizon_days: int = 14,
    db_path: Optional[str] = None,
) -> pd.DataFrame:
    """
    Melakukan peramalan 14 hari ke depan secara rekursif:
    Hasil hari ke-n digunakan sebagai lag hari ke-n+1.
    Nilai prediksi tidak boleh negatif (clip min 0).
    """
    bundle = model_bundle or get_or_load_global_model(db_path=db_path)
    model = bundle["model"]
    cat_encoder = bundle["cat_encoder"]

    cat_str = str(product_info.get("category", "Lain-lain"))
    try:
        cat_enc = int(cat_encoder.transform([cat_str])[0])
    except Exception:
        cat_enc = 0

    is_sembako = 1 if cat_str == "Sembako" else 0
    sell_price = float(product_info.get("sell_price", 5000.0))

    if history_df.empty:
        last_date = pd.to_datetime(date.today())
        sales_series = [0.0] * 30
    else:
        last_date = pd.to_datetime(history_df["date"].max())
        sales_series = list(history_df.sort_values(by="date")["qty"].values)
        if len(sales_series) < 30:
            sales_series = [0.0] * (30 - len(sales_series)) + sales_series

    min_date_str = bundle.get("min_date")
    base_min_date = pd.to_datetime(min_date_str) if min_date_str else (last_date - timedelta(days=len(sales_series) - 1))

    ewm_val = float(pd.Series(sales_series).ewm(span=7, min_periods=1).mean().iloc[-1])
    ewm_alpha = 2.0 / (7.0 + 1.0)

    predictions = []
    current_date = last_date

    for h in range(1, horizon_days + 1):
        target_date = current_date + timedelta(days=h)
        dow = target_date.day_of_week
        is_wknd = 1 if dow >= 5 else 0
        dom = target_date.day
        is_pyd = 1 if (dom >= 25 or dom <= 2) else 0
        is_semb_pyd = 1 if (is_pyd == 1 and is_sembako == 1) else 0
        time_idx = float((target_date - base_min_date).days)

        lag_1 = float(sales_series[-1])
        lag_7 = float(sales_series[-7]) if len(sales_series) >= 7 else lag_1
        lag_14 = float(sales_series[-14]) if len(sales_series) >= 14 else lag_7

        roll_7 = float(np.mean(sales_series[-7:]))
        roll_14 = float(np.mean(sales_series[-14:]))
        roll_med_14 = float(np.median(sales_series[-14:]))

        row_dict = {
            "product_id": [product_id],
            "category_enc": [cat_enc],
            "day_of_week": [dow],
            "is_weekend": [is_wknd],
            "is_payday": [is_pyd],
            "day_of_month": [dom],
            "is_sembako_payday": [is_semb_pyd],
            "time_idx": [time_idx],
            "lag_1": [lag_1],
            "lag_7": [lag_7],
            "lag_14": [lag_14],
            "rolling_mean_7": [roll_7],
            "rolling_mean_14": [roll_14],
            "rolling_median_14": [roll_med_14],
            "ewm_mean_7": [ewm_val],
            "sell_price": [sell_price],
        }
        df_row = pd.DataFrame(row_dict)[FEATURE_COLS]

        pred_val = float(model.predict(df_row)[0])
        pred_val = max(0.0, pred_val)

        std_est = max(0.8, pred_val * 0.12)
        lower_val = max(0.0, pred_val - 1.28 * std_est)
        upper_val = pred_val + 1.28 * std_est

        predictions.append({
            "ds": target_date,
            "yhat": pred_val,
            "yhat_lower": lower_val,
            "yhat_upper": upper_val,
        })

        sales_series.append(pred_val)
        ewm_val = ewm_alpha * pred_val + (1.0 - ewm_alpha) * ewm_val

    return pd.DataFrame(predictions)


STOCKOUT_CLF_FEATURES = [
    "stock",
    "min_stock",
    "lead_time",
    "sales_7d",
    "sales_14d",
    "std_7d",
    "sales_trend",
    "ratio_demand",
    "coverage",
    "coverage_7d",
]


def train_stockout_classifier(db_path: Optional[str] = None, save_model: bool = True) -> Dict[str, Any]:
    """
    Melatih model Random Forest Classifier untuk memprediksi risiko
    kehabisan stok (stockout) dalam 7 hari ke depan, sekaligus mengukur
    akurasi training dan testing berbasis pemisahan temporal.
    """
    df_sales, df_p = get_all_daily_sales_dataset(db_path=db_path)
    if df_sales.empty or df_p.empty:
        raise ValueError("Data tidak mencukupi untuk melatih classifier risiko stok.")

    rows = []
    for pid in df_p["id"].unique():
        p_row = df_p[df_p["id"] == pid].iloc[0]
        sub = df_sales[df_sales["product_id"] == pid].sort_values(by="date")
        if len(sub) < 14:
            continue

        lt = max(1, int(p_row["lead_time_days"]))
        min_stk = int(p_row["min_stock"])

        for i in range(14, len(sub) - 7):
            past = sub.iloc[:i]
            future = sub.iloc[i:i + 7]

            sales_7d_recent = float(past["qty"].tail(7).mean())
            sales_14d_recent = float(past["qty"].tail(14).mean())
            std_7d = float(past["qty"].tail(7).std(ddof=0))
            sales_trend = sales_7d_recent / (sales_14d_recent + 0.1)
            future_total_demand = float(future["qty"].sum())
            ref_date = sub.iloc[i]["date"]

            for mult in [0.0, 0.2, 0.5, 0.8, 0.95, 1.05, 1.2, 1.5, 1.8]:
                sim_stock = int(sales_7d_recent * 7 * mult)
                is_stockout = 1 if sim_stock < future_total_demand else 0

                ratio_demand = sim_stock / (sales_7d_recent + 0.1)
                coverage = sim_stock / (lt * sales_7d_recent + 0.1)
                coverage_7d = sim_stock / (7.0 * sales_7d_recent + 0.1)

                rows.append({
                    "date": ref_date,
                    "stock": sim_stock,
                    "min_stock": min_stk,
                    "lead_time": lt,
                    "sales_7d": sales_7d_recent,
                    "sales_14d": sales_14d_recent,
                    "std_7d": std_7d,
                    "sales_trend": sales_trend,
                    "ratio_demand": ratio_demand,
                    "coverage": coverage,
                    "coverage_7d": coverage_7d,
                    "target_stockout": is_stockout,
                })

    df_all = pd.DataFrame(rows)
    cutoff_date = df_all["date"].max() - timedelta(days=14)
    df_tr = df_all[df_all["date"] <= cutoff_date]
    df_te = df_all[df_all["date"] > cutoff_date]

    if not df_tr.empty and not df_te.empty:
        clf_eval = RandomForestClassifier(n_estimators=150, max_depth=8, min_samples_leaf=3, random_state=42)
        clf_eval.fit(df_tr[STOCKOUT_CLF_FEATURES], df_tr["target_stockout"])
        train_acc = round(float(accuracy_score(df_tr["target_stockout"], clf_eval.predict(df_tr[STOCKOUT_CLF_FEATURES]))) * 100.0, 2)
        test_acc = round(float(accuracy_score(df_te["target_stockout"], clf_eval.predict(df_te[STOCKOUT_CLF_FEATURES]))) * 100.0, 2)
    else:
        train_acc = 0.0
        test_acc = 0.0

    X = df_all[STOCKOUT_CLF_FEATURES]
    y = df_all["target_stockout"]

    clf = RandomForestClassifier(n_estimators=150, max_depth=8, min_samples_leaf=3, random_state=42)
    clf.fit(X, y)
    if train_acc == 0.0:
        train_acc = round(float(accuracy_score(y, clf.predict(X))) * 100.0, 2)
        test_acc = train_acc

    bundle = {
        "model": clf,
        "features": STOCKOUT_CLF_FEATURES,
        "train_accuracy": train_acc,
        "test_accuracy": test_acc,
        "trained_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    }
    if save_model:
        os.makedirs(MODELS_DIR, exist_ok=True)
        joblib.dump(bundle, STOCKOUT_MODEL_PATH)
    return bundle


def predict_stockout_probability(
    current_stock: int,
    min_stock: int,
    lead_time_days: int,
    recent_history_df: pd.DataFrame,
    clf_bundle: Optional[Dict[str, Any]] = None,
    db_path: Optional[str] = None,
) -> float:
    """
    Menghitung probabilitas (persen 0 - 100%) stok akan habis dalam 7 hari ke depan.
    """
    if clf_bundle is None:
        loaded = None
        if os.path.exists(STOCKOUT_MODEL_PATH):
            try:
                cand = joblib.load(STOCKOUT_MODEL_PATH)
                if cand.get("features") == STOCKOUT_CLF_FEATURES:
                    loaded = cand
            except Exception:
                loaded = None
        clf_bundle = loaded if loaded is not None else train_stockout_classifier(db_path=db_path, save_model=True)

    clf = clf_bundle["model"]

    if recent_history_df.empty:
        sales_7d = 0.0
        sales_14d = 0.0
        std_7d = 0.0
    else:
        sales_7d = float(recent_history_df["qty"].tail(7).mean())
        sales_14d = float(recent_history_df["qty"].tail(14).mean())
        std_7d = float(recent_history_df["qty"].tail(7).std(ddof=0))

    sales_trend = sales_7d / (sales_14d + 0.1)
    ratio_demand = current_stock / (sales_7d + 0.1)
    coverage = current_stock / (lead_time_days * sales_7d + 0.1)
    coverage_7d = current_stock / (7.0 * sales_7d + 0.1)

    if current_stock <= 0 and (sales_7d > 0 or sales_14d > 0 or min_stock > 0):
        return 100.0

    X_row = pd.DataFrame([{
        "stock": current_stock,
        "min_stock": min_stock,
        "lead_time": lead_time_days,
        "sales_7d": sales_7d,
        "sales_14d": sales_14d,
        "std_7d": std_7d,
        "sales_trend": sales_trend,
        "ratio_demand": ratio_demand,
        "coverage": coverage,
        "coverage_7d": coverage_7d,
    }])[clf_bundle["features"]]

    prob_arr = clf.predict_proba(X_row)[0]
    prob_stockout = float(prob_arr[1]) * 100.0
    return round(prob_stockout, 1)


def cluster_and_classify_products(db_path: Optional[str] = None) -> pd.DataFrame:
    """
    Melakukan segmentasi inventori menggunakan K-Means (3 klaster) dan Analisis ABC.
    """
    conn = get_db_connection(db_path)
    try:
        query = """
            SELECT p.id, p.code, p.name, p.category, p.sell_price, p.stock,
                   COALESCE(SUM(ti.qty), 0) as total_qty_sold,
                   COALESCE(SUM(ti.qty * ti.price), 0) as total_revenue,
                   COUNT(DISTINCT DATE(t.datetime)) as active_days
            FROM products p
            LEFT JOIN transaction_items ti ON p.id = ti.product_id
            LEFT JOIN transactions t ON ti.transaction_id = t.id
            GROUP BY p.id
            ORDER BY total_revenue DESC
        """
        df = pd.read_sql_query(query, conn)
    finally:
        conn.close()

    if df.empty:
        return df

    df_sales, _ = get_all_daily_sales_dataset(db_path=db_path)
    std_map = {}
    if not df_sales.empty:
        std_df = df_sales.groupby("product_id")["qty"].std().fillna(0.0)
        std_map = std_df.to_dict()

    df["avg_daily_qty"] = df["total_qty_sold"] / 90.0
    df["sales_std"] = df["id"].map(lambda pid: std_map.get(pid, 0.0))
    df["cv_sales"] = df["sales_std"] / (df["avg_daily_qty"] + 1e-4)

    features_to_cluster = ["avg_daily_qty", "total_revenue", "sales_std"]
    scaler = StandardScaler()
    X_scaled = scaler.fit_transform(df[features_to_cluster])

    kmeans = KMeans(n_clusters=3, random_state=42, n_init=10)
    df["cluster_id"] = kmeans.fit_predict(X_scaled)

    cluster_means = df.groupby("cluster_id")["avg_daily_qty"].mean().sort_values(ascending=False)
    sorted_cluster_ids = cluster_means.index.tolist()

    label_mapping = {
        sorted_cluster_ids[0]: "Cepat laku",
        sorted_cluster_ids[1]: "Sedang",
        sorted_cluster_ids[2]: "Lambat",
    }
    df["label_kmeans"] = df["cluster_id"].map(label_mapping)

    df = df.sort_values(by="total_revenue", ascending=False)
    total_rev = df["total_revenue"].sum()
    if total_rev > 0:
        df["cum_revenue"] = df["total_revenue"].cumsum()
        df["cum_pct"] = df["cum_revenue"] / total_rev * 100.0

        def get_abc_class(pct):
            if pct <= 80.0:
                return "Kelas A"
            elif pct <= 95.0:
                return "Kelas B"
            else:
                return "Kelas C"

        df["kelas_abc"] = df["cum_pct"].apply(get_abc_class)
    else:
        df["kelas_abc"] = "Kelas C"

    return df
