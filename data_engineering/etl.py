"""Idempotent ETL pipeline: standardization, deduplication, imputation, outliers, and features."""

import time
from typing import Any, Dict, List, Tuple

import numpy as np
import pandas as pd

from data_engineering.validation import evaluate_data_quality


def _flag_iqr_outliers(df: pd.DataFrame, target_cols: List[str]) -> pd.Series:
    mask = pd.Series(False, index=df.index)
    for col in target_cols:
        if col not in df.columns:
            continue
        series = pd.to_numeric(df[col], errors="coerce").dropna()
        if len(series) < 8:
            continue
        q1, q3 = float(series.quantile(0.25)), float(series.quantile(0.75))
        iqr = q3 - q1
        if iqr <= 0:
            continue
        lower, upper = q1 - 1.5 * iqr, q3 + 1.5 * iqr
        num = pd.to_numeric(df[col], errors="coerce")
        mask = mask | ((num < lower) | (num > upper)).fillna(False)
    return mask


def run_etl_pipeline(
    raw_df: pd.DataFrame, dataset_type: str = "custom"
) -> Tuple[pd.DataFrame, Dict[str, Any]]:
    started = time.perf_counter()
    steps_log: List[Dict[str, str]] = []

    df = raw_df.copy()
    rows_in = int(len(df))
    quality_before = evaluate_data_quality(df, dataset_type=dataset_type)
    steps_log.append(
        {
            "step": "Profile Raw Dataset",
            "status": "completed",
            "detail": f"Profiled {rows_in} rows × {len(df.columns)} cols (quality={quality_before['overall_score']}%).",
        }
    )

    df.columns = [str(c).strip().lower().replace(" ", "_") for c in df.columns]
    # Normalize common business column aliases without inventing missing metrics
    if dataset_type == "retail_transactions":
        if "transaction_id" in df.columns and "order_id" not in df.columns:
            df = df.rename(columns={"transaction_id": "order_id"})
        if "product_name" in df.columns and "product" not in df.columns:
            df = df.rename(columns={"product_name": "product"})
        if "discount" in df.columns and "discount_pct" not in df.columns:
            df = df.rename(columns={"discount": "discount_pct"})

    for col in df.select_dtypes(include=["object", "string"]).columns:
        df[col] = df[col].apply(lambda v: v.strip() if isinstance(v, str) else v)

    steps_log.append(
        {
            "step": "Standardize Columns & Trim Text",
            "status": "completed",
            "detail": "Normalized headers to snake_case and trimmed string whitespace.",
        }
    )

    before_dedup = len(df)
    df = df.drop_duplicates()
    if dataset_type == "retail_transactions" and "order_id" in df.columns:
        df = df.drop_duplicates(subset=["order_id"], keep="first")
    elif dataset_type == "customer_churn" and "customer_id" in df.columns:
        df = df.drop_duplicates(subset=["customer_id"], keep="first")
    elif dataset_type == "anomaly_transactions" and "transaction_id" in df.columns:
        df = df.drop_duplicates(subset=["transaction_id"], keep="first")
    duplicates_removed = before_dedup - int(len(df))
    steps_log.append(
        {
            "step": "Idempotent Deduplication",
            "status": "completed",
            "detail": f"Removed {duplicates_removed} duplicate record(s).",
        }
    )

    if dataset_type == "retail_transactions":
        if "order_date" in df.columns:
            df["order_date"] = pd.to_datetime(df["order_date"], errors="coerce").dt.date
            df = df.dropna(subset=["order_date"])
        for num_col in ("quantity", "unit_price", "discount_pct", "revenue", "cost", "profit"):
            if num_col in df.columns:
                df[num_col] = pd.to_numeric(df[num_col], errors="coerce")
        if "revenue" not in df.columns and {"quantity", "unit_price"}.issubset(df.columns):
            disc = df["discount_pct"].fillna(0.0) if "discount_pct" in df.columns else 0.0
            df["revenue"] = (df["quantity"] * df["unit_price"] * (1.0 - disc / 100.0)).round(2)
        if "profit" not in df.columns and {"revenue", "cost"}.issubset(df.columns):
            df["profit"] = (df["revenue"] - df["cost"]).round(2)
    elif dataset_type == "customer_churn":
        for num_col in (
            "tenure_months",
            "monthly_charges",
            "total_charges",
            "support_tickets",
            "login_frequency_30d",
            "payment_delay_days",
        ):
            if num_col in df.columns:
                df[num_col] = pd.to_numeric(df[num_col], errors="coerce")
        if "auto_pay" in df.columns:
            df["auto_pay"] = df["auto_pay"].apply(
                lambda v: str(v).strip().lower() in ("1", "true", "yes", "y")
                if not isinstance(v, (bool, np.bool_))
                else bool(v)
            )
        if "churned" in df.columns:
            def _parse_churned(v: Any) -> int:
                if pd.isna(v):
                    return 0
                if isinstance(v, (bool, np.bool_)):
                    return int(v)
                s = str(v).strip().lower()
                if s in ("1", "1.0", "true", "yes", "y", "churned"):
                    return 1
                if s in ("0", "0.0", "false", "no", "n", "retained"):
                    return 0
                num = pd.to_numeric(v, errors="coerce")
                return 0 if pd.isna(num) else int(num != 0)

            df["churned"] = df["churned"].apply(_parse_churned).astype(int)
    elif dataset_type == "anomaly_transactions":
        if "timestamp" in df.columns:
            df["timestamp"] = pd.to_datetime(df["timestamp"], errors="coerce", utc=True)
            df = df.dropna(subset=["timestamp"])
        for num_col in ("amount", "quantity", "hour_of_day", "velocity_24h", "distance_from_home_km"):
            if num_col in df.columns:
                df[num_col] = pd.to_numeric(df[num_col], errors="coerce")

    missing_before = int(df.isna().sum().sum())
    for col in df.columns:
        if df[col].isna().sum() == 0:
            continue
        if pd.api.types.is_numeric_dtype(df[col]):
            med = df[col].median()
            df[col] = df[col].fillna(0.0 if pd.isna(med) else med)
        else:
            mode_s = df[col].mode(dropna=True)
            df[col] = df[col].fillna(mode_s.iloc[0] if not mode_s.empty else "Unknown")
    missing_imputed = max(0, missing_before - int(df.isna().sum().sum()))
    steps_log.append(
        {
            "step": "Type Enforcement & Missing Imputation",
            "status": "completed",
            "detail": f"Enforced schema types and imputed {missing_imputed} missing cell(s).",
        }
    )

    if dataset_type == "retail_transactions":
        out_cols = [c for c in ("revenue", "quantity", "unit_price") if c in df.columns]
    elif dataset_type == "customer_churn":
        out_cols = [c for c in ("monthly_charges", "total_charges", "support_tickets") if c in df.columns]
    elif dataset_type == "anomaly_transactions":
        out_cols = [c for c in ("amount", "velocity_24h", "distance_from_home_km") if c in df.columns]
    else:
        out_cols = list(df.select_dtypes(include=[np.number]).columns)

    df["is_outlier"] = _flag_iqr_outliers(df, out_cols).astype(bool)
    outliers_flagged = int(df["is_outlier"].sum())
    steps_log.append(
        {
            "step": "IQR Outlier Detection",
            "status": "completed",
            "detail": f"Flagged {outliers_flagged} IQR outlier row(s) with is_outlier=True.",
        }
    )

    features_engineered: List[str] = []
    if dataset_type == "retail_transactions":
        if {"unit_price", "quantity"}.issubset(df.columns):
            df["gross_amount"] = (df["unit_price"] * df["quantity"]).round(2)
            features_engineered.append("gross_amount")
        if {"revenue", "profit"}.issubset(df.columns):
            df["profit_margin_pct"] = np.where(
                df["revenue"] > 0, (df["profit"] / df["revenue"]) * 100.0, 0.0
            ).round(2)
            features_engineered.append("profit_margin_pct")
        if "order_date" in df.columns:
            dt = pd.to_datetime(df["order_date"])
            df["order_year"] = dt.dt.year
            df["order_month"] = dt.dt.month
            df["day_of_week"] = dt.dt.dayofweek
            df["is_weekend"] = dt.dt.dayofweek >= 5
            features_engineered.extend(["order_year", "order_month", "day_of_week", "is_weekend"])
    elif dataset_type == "customer_churn":
        if {"total_charges", "tenure_months"}.issubset(df.columns):
            df["avg_monthly_spend"] = (
                df["total_charges"] / np.maximum(df["tenure_months"], 1)
            ).round(2)
            features_engineered.append("avg_monthly_spend")
        if {"support_tickets", "tenure_months"}.issubset(df.columns):
            df["tickets_per_year"] = (
                df["support_tickets"] / np.maximum(df["tenure_months"] / 12.0, 0.25)
            ).round(2)
            features_engineered.append("tickets_per_year")
        if {"login_frequency_30d", "payment_delay_days"}.issubset(df.columns):
            df["engagement_health_index"] = (
                df["login_frequency_30d"] * 2.0 - df["payment_delay_days"] * 1.5
            ).round(2)
            features_engineered.append("engagement_health_index")
    elif dataset_type == "anomaly_transactions":
        if {"amount", "quantity"}.issubset(df.columns):
            df["amount_per_unit"] = (df["amount"] / np.maximum(df["quantity"], 1)).round(2)
            features_engineered.append("amount_per_unit")
        if "hour_of_day" in df.columns:
            df["is_night_transaction"] = df["hour_of_day"].isin([0, 1, 2, 3, 4, 23])
            features_engineered.append("is_night_transaction")
        if "amount" in df.columns:
            df["log_amount"] = np.log1p(np.maximum(df["amount"], 0.0)).round(4)
            features_engineered.append("log_amount")

    steps_log.append(
        {
            "step": "Feature Engineering",
            "status": "completed",
            "detail": f"Created {len(features_engineered)} engineered column(s).",
        }
    )

    df = df.reset_index(drop=True)
    quality_after = evaluate_data_quality(df, dataset_type=dataset_type)
    duration_ms = round((time.perf_counter() - started) * 1000.0, 2)

    return df, {
        "rows_in": rows_in,
        "rows_out": int(len(df)),
        "duplicates_removed": duplicates_removed,
        "missing_imputed": missing_imputed,
        "outliers_flagged": outliers_flagged,
        "features_engineered": features_engineered,
        "quality_before": quality_before,
        "quality_after": quality_after,
        "quality_score_before": quality_before["overall_score"],
        "quality_score_after": quality_after["overall_score"],
        "duration_ms": duration_ms,
        "steps_log": steps_log,
    }
