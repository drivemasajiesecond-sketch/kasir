"""
Modul AI Agent untuk Kasir Pintar:
Menyediakan agen asisten toko cerdas berbasis Tool-Calling (ReAct) yang dapat:
1. Memantau stok kritis, segera restok, dan probabilitas kehabisan stok.
2. Melakukan peramalan permintaan 14 hari untuk produk tertentu.
3. Menganalisis laporan omzet, laba, dan produk terlaris.
4. Mengidentifikasi barang slow-moving dan segmentasi K-Means / ABC.
5. Melaporkan akurasi training & testing model ML (LightGBM, Prophet, MA, RF).
6. Menyusun dan mengeksekusi Rencana Restok (dengan konfirmasi pengguna).

Mendukung dua mode:
- Mode Agen Lokal (100% offline/bawaan, tanpa API key eksternal).
- Mode Gemini LLM Function Calling (opsional jika GEMINI_API_KEY disediakan).
"""

import json
import os
import re
import urllib.error
import urllib.request
from datetime import date, datetime, timedelta
from typing import Any, Dict, List, Optional, Tuple

import joblib
import pandas as pd

from database import (
    DEFAULT_DB_PATH,
    add_stock,
    format_rupiah,
    get_all_products,
    get_db_connection,
    get_model_evaluations,
)
from forecast import (
    calculate_restock_recommendation,
    forecast_product_demand,
    get_all_restock_recommendations,
    get_slow_moving_products,
)
from ml_forecast import (
    GLOBAL_MODEL_PATH,
    STOCKOUT_MODEL_PATH,
    cluster_and_classify_products,
)


# ==============================================================================
# 1. KUMPULAN TOOLS NYATA YANG DAPAT DIPANGGIL OLEH AI AGENT
# ==============================================================================

def tool_get_inventory_status(
    status_filter: Optional[str] = None,
    db_path: Optional[str] = None,
) -> Dict[str, Any]:
    """Mengambil ringkasan status stok seluruh barang dan daftar barang butuh perhatian."""
    df_rec = get_all_restock_recommendations(db_path=db_path)
    if df_rec.empty:
        return {"total_sku": 0, "kritis": 0, "segera_restok": 0, "aman": 0, "items": []}

    kritis_cnt = int((df_rec["status"] == "Kritis").sum())
    reorder_cnt = int((df_rec["status"] == "Segera restok").sum())
    aman_cnt = int((df_rec["status"] == "Aman").sum())

    if status_filter in ("Kritis", "Segera restok", "Aman"):
        df_view = df_rec[df_rec["status"] == status_filter].copy()
    else:
        df_view = df_rec[df_rec["status"].isin(["Kritis", "Segera restok"])].copy()

    df_view = df_view.sort_values(by=["stockout_prob_pct", "suggested_restock"], ascending=[False, False])

    items = []
    for _, r in df_view.head(15).iterrows():
        items.append({
            "product_id": int(r["product_id"]),
            "code": r["code"],
            "name": r["name"],
            "category": r["category"],
            "current_stock": int(r["current_stock"]),
            "lead_time_days": int(r["lead_time_days"]),
            "predicted_lt_demand": float(r["predicted_lead_time_demand"]),
            "suggested_restock": int(r["suggested_restock"]),
            "stockout_prob_pct": float(r["stockout_prob_pct"]),
            "status": r["status"],
            "method": r["method"],
        })

    return {
        "total_sku": len(df_rec),
        "kritis": kritis_cnt,
        "segera_restok": reorder_cnt,
        "aman": aman_cnt,
        "total_suggested_units": int(df_rec["suggested_restock"].sum()),
        "items": items,
    }


def _find_matching_products(query: str, db_path: Optional[str] = None) -> List[Dict[str, Any]]:
    """Mencari produk dari database berdasarkan nama atau kode."""
    products = get_all_products(db_path=db_path)
    if not products or not query.strip():
        return []

    q_clean = query.strip().lower()
    # Hapus kata umum agar pencarian nama barang lebih akurat
    stopwords = {
        "prediksi", "stok", "ramalan", "forecast", "barang", "produk", "cek",
        "berapa", "butuh", "restok", "untuk", "selama", "hari", "ke", "depan",
        "14", "7", "30", "tolong", "lihat", "tampilkan", "analisa", "analisis",
    }
    tokens = [t for t in re.findall(r"[a-z0-9\-]+", q_clean) if t not in stopwords and len(t) >= 2]

    scored = []
    for p in products:
        name_l = p["name"].lower()
        code_l = p["code"].lower()
        score = 0
        if code_l == q_clean or name_l == q_clean:
            score += 100
        elif q_clean in name_l or q_clean in code_l:
            score += 50
        for tok in tokens:
            if tok in code_l:
                score += 20
            elif tok in name_l:
                score += 10
        if score > 0:
            scored.append((score, p))

    scored.sort(key=lambda x: x[0], reverse=True)
    return [item[1] for item in scored]


