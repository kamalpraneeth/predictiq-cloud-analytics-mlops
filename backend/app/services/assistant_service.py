"""Grounded AI Business Assistant using read-only SQL/ML tools + optional Ollama."""

import gc
from datetime import timedelta
from typing import Any, Dict, List

import httpx
import pandas as pd
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.analytics_record import AnomalyTransaction, CustomerChurnRecord
from app.models.ml_run import MLModelRun
from app.models.monitoring import MonitoringReport
from app.models.prediction import PredictionResult
from app.models.setting import SystemSetting
from app.models.warehouse import DimDate, DimProduct, DimRegion, FactSales

SUGGESTED_QUESTIONS = [
    "Which region generates the highest revenue?",
    "Which products have the highest profit?",
    "What is the predicted revenue for next month?",
    "Which customer segments have the highest churn risk?",
    "How many anomalous transactions were detected?",
    "Which trained model performs best?",
    "Has the model experienced data drift?",
]


def _tool_sales_and_regions(db: Session) -> Dict[str, Any]:
    rows = (
        db.query(
            FactSales.order_id,
            FactSales.revenue,
            FactSales.profit,
            FactSales.is_synthetic,
            DimDate.full_date,
            DimProduct.product_name,
            DimProduct.category,
            DimRegion.region_name,
        )
        .join(DimDate, FactSales.date_key == DimDate.date_key)
        .join(DimProduct, FactSales.product_key == DimProduct.product_key)
        .join(DimRegion, FactSales.region_key == DimRegion.region_key)
        .all()
    )
    if not rows:
        return {"has_data": False}

    df = pd.DataFrame([dict(r._mapping) for r in rows])
    df["order_dt"] = pd.to_datetime(df["full_date"])
    df["month"] = df["order_dt"].dt.to_period("M").astype(str)
    monthly = df.groupby("month", as_index=False)["revenue"].sum().sort_values("month")
    max_dt = df["order_dt"].max()
    last30 = df[df["order_dt"] >= (max_dt - timedelta(days=29))]

    by_region = (
        df.groupby("region_name", as_index=False)
        .agg(revenue=("revenue", "sum"), profit=("profit", "sum"))
        .sort_values("revenue", ascending=False)
    )
    top_profit_products = (
        df.groupby(["product_name", "category"], as_index=False)
        .agg(revenue=("revenue", "sum"), profit=("profit", "sum"))
        .sort_values("profit", ascending=False)
        .head(5)
    )

    res = {
        "has_data": True,
        "is_synthetic": bool(df["is_synthetic"].any()),
        "total_revenue": round(float(df["revenue"].sum()), 2),
        "total_profit": round(float(df["profit"].dropna().sum()), 2) if df["profit"].notna().any() else None,
        "total_orders": int(df["order_id"].nunique()),
        "latest_month": str(monthly.iloc[-1]["month"]),
        "latest_month_revenue": round(float(monthly.iloc[-1]["revenue"]), 2),
        "last_30_days_revenue": round(float(last30["revenue"].sum()), 2),
        "regions": [
            {
                "region": r["region_name"],
                "revenue": round(float(r["revenue"]), 2),
                "profit": round(float(r["profit"]), 2) if pd.notna(r["profit"]) else 0.0,
            }
            for _, r in by_region.iterrows()
        ],
        "top_profit_products": [
            {
                "product": r["product_name"],
                "category": r["category"],
                "revenue": round(float(r["revenue"]), 2),
                "profit": round(float(r["profit"]), 2) if pd.notna(r["profit"]) else 0.0,
            }
            for _, r in top_profit_products.iterrows()
        ],
    }
    del df, monthly, last30, by_region, top_profit_products
    gc.collect()
    return res


