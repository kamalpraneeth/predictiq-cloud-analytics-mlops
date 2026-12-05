"""Pandera schema validation and quantitative data quality scoring."""

from typing import Any, Dict, List

import numpy as np
import pandas as pd

QUALITY_FORMULA_DOC = (
    "Data Quality Score (0-100) = 0.35 * Completeness + 0.20 * Uniqueness + "
    "0.30 * Validity + 0.15 * Consistency; Outlier Rate reported separately."
)


def _normalize_aliases(df: pd.DataFrame) -> pd.DataFrame:
    out = df.copy()
    out.columns = [str(c).strip().lower().replace(" ", "_") for c in out.columns]
    if "transaction_id" in out.columns and "order_id" not in out.columns:
        out["order_id"] = out["transaction_id"]
    if "product_name" in out.columns and "product" not in out.columns:
        out["product"] = out["product_name"]
    return out


def _build_schema(dataset_type: str) -> Any:
    import pandera as pa

    if dataset_type == "retail_transactions":
        return pa.DataFrameSchema(
            {
                "order_id": pa.Column(object, nullable=False),
                "order_date": pa.Column(object, nullable=False),
                "customer_id": pa.Column(object, nullable=False),
                "product": pa.Column(object, nullable=False),
                "quantity": pa.Column(float, checks=pa.Check.ge(0), coerce=True, nullable=True),
                "unit_price": pa.Column(float, checks=pa.Check.ge(0), coerce=True, nullable=True),
                "revenue": pa.Column(float, checks=pa.Check.ge(0), coerce=True, nullable=True),
            },
            coerce=False,
            strict=False,
        )
    if dataset_type == "customer_churn":
        return pa.DataFrameSchema(
            {
                "customer_id": pa.Column(object, nullable=False),
                "tenure_months": pa.Column(float, checks=pa.Check.ge(0), coerce=True, nullable=True),
                "monthly_charges": pa.Column(float, checks=pa.Check.ge(0), coerce=True, nullable=True),
                "churned": pa.Column(int, checks=pa.Check.isin([0, 1]), coerce=True, nullable=True),
            },
            coerce=False,
            strict=False,
        )
    if dataset_type == "anomaly_transactions":
        return pa.DataFrameSchema(
            {
                "transaction_id": pa.Column(object, nullable=False),
                "amount": pa.Column(float, checks=pa.Check.ge(0), coerce=True, nullable=True),
                "quantity": pa.Column(float, checks=pa.Check.ge(0), coerce=True, nullable=True),
            },
            coerce=False,
            strict=False,
        )
    return None


def count_iqr_outlier_rows(df: pd.DataFrame) -> int:
    numeric_cols = [
        col
        for col in df.select_dtypes(include=[np.number]).columns
        if not col.startswith("is_") and col not in ("churned", "ground_truth_anomaly")
    ]
    if not numeric_cols or df.empty:
        return 0

    outlier_mask = pd.Series(False, index=df.index)
    for col in numeric_cols:
        series = df[col].dropna()
        if len(series) < 8:
            continue
        q1 = float(series.quantile(0.25))
        q3 = float(series.quantile(0.75))
        iqr = q3 - q1
        if iqr <= 0:
            continue
        lower, upper = q1 - 1.5 * iqr, q3 + 1.5 * iqr
        outlier_mask = outlier_mask | ((df[col] < lower) | (df[col] > upper)).fillna(False)
    return int(outlier_mask.sum())


def evaluate_data_quality(raw_df: pd.DataFrame, dataset_type: str = "custom") -> Dict[str, Any]:
    df = _normalize_aliases(raw_df)
    total_rows = max(int(len(df)), 1)
    total_cols = max(int(len(df.columns)), 1)
    total_cells = total_rows * total_cols

    missing_cells = int(df.isna().sum().sum()) if not df.empty else 0
    missing_pct = round((missing_cells / total_cells) * 100.0, 2)
    completeness_score = round(max(0.0, 100.0 * (1.0 - missing_cells / total_cells)), 2)

    duplicate_rows = int(df.duplicated().sum()) if not df.empty else 0
    duplicate_pct = round((duplicate_rows / total_rows) * 100.0, 2)
    uniqueness_score = round(max(0.0, 100.0 * (1.0 - duplicate_rows / total_rows)), 2)

    schema_errors: List[str] = []
    type_issues: List[str] = []
    invalid_row_count = 0

    schema = _build_schema(dataset_type)
    if schema is not None and not df.empty:
        missing_req = [c for c in schema.columns.keys() if c not in df.columns]
        if missing_req:
            schema_errors.append(f"Missing expected columns: {', '.join(missing_req)}")
            invalid_row_count = total_rows
        else:
            try:
                schema.validate(df, lazy=True)
            except Exception as exc:
                fc = getattr(exc, "failure_cases", None)
                if fc is None:
                    raise
                invalid_row_count = min(
                    total_rows,
                    int(fc["index"].nunique()) if "index" in fc.columns else len(fc),
                )
                for _, row in fc.head(10).iterrows():
                    schema_errors.append(
                        f"Column '{row.get('column')}' failed check '{row.get('check')}'"
                    )

    for col in df.columns:
        if df[col].dtype == object:
            non_null = df[col].dropna().astype(str)
            if len(non_null) > 0:
                coerced = pd.to_numeric(non_null, errors="coerce")
                ratio = float(coerced.notna().mean())
                if 0.4 <= ratio < 0.99:
                    type_issues.append(
                        f"Column '{col}' contains mixed numeric/string entries ({ratio:.0%} numeric)."
                    )

    validity_score = round(
        max(0.0, 100.0 * (1.0 - invalid_row_count / total_rows) - len(type_issues) * 2.5),
        2,
    )

    outlier_count = count_iqr_outlier_rows(df)
    outlier_pct = round((outlier_count / total_rows) * 100.0, 2)
    consistency_score = round(max(0.0, 100.0 * (1.0 - outlier_count / total_rows)), 2)

    overall_score = round(
        0.35 * completeness_score
        + 0.20 * uniqueness_score
        + 0.30 * validity_score
        + 0.15 * consistency_score,
        2,
    )

    column_stats = [
        {
            "column": str(col),
            "dtype": str(df[col].dtype),
            "missing_count": int(df[col].isna().sum()),
            "missing_pct": round((int(df[col].isna().sum()) / total_rows) * 100.0, 2),
            "unique_count": int(df[col].nunique(dropna=True)),
        }
        for col in df.columns
    ]

    return {
        "overall_score": overall_score,
        "completeness_score": completeness_score,
        "uniqueness_score": uniqueness_score,
        "validity_score": validity_score,
        "consistency_score": consistency_score,
        "missing_cells": missing_cells,
        "missing_pct": missing_pct,
        "duplicate_rows": duplicate_rows,
        "duplicate_pct": duplicate_pct,
        "outlier_count": outlier_count,
        "outlier_pct": outlier_pct,
        "type_issues": type_issues,
        "schema_errors": schema_errors,
        "column_stats": column_stats,
        "formula_notes": QUALITY_FORMULA_DOC,
    }