def tool_forecast_product(query: str, db_path: Optional[str] = None) -> Dict[str, Any]:
    """Meramalkan permintaan 14 hari ke depan dan menghitung rekomendasi restok satu produk."""
    matches = _find_matching_products(query, db_path=db_path)
    if not matches:
        return {"found": False, "query": query, "message": f"Produk yang cocok dengan '{query}' tidak ditemukan."}

    prod = matches[0]
    fc_res = forecast_product_demand(prod["id"], horizon_days=14, db_path=db_path)
    rec = calculate_restock_recommendation(prod, fc_res, db_path=db_path)

    df_fc = fc_res.get("forecast", pd.DataFrame())
    fc_rows = []
    total_14d = 0.0
    if not df_fc.empty:
        total_14d = float(df_fc["yhat"].sum())
        for _, r in df_fc.iterrows():
            fc_rows.append({
                "tanggal": pd.to_datetime(r["ds"]).strftime("%Y-%m-%d"),
                "prediksi_unit": round(float(r["yhat"]), 1),
                "batas_bawah": round(float(r["yhat_lower"]), 1),
                "batas_atas": round(float(r["yhat_upper"]), 1),
            })

    return {
        "found": True,
        "product": {
            "id": prod["id"],
            "code": prod["code"],
            "name": prod["name"],
            "category": prod["category"],
            "sell_price": float(prod["sell_price"]),
            "buy_price": float(prod["buy_price"]),
        },
        "method": fc_res["method"],
        "data_days": int(fc_res["data_days"]),
        "avg_daily_forecast": round(float(fc_res["avg_daily_forecast"]), 1),
        "total_14d_forecast": round(total_14d, 1),
        "recommendation": rec,
        "forecast_14d": fc_rows,
    }


def tool_sales_summary(days: int = 7, db_path: Optional[str] = None) -> Dict[str, Any]:
    """Menganalisis ringkasan penjualan, estimasi laba, dan top 5 barang terlaris."""
    conn = get_db_connection(db_path)
    try:
        cur = conn.cursor()
        cur.execute("SELECT MAX(DATE(datetime)) as max_d FROM transactions")
        max_row = cur.fetchone()
        if not max_row or not max_row["max_d"]:
            return {"total_tx": 0, "total_omzet": 0.0, "total_laba": 0.0, "top_products": []}

        end_dt = pd.to_datetime(max_row["max_d"]).date()
        start_dt = end_dt - timedelta(days=max(0, days - 1))
        start_str = f"{start_dt} 00:00:00"
        end_str = f"{end_dt} 23:59:59"

        tx_df = pd.read_sql_query(
            "SELECT id, datetime, total FROM transactions WHERE datetime BETWEEN ? AND ?",
            conn,
            params=(start_str, end_str),
        )
        items_df = pd.read_sql_query(
            """
            SELECT p.code, p.name, p.category,
                   SUM(ti.qty) as qty_terjual,
                   SUM(ti.qty * ti.price) as omzet,
                   SUM(ti.qty * (ti.price - p.buy_price)) as laba
            FROM transaction_items ti
            JOIN transactions t ON ti.transaction_id = t.id
            JOIN products p ON ti.product_id = p.id
            WHERE t.datetime BETWEEN ? AND ?
            GROUP BY p.id
            ORDER BY qty_terjual DESC
            """,
            conn,
            params=(start_str, end_str),
        )
    finally:
        conn.close()

    total_tx = len(tx_df)
    total_omzet = float(tx_df["total"].sum()) if not tx_df.empty else 0.0
    total_laba = float(items_df["laba"].sum()) if not items_df.empty else 0.0
    total_units = int(items_df["qty_terjual"].sum()) if not items_df.empty else 0
    margin_pct = round((total_laba / total_omzet * 100.0), 1) if total_omzet > 0 else 0.0

    top_5 = []
    if not items_df.empty:
        for _, r in items_df.head(5).iterrows():
            top_5.append({
                "code": r["code"],
                "name": r["name"],
                "category": r["category"],
                "qty_terjual": int(r["qty_terjual"]),
                "omzet": float(r["omzet"]),
                "laba": float(r["laba"]),
            })

    return {
        "period_days": days,
        "start_date": str(start_dt),
        "end_date": str(end_dt),
        "total_tx": total_tx,
        "total_units": total_units,
        "total_omzet": total_omzet,
        "total_laba": total_laba,
        "margin_pct": margin_pct,
        "top_products": top_5,
    }