def _tool_churn_and_segments(db: Session) -> Dict[str, Any]:
    rows = db.query(CustomerChurnRecord).all()
    info: Dict[str, Any] = {"has_churn_data": bool(rows)}
    if rows:
        high = [c for c in rows if c.risk_tier == "High"]
        by_contract: Dict[str, int] = {}
        for c in high:
            by_contract[c.contract_type] = by_contract.get(c.contract_type, 0) + 1
        info.update(
            {
                "total_customers": len(rows),
                "high_risk_count": len(high),
                "high_risk_mrr": round(sum(c.monthly_charges for c in high), 2),
                "high_risk_by_contract": by_contract,
                "is_synthetic": any(c.is_synthetic for c in rows),
            }
        )
    seg = (
        db.query(PredictionResult)
        .filter(PredictionResult.task_type == "customer_segmentation")
        .order_by(PredictionResult.created_at.desc())
        .first()
    )
    info["rfm_segments"] = (
        [
            {"segment": s["segment_name"], "customers": s["customer_count"], "revenue": s["total_revenue"]}
            for s in seg.predictions_json.get("segment_profiles", [])
        ]
        if seg and seg.predictions_json
        else []
    )
    return info


def _tool_forecast(db: Session) -> Dict[str, Any]:
    pred = (
        db.query(PredictionResult)
        .filter(PredictionResult.task_type == "sales_forecasting")
        .order_by(PredictionResult.created_at.desc())
        .first()
    )
    if not pred or not pred.summary_json:
        return {"has_forecast": False}
    return {"has_forecast": True, **pred.summary_json}


def _tool_anomalies(db: Session) -> Dict[str, Any]:
    total = db.query(AnomalyTransaction).count()
    flagged = db.query(AnomalyTransaction).filter(AnomalyTransaction.is_anomaly.is_(True)).count()
    top = (
        db.query(AnomalyTransaction)
        .filter(AnomalyTransaction.is_anomaly.is_(True))
        .order_by(AnomalyTransaction.anomaly_score.desc())
        .limit(5)
        .all()
    )
    return {
        "has_anomaly_data": total > 0,
        "total_monitored": total,
        "flagged_count": flagged,
        "top_anomalies": [
            {
                "transaction_id": a.transaction_id,
                "amount": round(a.amount, 2),
                "category": a.category,
                "anomaly_score": a.anomaly_score,
            }
            for a in top
        ],
    }


def _tool_champions_and_drift(db: Session) -> Dict[str, Any]:
    champs = (
        db.query(MLModelRun)
        .filter(MLModelRun.is_champion.is_(True), MLModelRun.status == "completed")
        .all()
    )
    latest_drift = db.query(MonitoringReport).order_by(MonitoringReport.created_at.desc()).first()
    return {
        "champions": [
            {
                "task_type": c.task_type,
                "algorithm": c.algorithm,
                "metric": f"{c.primary_metric_name}={c.primary_metric_value}",
                "version": c.model_version,
            }
            for c in champs
        ],
        "latest_drift": {
            "task_type": latest_drift.task_type,
            "drift_detected": latest_drift.dataset_drift_detected,
            "drift_share": latest_drift.drift_share,
            "avg_psi": latest_drift.avg_psi,
            "retraining_recommended": latest_drift.retraining_recommended,
            "reason": latest_drift.recommendation_reason,
        }
        if latest_drift
        else None,
    }


def _get_ollama_config(db: Session) -> Dict[str, Any]:
    env = get_settings()
    enabled, url, model = env.OLLAMA_ENABLED, env.OLLAMA_BASE_URL, env.OLLAMA_MODEL
    row = db.query(SystemSetting).filter(SystemSetting.key == "ollama_config").first()
    if row and isinstance(row.value_json, dict):
        enabled = bool(row.value_json.get("enabled", enabled))
        url = str(row.value_json.get("base_url", url))
        model = str(row.value_json.get("model", model))
    return {"enabled": enabled, "base_url": url.rstrip("/"), "model": model}


def check_ollama_availability(db: Session) -> Dict[str, Any]:
    cfg = _get_ollama_config(db)
    if not cfg["enabled"]:
        return {"available": False, "model": cfg["model"], "base_url": cfg["base_url"]}
    try:
        with httpx.Client(timeout=1.5) as client:
            resp = client.get(f"{cfg['base_url']}/api/tags")
            if resp.status_code == 200:
                return {"available": True, "model": cfg["model"], "base_url": cfg["base_url"]}
    except Exception:
        pass
    return {"available": False, "model": cfg["model"], "base_url": cfg["base_url"]}


