"""Evidently AI + PSI/KS/Wasserstein data drift, prediction drift, and degradation checks."""

import os
from pathlib import Path
from typing import Any, Dict, Optional

import numpy as np
import pandas as pd


def compute_psi(reference: np.ndarray, current: np.ndarray, bins: int = 10) -> float:
    """Compute Population Stability Index (PSI) between two numeric distributions."""
    ref = reference[~np.isnan(reference)]
    cur = current[~np.isnan(current)]
    if len(ref) < 5 or len(cur) < 5 or np.std(ref) == 0:
        return 0.0
    quantiles = np.linspace(0, 100, bins + 1)
    edges = np.unique(np.percentile(ref, quantiles))
    if len(edges) < 3:
        return 0.0
    edges[0] = -np.inf
    edges[-1] = np.inf
    ref_counts = np.histogram(ref, bins=edges)[0] / len(ref)
    cur_counts = np.histogram(cur, bins=edges)[0] / len(cur)
    ref_counts = np.clip(ref_counts, 1e-4, 1.0)
    cur_counts = np.clip(cur_counts, 1e-4, 1.0)
    psi = np.sum((cur_counts - ref_counts) * np.log(cur_counts / ref_counts))
    return round(float(psi), 4)


def run_evidently_drift_check(
    reference_df: pd.DataFrame,
    current_df: pd.DataFrame,
    *,
    drift_threshold: float = 0.30,
    psi_threshold: float = 0.20,
    html_output_path: Optional[Path] = None,
    prediction_col: Optional[str] = None,
    performance_summary: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Evaluate feature drift (Evidently + KS + PSI + Wasserstein), prediction drift & performance."""
    shared_cols = [
        c
        for c in reference_df.columns
        if c in current_df.columns and c not in ("id", "dataset_id", "is_synthetic", "is_outlier")
    ]
    ref_clean = reference_df[shared_cols].copy()
    cur_clean = current_df[shared_cols].copy()

    # Disable Evidently telemetry before lazy import; run Evidently 0.6.x DataDriftPreset
    os.environ.setdefault("DO_NOT_TRACK", "1")
    from evidently.metric_preset import DataDriftPreset
    from evidently.report import Report
    from scipy.stats import ks_2samp, wasserstein_distance

    evidently_report = Report(metrics=[DataDriftPreset()])
    evidently_report.run(reference_data=ref_clean, current_data=cur_clean)
    if html_output_path is not None:
        html_output_path.parent.mkdir(parents=True, exist_ok=True)
        evidently_report.save_html(str(html_output_path))

    raw_dict = evidently_report.as_dict()
    evidently_cols: Dict[str, Dict[str, Any]] = {}
    for metric_entry in raw_dict.get("metrics", []):
        res = metric_entry.get("result", {})
        if "drift_by_columns" in res:
            evidently_cols = res["drift_by_columns"]
            break

    feature_drift: Dict[str, Dict[str, Any]] = {}
    psi_values = []
    drifted_count = 0

    for col in shared_cols:
        ev_col = evidently_cols.get(col, {})
        is_num = pd.api.types.is_numeric_dtype(ref_clean[col])
        psi_val = 0.0
        w_dist = 0.0
        ks_pval = 1.0

        if is_num:
            r_arr = pd.to_numeric(ref_clean[col], errors="coerce").dropna().to_numpy(dtype=float)
            c_arr = pd.to_numeric(cur_clean[col], errors="coerce").dropna().to_numpy(dtype=float)
            if len(r_arr) >= 5 and len(c_arr) >= 5:
                psi_val = compute_psi(r_arr, c_arr)
                w_dist = round(float(wasserstein_distance(r_arr, c_arr)), 4)
                ks_stat, ks_p = ks_2samp(r_arr, c_arr)
                ks_pval = round(float(ks_p), 5)

        psi_values.append(psi_val)
        ev_detected = bool(ev_col.get("drift_detected", False))
        drift_detected = ev_detected or (psi_val >= psi_threshold)
        if drift_detected:
            drifted_count += 1

        feature_drift[col] = {
            "drift_detected": drift_detected,
            "stattest_name": ev_col.get("stattest_name", "KS + PSI"),
            "drift_score": round(float(ev_col.get("drift_score", ks_pval)), 5),
            "psi": psi_val,
            "wasserstein": w_dist,
            "threshold": float(ev_col.get("stattest_threshold", 0.05)),
        }

    total_features = max(len(shared_cols), 1)
    drift_share = round(drifted_count / total_features, 4)
    avg_psi = round(float(np.mean(psi_values)) if psi_values else 0.0, 4)
    dataset_drift_detected = drift_share >= drift_threshold

    # Prediction drift (explicitly separated from input feature drift)
    prediction_drift: Dict[str, Any] = {"evaluated": False}
    if prediction_col and prediction_col in ref_clean.columns and prediction_col in cur_clean.columns:
        r_pred = pd.to_numeric(ref_clean[prediction_col], errors="coerce").dropna().to_numpy(dtype=float)
        c_pred = pd.to_numeric(cur_clean[prediction_col], errors="coerce").dropna().to_numpy(dtype=float)
        if len(r_pred) >= 5 and len(c_pred) >= 5:
            pred_psi = compute_psi(r_pred, c_pred)
            _, pred_p = ks_2samp(r_pred, c_pred)
            prediction_drift = {
                "evaluated": True,
                "target": prediction_col,
                "ref_mean": round(float(np.mean(r_pred)), 4),
                "cur_mean": round(float(np.mean(c_pred)), 4),
                "psi": pred_psi,
                "ks_pvalue": round(float(pred_p), 5),
                "drift_detected": bool(pred_psi >= psi_threshold or pred_p < 0.05),
            }

    perf_degraded = bool((performance_summary or {}).get("degraded", False))
    retraining_recommended = dataset_drift_detected or perf_degraded

    reasons = []
    if dataset_drift_detected:
        reasons.append(
            f"Data drift share {drift_share:.1%} meets/exceeds threshold {drift_threshold:.0%} ({drifted_count}/{total_features} features drifted, avg PSI={avg_psi})."
        )
    else:
        reasons.append(
            f"Data drift share {drift_share:.1%} is below threshold {drift_threshold:.0%} ({drifted_count}/{total_features} features drifted, avg PSI={avg_psi})."
        )
    if prediction_drift.get("evaluated"):
        reasons.append(
            f"Prediction drift ({prediction_col}): {'DETECTED' if prediction_drift.get('drift_detected') else 'stable'} (PSI={prediction_drift.get('psi')})."
        )
    if performance_summary:
        reasons.append(
            f"Performance check: {performance_summary.get('note', 'Evaluated against ground truth')}."
        )

    return {
        "reference_rows": int(len(ref_clean)),
        "current_rows": int(len(cur_clean)),
        "dataset_drift_detected": dataset_drift_detected,
        "drifted_features_count": drifted_count,
        "total_features_count": total_features,
        "drift_share": drift_share,
        "drift_threshold": drift_threshold,
        "avg_psi": avg_psi,
        "retraining_recommended": retraining_recommended,
        "recommendation_reason": " ".join(reasons),
        "feature_drift": feature_drift,
        "prediction_drift": prediction_drift,
        "performance_summary": performance_summary or {
            "evaluated": False,
            "note": "Ground-truth outcome labels unavailable for live window.",
        },
    }