def tool_slow_moving_and_segmentation(db_path: Optional[str] = None) -> Dict[str, Any]:
    """Mengambil daftar produk slow-moving dan ringkasan klaster K-Means / ABC."""
    slow_list = get_slow_moving_products(days_threshold=30, db_path=db_path)
    slow_items = [
        {
            "code": s["code"],
            "name": s["name"],
            "category": s["category"],
            "stock": int(s["stock"]),
            "frozen_value": float(s["stock"] * s["sell_price"]),
            "last_sale_date": s["last_sale_date"],
            "days_without_sales": int(s["days_without_sales"]),
        }
        for s in slow_list
    ]

    df_cl = cluster_and_classify_products(db_path=db_path)
    cluster_counts = {}
    abc_counts = {}
    if not df_cl.empty:
        cluster_counts = df_cl["label_kmeans"].value_counts().to_dict()
        abc_counts = df_cl["kelas_abc"].value_counts().to_dict()

    return {
        "slow_moving_count": len(slow_items),
        "slow_moving_items": slow_items,
        "kmeans_counts": cluster_counts,
        "abc_counts": abc_counts,
    }


def tool_model_performance(db_path: Optional[str] = None) -> Dict[str, Any]:
    """Mengambil ringkasan akurasi training dan testing model ML yang tersimpan."""
    evals = get_model_evaluations(db_path=db_path)
    overall_latest = {}
    for row in evals:
        if row.get("product_id") == 0:
            m_name = row["model_name"]
            if m_name not in overall_latest:
                wape = float(row["wape"])
                overall_latest[m_name] = {
                    "wape_pct": round(wape * 100.0, 2),
                    "test_accuracy_pct": round(max(0.0, (1.0 - wape) * 100.0), 2),
                    "mae": round(float(row["mae"]), 2),
                    "rmse": round(float(row["rmse"]), 2),
                    "evaluation_date": row["evaluation_date"],
                }

    lgbm_train_acc = None
    if os.path.exists(GLOBAL_MODEL_PATH):
        try:
            b = joblib.load(GLOBAL_MODEL_PATH)
            lgbm_train_acc = b.get("train_accuracy")
        except Exception:
            pass

    rf_train_acc = None
    rf_test_acc = None
    if os.path.exists(STOCKOUT_MODEL_PATH):
        try:
            b = joblib.load(STOCKOUT_MODEL_PATH)
            rf_train_acc = b.get("train_accuracy")
            rf_test_acc = b.get("test_accuracy")
        except Exception:
            pass

    return {
        "overall_forecast_models": overall_latest,
        "lgbm_full_train_accuracy_pct": lgbm_train_acc,
        "stockout_rf_train_accuracy_pct": rf_train_acc,
        "stockout_rf_test_accuracy_pct": rf_test_acc,
    }