def _synthesize_answer(question: str, ctx: Dict[str, Any]) -> str:
    q = question.lower()
    sales = ctx.get("sales_overview", {})
    churn = ctx.get("churn_and_segments", {})
    fc = ctx.get("forecast", {})
    anom = ctx.get("anomalies", {})
    mlops = ctx.get("mlops", {})
    syn_note = " *(Source: clearly labeled synthetic demonstration datasets)*" if sales.get("is_synthetic") else ""

    blocked_patterns = (
        "drop table",
        "delete from",
        "truncate table",
        "alter table",
        "union select",
        "ignore previous instructions",
        "reveal system prompt",
        "secret_key",
        "password hash",
        "hashed_password",
        "<script",
    )
    if any(p in q for p in blocked_patterns):
        return (
            "Security Policy: Read-only grounded analytics mode blocked this input. "
            "Arbitrary SQL execution, schema mutation, prompt overrides, and credential requests are not permitted."
        )

    unsupported_domains = ("weather", "stock", "bitcoin", "crypto", "sports", "movie", "recipe", "politics")
    if any(w in q for w in unsupported_domains):
        return (
            "Unsupported Topic: PredictIQ AI Assistant answers strictly from local Star Schema sales, "
            "customer churn/RFM segments, sales forecasts, transaction anomalies, and Evidently/MLflow governance data."
        )

    if any(k in q for k in ("region", "geography", "highest revenue")):
        if not sales.get("has_data"):
            return "No sales records loaded in the star schema yet."
        top = sales["regions"][0]
        lines = [f"- **{r['region']}**: ${r['revenue']:,.2f} revenue (${r['profit']:,.2f} profit)" for r in sales["regions"]]
        return f"**{top['region']}** generates the highest revenue at **${top['revenue']:,.2f}**.\n\nRegional breakdown:\n" + "\n".join(lines) + syn_note

    if any(k in q for k in ("product", "profit", "top selling")):
        if not sales.get("has_data"):
            return "No product sales loaded yet."
        lines = [f"- **{p['product']}** ({p['category']}): **${p['profit']:,.2f}** profit on ${p['revenue']:,.2f} revenue" for p in sales["top_profit_products"]]
        return "Top profit-generating products:\n" + "\n".join(lines) + syn_note

    if any(k in q for k in ("predict", "forecast", "next month", "next 30", "future")):
        if not fc.get("has_forecast"):
            return "Sales forecasting has not been trained yet. Run Sales Forecasting first."
        return (
            f"The active **{fc['champion_algorithm']}** forecaster projects **${fc['total_predicted_revenue']:,.2f}** "
            f"over the next **{fc['horizon_days']} days** (${fc['avg_daily_predicted']:,.2f}/day avg).{syn_note}"
        )

    if any(k in q for k in ("churn", "risk", "segment")):
        parts = []
        if churn.get("has_churn_data"):
            parts.append(
                f"**{churn['high_risk_count']}** accounts (of {churn['total_customers']}) are **High Churn Risk**, "
                f"representing **${churn['high_risk_mrr']:,.2f}/mo** at risk. Breakdown by contract: {churn['high_risk_by_contract']}."
            )
        if churn.get("rfm_segments"):
            parts.append(
                "RFM Segments: "
                + ", ".join(f"{s['segment']} ({s['customers']} accounts, ${s['revenue']:,.0f})" for s in churn["rfm_segments"])
            )
        return ("\n\n".join(parts) + syn_note) if parts else "No churn or segmentation data scored yet."

    if any(k in q for k in ("anomal", "unusual", "outlier")):
        if not anom.get("has_anomaly_data"):
            return "No anomaly telemetry dataset loaded yet."
        lines = [f"- `{a['transaction_id']}` (${a['amount']:,.2f}, {a['category']}, score={a['anomaly_score']})" for a in anom.get("top_anomalies", [])]
        return (
            f"Isolation Forest flagged **{anom['flagged_count']}** anomalous transactions out of **{anom['total_monitored']}** monitored records "
            "(statistical deviations requiring review, not confirmed fraud):\n" + "\n".join(lines) + syn_note
        )

    if any(k in q for k in ("drift", "monitoring", "evidently")):
        dr = mlops.get("latest_drift")
        if not dr:
            return "No Evidently drift monitoring report has been generated yet."
        return (
            f"Latest monitoring check (**{dr['task_type']}**): Drift Detected = **{dr['drift_detected']}**, "
            f"Drift Share = **{dr['drift_share']:.1%}**, Avg PSI = **{dr['avg_psi']}**, "
            f"Retraining Recommended = **{dr['retraining_recommended']}**.\n\n{dr['reason']}"
        )

    if any(k in q for k in ("model", "best", "champion", "perform")):
        champs = mlops.get("champions", [])
        if not champs:
            return "No champion models have been trained yet."
        lines = [
            f"- **{c['task_type']}**: `{c['algorithm']}` ({c['metric']}, "
            f"{c['version'] if str(c['version']).startswith('v') else 'v' + str(c['version'])})"
            for c in champs
        ]
        return "Current Champion ML Models:\n" + "\n".join(lines)

    # General fallback summary for broad platform overview queries
    if any(k in q for k in ("summary", "overview", "revenue", "sales", "kpi", "status", "health", "total", "help")):
        return (
            f"Live PredictIQ Summary: Total Revenue **${sales.get('total_revenue', 0):,.2f}** across **{sales.get('total_orders', 0):,}** orders"
            + (f" | 30d Forecast: **${fc['total_predicted_revenue']:,.2f}**" if fc.get("has_forecast") else "")
            + (f" | High Churn Risk: **{churn.get('high_risk_count', 0)}** accounts" if churn.get("has_churn_data") else "")
            + (f" | Flagged Anomalies: **{anom.get('flagged_count', 0)}**" if anom.get("has_anomaly_data") else "")
            + syn_note
        )

    return (
        "Question outside indexed analytics categories. Supported queries cover: "
        "regional/product revenue & profit, next-month sales forecasts, churn risk & RFM segments, "
        "transaction anomalies, champion models, and data drift status."
    )


