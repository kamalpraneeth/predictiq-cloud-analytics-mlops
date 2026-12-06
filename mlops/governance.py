"""Advanced MLOps governance: feature versioning, SHA-256 integrity, promotion gates, model cards & skew."""

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import pandas as pd
from sqlalchemy.orm import Session

from app.models.dataset import Dataset
from app.models.ml_run import MLModelRun
from app.models.mlops_governance import FeatureSetVersion, ModelAlert


def compute_file_sha256(path: Path) -> Optional[str]:
    if not path or not path.exists() or not path.is_file():
        return None
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def verify_artifact_integrity(
    path: Optional[str], expected_sha256: Optional[str]
) -> Dict[str, Any]:
    if not path:
        return {"verified": False, "reason": "No artifact_path recorded", "actual_sha256": None}
    p = Path(path)
    if not p.exists():
        return {"verified": False, "reason": f"Artifact file missing at {path}", "actual_sha256": None}
    actual = compute_file_sha256(p)
    if not expected_sha256:
        return {
            "verified": True,
            "reason": "Legacy artifact present (checksum backfilled on demand)",
            "actual_sha256": actual,
            "expected_sha256": None,
        }
    matched = actual == expected_sha256
    return {
        "verified": matched,
        "reason": "SHA-256 checksum matches registered digest." if matched else "CRITICAL: Artifact SHA-256 mismatch (possible corruption or tampering).",
        "actual_sha256": actual,
        "expected_sha256": expected_sha256,
    }


def compute_training_schema_stats(df: pd.DataFrame, feature_cols: List[str]) -> Dict[str, Any]:
    """Capture training-time feature schema and distribution stats for training-serving consistency checks."""
    schema: Dict[str, Any] = {
        "feature_columns": list(feature_cols),
        "numeric_stats": {},
        "categorical_values": {},
        "row_count": int(len(df)),
    }
    for col in feature_cols:
        if col not in df.columns:
            continue
        series = df[col]
        if pd.api.types.is_numeric_dtype(series) and not pd.api.types.is_bool_dtype(series):
            clean = pd.to_numeric(series, errors="coerce").dropna()
            if len(clean) > 0:
                schema["numeric_stats"][col] = {
                    "mean": round(float(clean.mean()), 4),
                    "std": round(float(clean.std(ddof=0)) or 1.0, 4),
                    "min": round(float(clean.min()), 4),
                    "max": round(float(clean.max()), 4),
                    "p05": round(float(np.percentile(clean, 5)), 4),
                    "p95": round(float(np.percentile(clean, 95)), 4),
                }
        else:
            uniques = sorted({str(v) for v in series.dropna().unique().tolist()})[:50]
            schema["categorical_values"][col] = uniques
    return schema


def register_feature_set_version(
    db: Session,
    *,
    task_type: str,
    features: List[str],
    transformations: Dict[str, Any],
    stats: Dict[str, Any],
    dataset_id: Optional[int] = None,
    organization_id: Optional[int] = None,
) -> FeatureSetVersion:
    canonical = json.dumps(
        {"task_type": task_type, "features": list(features), "transformations": transformations},
        sort_keys=True,
    )
    schema_hash = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
    existing = (
        db.query(FeatureSetVersion)
        .filter(
            FeatureSetVersion.task_type == task_type,
            FeatureSetVersion.schema_hash == schema_hash,
        )
        .order_by(FeatureSetVersion.id.desc())
        .first()
    )
    if existing:
        existing.stats_json = stats
        db.add(existing)
        db.commit()
        db.refresh(existing)
        return existing

    prior_count = (
        db.query(FeatureSetVersion).filter(FeatureSetVersion.task_type == task_type).count()
    )
    fsv = FeatureSetVersion(
        organization_id=organization_id,
        task_type=task_type,
        version=f"fsv{prior_count + 1}",
        schema_hash=schema_hash,
        features_json=list(features),
        transformations_json=transformations,
        stats_json=stats,
        dataset_id=dataset_id,
    )
    db.add(fsv)
    db.commit()
    db.refresh(fsv)
    return fsv