def tool_prepare_restock_plan(
    scope: str = "Kritis",
    db_path: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Menyusun rencana restok (Purchase Order) tanpa langsung mengubah DB
    agar dapat dikonfirmasi admin terlebih dahulu.
    scope: 'Kritis' atau 'Semua Mendesak' (Kritis + Segera restok).
    """
    df_rec = get_all_restock_recommendations(db_path=db_path)
    if df_rec.empty:
        return {"items": [], "total_units": 0, "total_estimated_cost": 0.0}

    products = {p["id"]: p for p in get_all_products(db_path=db_path)}
    target_statuses = ["Kritis"] if scope == "Kritis" else ["Kritis", "Segera restok"]
    df_target = df_rec[df_rec["status"].isin(target_statuses) & (df_rec["suggested_restock"] > 0)].copy()

    plan_items = []
    total_units = 0
    total_cost = 0.0

    for _, r in df_target.iterrows():
        pid = int(r["product_id"])
        qty_add = int(r["suggested_restock"])
        buy_price = float(products.get(pid, {}).get("buy_price", 0.0))
        est_cost = qty_add * buy_price
        total_units += qty_add
        total_cost += est_cost
        plan_items.append({
            "product_id": pid,
            "code": r["code"],
            "name": r["name"],
            "status": r["status"],
            "current_stock": int(r["current_stock"]),
            "restock_qty": qty_add,
            "buy_price": buy_price,
            "estimated_cost": est_cost,
        })

    return {
        "scope": scope,
        "items": plan_items,
        "total_units": total_units,
        "total_estimated_cost": total_cost,
    }


def execute_restock_plan(
    plan_items: List[Dict[str, Any]],
    note: str = "Restok disetujui melalui AI Agent Kasir Pintar",
    db_path: Optional[str] = None,
) -> Dict[str, Any]:
    """Mengeksekusi rencana restok yang sudah dikonfirmasi ke tabel products & stock_in."""
    if not plan_items:
        return {"executed": 0, "total_units": 0}

    executed = 0
    total_units = 0
    for item in plan_items:
        qty = int(item.get("restock_qty", 0))
        if qty > 0:
            add_stock(
                product_id=int(item["product_id"]),
                qty=qty,
                note=note,
                db_path=db_path,
            )
            executed += 1
            total_units += qty

    return {"executed": executed, "total_units": total_units}


# ==============================================================================
# 2. INTEGRASI OPSIONAL GEMINI FUNCTION CALLING VIA REST API
# ==============================================================================

GEMINI_TOOLS_DECLARATION = [
    {
        "functionDeclarations": [
            {
                "name": "tool_get_inventory_status",
                "description": "Melihat ringkasan status stok seluruh barang (Kritis, Segera restok, Aman) beserta jumlah rekomendasi restok.",
                "parameters": {
                    "type": "OBJECT",
                    "properties": {
                        "status_filter": {
                            "type": "STRING",
                            "description": "Opsional: 'Kritis', 'Segera restok', atau 'Aman'. Kosongkan untuk semua yang perlu dipesan.",
                        }
                    },
                },
            },
            {
                "name": "tool_forecast_product",
                "description": "Meramalkan permintaan 14 hari ke depan dan menghitung rekomendasi restok untuk satu produk tertentu berdasarkan nama atau kode barang.",
                "parameters": {
                    "type": "OBJECT",
                    "properties": {
                        "query": {
                            "type": "STRING",
                            "description": "Nama atau kode barang, misalnya 'Indomie Goreng', 'Aqua', atau 'MIK-001'.",
                        }
                    },
                    "required": ["query"],
                },
            },
            {
                "name": "tool_sales_summary",
                "description": "Mengambil ringkasan penjualan (omzet, estimasi laba bersih, jumlah transaksi, top 5 terlaris) untuk N hari terakhir.",
                "parameters": {
                    "type": "OBJECT",
                    "properties": {
                        "days": {
                            "type": "INTEGER",
                            "description": "Jumlah hari ke belakang (1=hari ini, 7=minggu terakhir, 30=bulan terakhir, 90=semua).",
                        }
                    },
                },
            },
            {
                "name": "tool_slow_moving_and_segmentation",
                "description": "Mengambil daftar barang slow-moving (tidak terjual 30+ hari) serta ringkasan klaster K-Means dan Analisis Pareto ABC.",
                "parameters": {"type": "OBJECT", "properties": {}},
            },
            {
                "name": "tool_model_performance",
                "description": "Mengambil akurasi training dan testing model ML (LightGBM, Prophet, Moving Average, dan Random Forest Stockout Classifier).",
                "parameters": {"type": "OBJECT", "properties": {}},
            },
            {
                "name": "tool_prepare_restock_plan",
                "description": "Menyusun rencana aksi restok (Purchase Order) untuk barang Kritis atau Semua Mendesak agar admin dapat mengeksekusinya.",
                "parameters": {
                    "type": "OBJECT",
                    "properties": {
                        "scope": {
                            "type": "STRING",
                            "description": "'Kritis' atau 'Semua Mendesak'.",
                        }
                    },
                },
            },
        ]
    }
]


# ==============================================================================
# 3. ORKESTRATOR AI AGENT (LOKAL OTONOM + GEMINI OPTIONAL)
# ==============================================================================

class KasirPintarAgent:
    """
    AI Agent untuk manajemen kasir, inventori, dan prediksi stok minimarket.
    """

    def __init__(self, db_path: Optional[str] = None, gemini_api_key: Optional[str] = None):
        self.db_path = db_path or DEFAULT_DB_PATH
        self.gemini_api_key = (gemini_api_key or os.environ.get("GEMINI_API_KEY", "")).strip()

    def _dispatch_tool(self, name: str, args: Dict[str, Any]) -> Any:
        if name == "tool_get_inventory_status":
            return tool_get_inventory_status(status_filter=args.get("status_filter"), db_path=self.db_path)
        if name == "tool_forecast_product":
            return tool_forecast_product(query=str(args.get("query", "")), db_path=self.db_path)
        if name == "tool_sales_summary":
            return tool_sales_summary(days=int(args.get("days", 7)), db_path=self.db_path)
        if name == "tool_slow_moving_and_segmentation":
            return tool_slow_moving_and_segmentation(db_path=self.db_path)
        if name == "tool_model_performance":
            return tool_model_performance(db_path=self.db_path)
        if name == "tool_prepare_restock_plan":
            return tool_prepare_restock_plan(scope=str(args.get("scope", "Kritis")), db_path=self.db_path)
        return {"error": f"Tool '{name}' tidak dikenal."}

    def run_autonomous_audit(self) -> Dict[str, Any]:
        """Menjalankan audit otonom multi-tool untuk menyusun briefing kondisi toko saat ini."""
        trace = []

        inv = self._dispatch_tool("tool_get_inventory_status", {})
        trace.append({"tool": "tool_get_inventory_status", "args": {}, "summary": f"Kritis: {inv['kritis']}, Segera restok: {inv['segera_restok']}, Aman: {inv['aman']}"})

        sales_7d = self._dispatch_tool("tool_sales_summary", {"days": 7})
        trace.append({"tool": "tool_sales_summary", "args": {"days": 7}, "summary": f"Omzet 7H: {format_rupiah(sales_7d['total_omzet'])}, Laba: {format_rupiah(sales_7d['total_laba'])}"})

        slow = self._dispatch_tool("tool_slow_moving_and_segmentation", {})
        trace.append({"tool": "tool_slow_moving_and_segmentation", "args": {}, "summary": f"Slow-moving: {slow['slow_moving_count']} item"})

        perf = self._dispatch_tool("tool_model_performance", {})
        lgbm_test_acc = perf.get("overall_forecast_models", {}).get("LightGBM", {}).get("test_accuracy_pct", "-")
        trace.append({"tool": "tool_model_performance", "args": {}, "summary": f"Akurasi Testing LightGBM: {lgbm_test_acc}%"})

        plan = self._dispatch_tool("tool_prepare_restock_plan", {"scope": "Kritis"})
        trace.append({"tool": "tool_prepare_restock_plan", "args": {"scope": "Kritis"}, "summary": f"Draf restok: {len(plan['items'])} SKU ({plan['total_units']} unit)"})

        lines = [
            "### 🤖 Briefing Otonom Kondisi Minimarket Hari Ini\n",
            f"1. **Kesehatan Persediaan ({inv['total_sku']} SKU)**:",
            f"   - 🔴 **Stok Kritis**: **{inv['kritis']}** barang (perlu pesan segera).",
            f"   - 🟠 **Segera Restok**: **{inv['segera_restok']}** barang.",
            f"   - 🟢 **Stok Aman**: **{inv['aman']}** barang.\n",
            f"2. **Kinerja Penjualan 7 Hari Terakhir** (`{sales_7d['start_date']}` s.d. `{sales_7d['end_date']}`):",
            f"   - Omzet: **{format_rupiah(sales_7d['total_omzet'])}** ({sales_7d['total_tx']:,} transaksi, {sales_7d['total_units']:,} unit terjual).",
            f"   - Estimasi Laba Bersih: **{format_rupiah(sales_7d['total_laba'])}** (Margin **{sales_7d['margin_pct']}%**).\n",
            f"3. **Barang Slow-Moving & Segmentasi**:",
            f"   - Ditemukan **{slow['slow_moving_count']}** barang tidak terjual selama 30+ hari.",
            f"   - Produk prioritas **Kelas A Pareto**: **{slow['abc_counts'].get('Kelas A', 0)}** barang.\n",
            f"4. **Kesiapan AI Prediksi**:",
            f"   - Model Global **LightGBM** mencapai akurasi testing **{lgbm_test_acc}%** dan **Random Forest Risk Classifier** mencapai **{perf.get('stockout_rf_test_accuracy_pct', '-')}%**.\n",
        ]

        if plan["items"]:
            lines.append(
                f"💡 **Rekomendasi Tindakan Segera**: Saya telah menyiapkan draf restok untuk **{len(plan['items'])} barang kritis** "
                f"(total **{plan['total_units']} unit**, estimasi modal **{format_rupiah(plan['total_estimated_cost'])}**). "
                "Anda dapat langsung menyetujuinya lewat tombol konfirmasi di bawah."
            )

        df_table = pd.DataFrame(inv["items"]) if inv["items"] else None
        return {
            "mode": "Agen Otonom Lokal (Audit Multi-Tool)",
            "answer": "\n".join(lines),
            "trace": trace,
            "table": df_table,
            "action_plan": plan if plan["items"] else None,
        }

    def _run_gemini_agent(self, user_message: str) -> Optional[Dict[str, Any]]:
        """Menjalankan Gemini Function Calling jika API key tersedia."""
        if not self.gemini_api_key:
            return None

        url = (
            "https://generativelanguage.googleapis.com/v1beta/models/"
            f"gemini-2.5-flash:generateContent?key={self.gemini_api_key}"
        )
        system_instruction = (
            "Anda adalah AI Agent Asisten Toko Minimarket 'Kasir Pintar' berbahasa Indonesia. "
            "Selalu gunakan tools yang tersedia untuk mengambil data faktual dari database sebelum menjawab. "
            "Gunakan format Rupiah (contoh: Rp 15.000). Jawab ringkas, jelas, dan berbasis data."
        )

        contents = [{"role": "user", "parts": [{"text": user_message}]}]
        trace = []
        action_plan = None
        attached_table = None

        for _ in range(4):
            payload = {
                "systemInstruction": {"parts": [{"text": system_instruction}]},
                "contents": contents,
                "tools": GEMINI_TOOLS_DECLARATION,
            }
            req = urllib.request.Request(
                url,
                data=json.dumps(payload).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            try:
                with urllib.request.urlopen(req, timeout=20) as resp:
                    data = json.loads(resp.read().decode("utf-8"))
            except Exception:
                return None

            candidates = data.get("candidates", [])
            if not candidates:
                return None
            content = candidates[0].get("content", {})
            parts = content.get("parts", [])
            if not parts:
                return None

            contents.append(content)
            function_calls = [p["functionCall"] for p in parts if "functionCall" in p]

            if not function_calls:
                text_parts = [p.get("text", "") for p in parts if "text" in p]
                final_answer = "\n".join(text_parts).strip()
                if final_answer:
                    return {
                        "mode": "Gemini LLM Function-Calling Agent",
                        "answer": final_answer,
                        "trace": trace,
                        "table": attached_table,
                        "action_plan": action_plan,
                    }
                return None

            response_parts = []
            for fc in function_calls:
                fn_name = fc["name"]
                fn_args = fc.get("args", {}) or {}
                res = self._dispatch_tool(fn_name, fn_args)
                trace.append({"tool": fn_name, "args": fn_args, "summary": "Dieksekusi oleh Gemini Agent"})

                if fn_name == "tool_prepare_restock_plan" and isinstance(res, dict) and res.get("items"):
                    action_plan = res
                if fn_name == "tool_get_inventory_status" and isinstance(res, dict) and res.get("items"):
                    attached_table = pd.DataFrame(res["items"])

                response_parts.append({
                    "functionResponse": {
                        "name": fn_name,
                        "response": {"result": res},
                    }
                })
            contents.append({"role": "user", "parts": response_parts})

        return None

    def _run_local_agent(self, user_message: str) -> Dict[str, Any]:
        """Menjalankan Agen Lokal berbasis routing intent & eksekusi tool nyata."""
        q = user_message.strip().lower()
        trace = []
        sections = []
        attached_table = None
        action_plan = None
        chart_df = None

        # 0. Audit penuh
        if any(k in q for k in ["audit", "ringkasan toko", "briefing", "kondisi toko", "halo", "hai", "bantu"]):
            if not any(k in q for k in ["prediksi", "omzet", "slow", "restok", "akurasi", "kritis"]):
                return self.run_autonomous_audit()

        # 1. Rencana aksi restok (PO)
        wants_restock_plan = any(k in q for k in ["buatkan po", "rencana restok", "eksekusi restok", "pesan barang", "order sekarang", "ajukan restok"])
        if wants_restock_plan:
            scope = "Semua Mendesak" if any(k in q for k in ["semua", "segera", "lengkap"]) else "Kritis"
            plan = self._dispatch_tool("tool_prepare_restock_plan", {"scope": scope})
            trace.append({"tool": "tool_prepare_restock_plan", "args": {"scope": scope}, "summary": f"{len(plan['items'])} SKU siap direstok"})
            if plan["items"]:
                action_plan = plan
                attached_table = pd.DataFrame(plan["items"])
                sections.append(
                    f"### 🛒 Rencana Aksi Restok ({scope})\n"
                    f"Ditemukan **{len(plan['items'])} barang** yang perlu diisi ulang dengan total **{plan['total_units']:,} unit** "
                    f"(estimasi modal beli **{format_rupiah(plan['total_estimated_cost'])}**).\n"
                    "Silakan periksa tabel di bawah lalu klik **✅ Eksekusi Restok Sekarang** untuk memperbarui stok otomatis."
                )
            else:
                sections.append("### 🛒 Rencana Aksi Restok\nSaat ini tidak ada barang dalam kategori tersebut yang membutuhkan penambahan stok.")

        # 2. Cek apakah menanyakan prediksi produk spesifik
        matched_prods = _find_matching_products(user_message, db_path=self.db_path)
        asks_forecast_or_product = any(k in q for k in ["prediksi", "ramal", "forecast", "perkiraan", "kebutuhan"]) or bool(matched_prods)
        if matched_prods and asks_forecast_or_product:
            fc_out = self._dispatch_tool("tool_forecast_product", {"query": user_message})
            if fc_out.get("found"):
                p = fc_out["product"]
                rec = fc_out["recommendation"]
                trace.append({
                    "tool": "tool_forecast_product",
                    "args": {"query": p["name"]},
                    "summary": f"Metode: {fc_out['method']} | Status: {rec['status']} | Saran restok: +{rec['suggested_restock']} unit",
                })
                sections.append(
                    f"### 🔮 Analisis & Prediksi 14 Hari: {p['name']} (`{p['code']}`)\n"
                    f"- **Metode Terbaik Terpilih**: `{fc_out['method']}` (riwayat {fc_out['data_days']} hari)\n"
                    f"- **Rata-Rata Prediksi Harian**: **{fc_out['avg_daily_forecast']} unit/hari** "
                    f"(Total 14 hari: **{fc_out['total_14d_forecast']} unit**)\n"
                    f"- **Stok Saat Ini**: **{rec['current_stock']} unit** | Lead Time: **{rec['lead_time_days']} hari** | "
                    f"Reorder Point: **{rec['reorder_point']} unit**\n"
                    f"- **Status Stok**: **{rec['status']}** | **Probabilitas Habis 7 Hari**: **{rec['stockout_prob_pct']}%**\n"
                    f"- **Rekomendasi Restok**: **{rec['suggested_restock']} unit**"
                )
                if fc_out["forecast_14d"]:
                    chart_df = pd.DataFrame(fc_out["forecast_14d"])
                    if attached_table is None:
                        attached_table = chart_df

        # 3. Status stok kritis / segera restok / persediaan umum
        if any(k in q for k in ["kritis", "habis", "segera restok", "perlu dipesan", "inventori", "stok menipis", "stok tipis"]):
            filt = "Kritis" if ("kritis" in q and "segera" not in q) else None
            inv = self._dispatch_tool("tool_get_inventory_status", {"status_filter": filt})
            trace.append({"tool": "tool_get_inventory_status", "args": {"status_filter": filt}, "summary": f"Kritis: {inv['kritis']}, Segera restok: {inv['segera_restok']}"})
            sections.append(
                f"### 📦 Status Persediaan Minimarket ({inv['total_sku']} Barang)\n"
                f"- 🔴 **Kritis**: **{inv['kritis']}** barang\n"
                f"- 🟠 **Segera restok**: **{inv['segera_restok']}** barang\n"
                f"- 🟢 **Aman**: **{inv['aman']}** barang\n"
                f"- Total unit disarankan untuk dipesan: **{inv['total_suggested_units']:,} unit**"
            )
            if inv["items"] and attached_table is None:
                attached_table = pd.DataFrame(inv["items"])
            if action_plan is None and inv["kritis"] > 0:
                plan = self._dispatch_tool("tool_prepare_restock_plan", {"scope": "Kritis"})
                if plan["items"]:
                    action_plan = plan

        # 4. Laporan penjualan / omzet / laba / terlaris
        if any(k in q for k in ["omzet", "penjualan", "laba", "untung", "profit", "terlaris", "laku keras", "transaksi", "laporan"]):
            days = 7
            if any(k in q for k in ["hari ini", "harian", "sehari"]):
                days = 1
            elif any(k in q for k in ["30 hari", "sebulan", "bulanan", "bulan"]):
                days = 30
            elif any(k in q for k in ["90 hari", "semua", "keseluruhan"]):
                days = 90

            sales = self._dispatch_tool("tool_sales_summary", {"days": days})
            trace.append({"tool": "tool_sales_summary", "args": {"days": days}, "summary": f"Omzet: {format_rupiah(sales['total_omzet'])}, Laba: {format_rupiah(sales['total_laba'])}"})

            top_lines = "\n".join([
                f"  {i}. **{tp['name']}**: {tp['qty_terjual']:,} unit ({format_rupiah(tp['omzet'])})"
                for i, tp in enumerate(sales["top_products"], start=1)
            ])
            sections.append(
                f"### 💰 Ringkasan Penjualan {days} Hari Terakhir (`{sales['start_date']}` s.d. `{sales['end_date']}`)\n"
                f"- **Total Omzet**: **{format_rupiah(sales['total_omzet'])}**\n"
                f"- **Estimasi Laba Bersih**: **{format_rupiah(sales['total_laba'])}** (Margin **{sales['margin_pct']}%**)\n"
                f"- **Jumlah Transaksi**: **{sales['total_tx']:,}** struk (**{sales['total_units']:,}** unit terjual)\n"
                f"- **Top 5 Produk Terlaris**:\n{top_lines}"
            )
            if attached_table is None and sales["top_products"]:
                attached_table = pd.DataFrame(sales["top_products"])

        # 5. Slow-moving & K-Means / ABC
        if any(k in q for k in ["slow", "tidak laku", "macet", "beku", "klaster", "kmeans", "k-means", "abc", "pareto", "segmentasi"]):
            slow = self._dispatch_tool("tool_slow_moving_and_segmentation", {})
            trace.append({"tool": "tool_slow_moving_and_segmentation", "args": {}, "summary": f"Slow-moving: {slow['slow_moving_count']} barang"})
            slow_lines = "\n".join([
                f"  - **{it['name']}** (`{it['code']}`): sisa {it['stock']} unit, tidak laku {it['days_without_sales']} hari (nilai beku {format_rupiah(it['frozen_value'])})"
                for it in slow["slow_moving_items"]
            ]) or "  - Tidak ada barang slow-moving."
            sections.append(
                f"### ⏳ Barang Slow-Moving & Segmentasi Inventori\n"
                f"- **Barang Tidak Laku >= 30 Hari ({slow['slow_moving_count']} SKU)**:\n{slow_lines}\n"
                f"- **Klaster K-Means**: Cepat laku (`{slow['kmeans_counts'].get('Cepat laku', 0)}`), "
                f"Sedang (`{slow['kmeans_counts'].get('Sedang', 0)}`), Lambat (`{slow['kmeans_counts'].get('Lambat', 0)}`)\n"
                f"- **Pareto ABC**: Kelas A (`{slow['abc_counts'].get('Kelas A', 0)}`), "
                f"Kelas B (`{slow['abc_counts'].get('Kelas B', 0)}`), Kelas C (`{slow['abc_counts'].get('Kelas C', 0)}`)"
            )
            if attached_table is None and slow["slow_moving_items"]:
                attached_table = pd.DataFrame(slow["slow_moving_items"])

        # 6. Akurasi / Evaluasi Model AI
        if any(k in q for k in ["akurasi", "evaluasi", "wape", "mae", "model", "ai", "lightgbm", "prophet", "training", "testing"]):
            perf = self._dispatch_tool("tool_model_performance", {})
            trace.append({"tool": "tool_model_performance", "args": {}, "summary": "Membaca metrik akurasi training & testing"})
            m_lines = []
            for m_name, m_val in perf.get("overall_forecast_models", {}).items():
                m_lines.append(
                    f"  - **{m_name}**: Akurasi Testing **{m_val['test_accuracy_pct']}%** "
                    f"(WAPE {m_val['wape_pct']}%, MAE {m_val['mae']})"
                )
            sections.append(
                f"### 🧪 Performa & Akurasi Model AI\n"
                f"- **LightGBM (Akurasi Training Full)**: **{perf.get('lgbm_full_train_accuracy_pct', '-')}%**\n"
                + ("\n".join(m_lines) if m_lines else "")
                + f"\n- **Random Forest Stockout Classifier**: Training **{perf.get('stockout_rf_train_accuracy_pct', '-')}%** "
                f"| Testing **{perf.get('stockout_rf_test_accuracy_pct', '-')}%**"
            )

        if not sections:
            return self.run_autonomous_audit()

        return {
            "mode": "Agen Otonom Lokal (Tool-Calling)",
            "answer": "\n\n".join(sections),
            "trace": trace,
            "table": attached_table,
            "chart_df": chart_df,
            "action_plan": action_plan,
        }

    def ask(self, user_message: str) -> Dict[str, Any]:
        """Menjawab permintaan pengguna menggunakan Gemini Agent (jika aktif) atau Agen Lokal."""
        if self.gemini_api_key:
            gemini_res = self._run_gemini_agent(user_message)
            if gemini_res is not None:
                return gemini_res
        return self._run_local_agent(user_message)
