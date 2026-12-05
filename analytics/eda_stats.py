"""Statistical Exploratory Data Analysis (EDA) helpers using NumPy, Pandas, and SciPy."""

from typing import Any, Dict, List

import numpy as np
import pandas as pd


def compute_statistical_eda(df: pd.DataFrame, target_col: str | None = None) -> Dict[str, Any]:
    """Compute descriptive statistics, skewness, correlation matrix, and hypothesis tests."""
    from scipy import stats

    if df.empty:
        return {"numeric_summary": [], "correlations": [], "group_tests": []}

    numeric_cols = [
        c
        for c in df.select_dtypes(include=[np.number]).columns
        if not c.startswith("is_")
    ]

    summary: List[Dict[str, Any]] = []
    for col in numeric_cols[:12]:
        s = df[col].dropna()
        if s.empty:
            continue
        summary.append(
            {
                "column": col,
                "count": int(len(s)),
                "mean": round(float(s.mean()), 3),
                "std": round(float(s.std(ddof=1)), 3) if len(s) > 1 else 0.0,
                "median": round(float(s.median()), 3),
                "p25": round(float(s.quantile(0.25)), 3),
                "p75": round(float(s.quantile(0.75)), 3),
                "skewness": round(float(stats.skew(s)), 3) if len(s) > 2 else 0.0,
            }
        )

    correlations: List[Dict[str, Any]] = []
    if target_col and target_col in numeric_cols:
        for col in numeric_cols:
            if col == target_col:
                continue
            pair = df[[col, target_col]].dropna()
            if len(pair) > 5 and pair[col].std() > 0 and pair[target_col].std() > 0:
                r_val, p_val = stats.pearsonr(pair[col], pair[target_col])
                correlations.append(
                    {
                        "feature": col,
                        "pearson_r": round(float(r_val), 4),
                        "p_value": round(float(p_val), 6),
                    }
                )
        correlations.sort(key=lambda x: abs(x["pearson_r"]), reverse=True)

    group_tests: List[Dict[str, Any]] = []
    if target_col and target_col in df.columns and df[target_col].nunique() == 2:
        g0 = df[df[target_col] == 0]
        g1 = df[df[target_col] == 1]
        for col in numeric_cols[:6]:
            if col == target_col:
                continue
            s0, s1 = g0[col].dropna(), g1[col].dropna()
            if len(s0) > 5 and len(s1) > 5:
                stat, p_val = stats.mannwhitneyu(s0, s1, alternative="two-sided")
                group_tests.append(
                    {
                        "feature": col,
                        "mean_class_0": round(float(s0.mean()), 3),
                        "mean_class_1": round(float(s1.mean()), 3),
                        "mann_whitney_u": round(float(stat), 2),
                        "p_value": round(float(p_val), 6),
                        "significant_alpha_05": bool(p_val < 0.05),
                    }
                )

    return {
        "numeric_summary": summary,
        "correlations": correlations,
        "group_tests": group_tests,
    }