def validate_serving_consistency(
    training_schema: Optional[Dict[str, Any]], serving_df: pd.DataFrame
) -> Dict[str, Any]:
    """Validate serving input DataFrame against recorded training feature schema & ranges."""
    if not training_schema:
        return {"checked": False, "skew_detected": False, "warnings": [], "missing_columns": []}

    expected_cols = training_schema.get("feature_columns", [])
    missing_cols = [c for c in expected_cols if c not in serving_df.columns]
    warnings: List[str] = []
    if missing_cols:
        warnings.append(f"Missing required serving columns: {missing_cols}")

    numeric_stats = training_schema.get("numeric_stats", {})
    for col, st in numeric_stats.items():
        if col not in serving_df.columns:
            continue
        vals = pd.to_numeric(serving_df[col], errors="coerce").dropna().to_numpy(dtype=float)
        if len(vals) == 0:
            warnings.append(f"Feature '{col}' contains only nulls in serving payload.")
            continue
        mean, std = float(st["mean"]), max(float(st["std"]), 1e-6)
        max_z = float(np.max(np.abs((vals - mean) / std)))
        if max_z > 5.0:
            warnings.append(
                f"Feature '{col}' extreme range skew (max |z|={max_z:.2f} vs train mean={mean}, std={std})."
            )

    cat_vals = training_schema.get("categorical_values", {})
    for col, allowed in cat_vals.items():
        if col not in serving_df.columns or not allowed:
            continue
        seen = {str(v) for v in serving_df[col].dropna().unique().tolist()}
        unseen = sorted(seen - set(allowed))
        if unseen:
            warnings.append(f"Unseen category value(s) in '{col}': {unseen}")

    return {
        "checked": True,
        "skew_detected": bool(missing_cols or warnings),
        "missing_columns": missing_cols,
        "warnings": warnings,
        "checked_features": len(expected_cols),
    }


def evaluate_promotion_gate(
    task_type: str,
    candidate_run: Dict[str, Any],
    all_runs: List[Dict[str, Any]],
) -> Tuple[bool, Dict[str, Any]]:
    """Enforce automated evaluation & baseline comparison rules before model promotion."""
    metrics = candidate_run.get("metrics") or {}
    algo = str(candidate_run.get("algorithm") or "")
    checks: List[Dict[str, Any]] = []

    if task_type == "sales_forecasting":
        val_rmse = float(metrics.get("val_rmse", candidate_run.get("val_metric_value", 1e12)))
        naive = next((r for r in all_runs if r.get("algorithm") == "SeasonalNaive"), None)
        naive_rmse = (
            float((naive.get("metrics") or {}).get("val_rmse", naive.get("val_metric_value", 1e12)))
            if naive
            else None
        )
        if algo == "SeasonalNaive":
            checks.append({"rule": "baseline_reference", "passed": True, "detail": "SeasonalNaive baseline model."})
        elif naive_rmse is not None:
            beats_naive = val_rmse <= naive_rmse
            pct_gain = round(((naive_rmse - val_rmse) / max(naive_rmse, 1e-6)) * 100.0, 2)
            checks.append(
                {
                    "rule": "beats_seasonal_naive_baseline",
                    "passed": beats_naive,
                    "detail": f"val_rmse={val_rmse:.2f} vs SeasonalNaive val_rmse={naive_rmse:.2f} ({pct_gain:+.2f}% improvement)",
                }
            )
        wf_rmse = metrics.get("walk_forward_rmse")
        checks.append(
            {
                "rule": "chronological_walk_forward_evaluated",
                "passed": wf_rmse is not None and float(wf_rmse) > 0,
                "detail": f"walk_forward_rmse={wf_rmse}",
            }
        )
    elif task_type == "churn_prediction":
        val_auc = float(metrics.get("val_roc_auc", candidate_run.get("val_metric_value", 0.0)))
        checks.append(
            {
                "rule": "min_val_roc_auc_0.65",
                "passed": val_auc >= 0.65,
                "detail": f"val_roc_auc={val_auc:.4f} (threshold >= 0.65)",
            }
        )
        pr_auc = float(metrics.get("pr_auc", 0.0))
        checks.append(
            {
                "rule": "positive_pr_auc",
                "passed": pr_auc > 0.15,
                "detail": f"pr_auc={pr_auc:.4f} (threshold > 0.15)",
            }
        )
    elif task_type == "customer_segmentation":
        sil = float(metrics.get("silhouette_score", -1.0))
        checks.append(
            {
                "rule": "min_silhouette_0.10",
                "passed": sil >= 0.10,
                "detail": f"silhouette_score={sil:.4f} (threshold >= 0.10)",
            }
        )
    elif task_type == "anomaly_detection":
        rate = float(metrics.get("anomaly_rate_pct", 0.0))
        checks.append(
            {
                "rule": "bounded_anomaly_rate",
                "passed": 0.0 < rate <= 30.0,
                "detail": f"anomaly_rate_pct={rate:.2f}% (expected 0-30%)",
            }
        )

    passed = all(c["passed"] for c in checks) if checks else True
    return passed, {
        "passed": passed,
        "evaluated_at": datetime.now(timezone.utc).isoformat(),
        "checks": checks,
    }