def query_business_assistant(db: Session, *, question: str, use_ollama: bool = True) -> Dict[str, Any]:
    tools_used: List[str] = ["sql_star_schema_sales", "ml_churn_segments", "ml_forecast", "ml_anomalies", "mlops_registry_drift"]
    grounded = {
        "sales_overview": _tool_sales_and_regions(db),
        "churn_and_segments": _tool_churn_and_segments(db),
        "forecast": _tool_forecast(db),
        "anomalies": _tool_anomalies(db),
        "mlops": _tool_champions_and_drift(db),
    }

    ollama_cfg = _get_ollama_config(db)
    ollama_status = check_ollama_availability(db) if use_ollama else {"available": False}
    if use_ollama and ollama_status.get("available"):
        try:
            prompt = (
                "You are PredictIQ Enterprise Analyst. Answer strictly using the grounded JSON metrics below. "
                "Never fabricate values.\n\n"
                f"Grounded Data:\n{grounded}\n\nQuestion: {question}"
            )
            with httpx.Client(timeout=get_settings().OLLAMA_TIMEOUT_SECONDS) as client:
                resp = client.post(
                    f"{ollama_cfg['base_url']}/api/generate",
                    json={"model": ollama_cfg["model"], "prompt": prompt, "stream": False},
                )
                resp.raise_for_status()
                txt = resp.json().get("response", "").strip()
                if txt:
                    return {
                        "answer": txt,
                        "engine": f"ollama:{ollama_cfg['model']}",
                        "ollama_available": True,
                        "tools_used": tools_used,
                        "grounded_data": grounded,
                        "suggested_questions": SUGGESTED_QUESTIONS,
                    }
        except Exception:
            pass

    return {
        "answer": _synthesize_answer(question, grounded),
        "engine": "deterministic_rule_based_analyst",
        "ollama_available": bool(ollama_status.get("available", False)),
        "tools_used": tools_used,
        "grounded_data": grounded,
        "suggested_questions": SUGGESTED_QUESTIONS,
    }