def build_model_card(
    *,
    task_type: str,
    algorithm: str,
    model_version: str,
    dataset: Optional[Dataset],
    feature_set_version: Optional[str],
    hyperparameters: Dict[str, Any],
    metrics: Dict[str, Any],
    promotion_gate: Dict[str, Any],
    feature_importance: Optional[Dict[str, Any]],
    artifact_sha256: Optional[str],
    hpo_summary: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Generate a structured enterprise Model Card aligned with MLOps governance best practices."""
    intended_use_map = {
        "churn_prediction": "Predict customer subscription churn probability with SHAP feature attributions for proactive retention outreach.",
        "sales_forecasting": "Generate leakage-free multi-horizon revenue forecasts with uncertainty bands for demand and financial planning.",
        "customer_segmentation": "Segment transacting accounts using log-transformed RFM behavioral clustering for targeted lifecycle campaigns.",
        "anomaly_detection": "Flag statistically unusual transaction telemetry for human analyst investigation (not autonomous fraud confirmation).",
    }
    top_drivers = (feature_importance or {}).get("features", [])[:5]
    return {
        "schema_version": "1.0",
        "model_details": {
            "name": f"PredictIQ-{task_type}-{algorithm}",
            "task_type": task_type,
            "algorithm": algorithm,
            "version": model_version,
            "artifact_sha256": artifact_sha256,
            "feature_set_version": feature_set_version,
            "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        },
        "intended_use": {
            "primary_use": intended_use_map.get(task_type, "Enterprise predictive analytics."),
            "out_of_scope": "Autonomous punitive decisions without human-in-the-loop review.",
        },
        "data_lineage": {
            "dataset_id": dataset.id if dataset else None,
            "dataset_name": dataset.name if dataset else None,
            "dataset_version": dataset.version if dataset else None,
            "content_hash": dataset.content_hash if dataset else None,
            "is_synthetic": bool(dataset.is_synthetic) if dataset else False,
            "row_count": dataset.row_count if dataset else None,
            "quality_score": dataset.quality_score if dataset else None,
        },
        "training_and_hpo": {
            "hyperparameters": hyperparameters,
            "hpo_summary": hpo_summary or {"mode": "deterministic_cv"},
        },
        "evaluation_metrics": metrics,
        "promotion_gate": promotion_gate,
        "explainability": {
            "method": (feature_importance or {}).get("shap_method", "unavailable"),
            "top_drivers": top_drivers,
        },
        "uncertainty_and_limitations": {
            "note": (
                "Synthetic demonstration datasets are strictly separated from real public/enterprise datasets. "
                "Multi-step forecast intervals are approximate and should be recalibrated as new actuals arrive."
            )
        },
    }


def create_model_alert(
    db: Session,
    *,
    task_type: str,
    alert_type: str,
    severity: str,
    title: str,
    message: str,
    organization_id: Optional[int] = None,
    model_run_id: Optional[int] = None,
    monitoring_report_id: Optional[int] = None,
    metrics: Optional[Dict[str, Any]] = None,
) -> ModelAlert:
    alert = ModelAlert(
        organization_id=organization_id,
        task_type=task_type,
        model_run_id=model_run_id,
        monitoring_report_id=monitoring_report_id,
        alert_type=alert_type,
        severity=severity,
        title=title[:255],
        message=message,
        metrics_json=metrics,
        status="open",
    )
    db.add(alert)
    db.commit()
    db.refresh(alert)
    return alert


def build_model_lineage(db: Session, run: MLModelRun) -> Dict[str, Any]:
    ds = db.query(Dataset).filter(Dataset.id == run.dataset_id).first() if run.dataset_id else None
    fsv = (
        db.query(FeatureSetVersion)
        .filter(
            FeatureSetVersion.task_type == run.task_type,
            FeatureSetVersion.version == run.feature_set_version,
        )
        .order_by(FeatureSetVersion.id.desc())
        .first()
        if run.feature_set_version
        else None
    )
    integrity = verify_artifact_integrity(run.artifact_path, run.artifact_sha256)
    return {
        "model_run_id": run.id,
        "job_id": run.job_id,
        "task_type": run.task_type,
        "algorithm": run.algorithm,
        "model_version": run.model_version,
        "lifecycle_stage": run.lifecycle_stage,
        "is_champion": run.is_champion,
        "rolled_back_from_id": run.rolled_back_from_id,
        "mlflow_run_id": run.mlflow_run_id,
        "mlflow_experiment_id": run.mlflow_experiment_id,
        "dataset": {
            "id": ds.id,
            "name": ds.name,
            "version": ds.version,
            "parent_dataset_id": ds.parent_dataset_id,
            "content_hash": ds.content_hash,
            "is_synthetic": ds.is_synthetic,
        }
        if ds
        else None,
        "feature_set": {
            "version": fsv.version,
            "schema_hash": fsv.schema_hash,
            "features": fsv.features_json,
            "transformations": fsv.transformations_json,
        }
        if fsv
        else {"version": run.feature_set_version},
        "artifact_integrity": integrity,
        "artifact_storage_key": run.artifact_storage_key,
        "promotion_gate": run.promotion_gate_json,
    }
