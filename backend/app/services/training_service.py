"""ML training jobs, HPO, MLflow logging, feature versioning, promotion gates, SHA-256 integrity, and inference."""

from __future__ import annotations

import gc
import math
import os
import threading
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import TYPE_CHECKING, Any, Dict, List, Optional, Tuple

from sqlalchemy.orm import Session

if TYPE_CHECKING:
    import pandas as pd

from app.core.config import get_settings
from app.core.database import SessionLocal
from app.core.exceptions import ModelNotReadyError, NotFoundError, ValidationError
from app.core.metrics import INFERENCE_LATENCY, PREDICTION_COUNT, TRAINING_DURATION
from app.core.storage import build_tenant_storage_key, get_storage_adapter
from app.models.analytics_record import AnomalyTransaction, CustomerChurnRecord
from app.models.dataset import Dataset
from app.models.ml_run import MLModelRun
from app.models.mlops_governance import InferenceLog
from app.models.prediction import PredictionResult
from app.models.user import User
from app.models.warehouse import DimCustomer
from app.services.activity_service import record_activity
from app.services.analytics_service import invalidate_analytics_cache
from app.services.dataset_service import load_dataset_dataframe
from app.services.tenant_scope import (
    filter_org_scoped_query,
    org_has_cleaned_private_datasets,
    strip_tenant_key_prefix,
)

TASK_TO_DATASET_TYPE = {
    "sales_forecasting": "retail_transactions",
    "customer_segmentation": "retail_transactions",
    "churn_prediction": "customer_churn",
    "anomaly_detection": "anomaly_transactions",
}

REGISTRY_NAMES = {
    "sales_forecasting": "PredictIQ-Sales-Forecaster",
    "churn_prediction": "PredictIQ-Churn-Classifier",
    "customer_segmentation": "PredictIQ-RFM-Segmentation",
    "anomaly_detection": "PredictIQ-Anomaly-Detector",
}


def _resolve_dataset(
    db: Session,
    task_type: str,
    dataset_id: Optional[int],
    *,
    user: Optional[User] = None,
) -> Dataset:
    expected = TASK_TO_DATASET_TYPE[task_type]
    if dataset_id is not None:
        ds = db.query(Dataset).filter(Dataset.id == dataset_id).first()
        if not ds:
            raise NotFoundError(f"Dataset id={dataset_id} not found.")
        return ds
    if user is not None and user.organization_id is not None:
        # 1. Prefer the organization's own ETL-cleaned non-synthetic dataset
        org_cleaned = (
            db.query(Dataset)
            .filter(
                Dataset.organization_id == user.organization_id,
                Dataset.is_synthetic.is_(False),
                Dataset.dataset_type == expected,
                Dataset.status == "cleaned",
            )
            .order_by(Dataset.updated_at.desc())
            .first()
        )
        if org_cleaned:
            return org_cleaned
        # 2. Fall back to ETL-cleaned synthetic demo dataset before uncleaned uploads
        syn_cleaned = (
            db.query(Dataset)
            .filter(
                Dataset.dataset_type == expected,
                Dataset.is_synthetic.is_(True),
                Dataset.status == "cleaned",
            )
            .order_by(Dataset.updated_at.desc())
            .first()
        )
        if syn_cleaned:
            return syn_cleaned
        # 3. Last resort: any dataset owned by this org or synthetic (never another org)
        any_ds = (
            db.query(Dataset)
            .filter(
                Dataset.organization_id == user.organization_id,
                Dataset.is_synthetic.is_(False),
                Dataset.dataset_type == expected,
            )
            .order_by(Dataset.updated_at.desc())
            .first()
        ) or (
            db.query(Dataset)
            .filter(Dataset.dataset_type == expected, Dataset.is_synthetic.is_(True))
            .order_by(Dataset.updated_at.desc())
            .first()
        )
        if any_ds:
            return any_ds
        raise ValidationError(
            f"No dataset of type '{expected}' available for '{task_type}'. Load & clean data first."
        )
    ds = (
        db.query(Dataset)
        .filter(Dataset.dataset_type == expected, Dataset.status == "cleaned")
        .order_by(Dataset.updated_at.desc())
        .first()
    ) or (
        db.query(Dataset)
        .filter(Dataset.dataset_type == expected)
        .order_by(Dataset.updated_at.desc())
        .first()
    )
    if not ds:
        raise ValidationError(
            f"No dataset of type '{expected}' available for '{task_type}'. Load & clean data first."
        )
    return ds


def _has_existing_champion(
    db: Session, task_type: str, organization_id: Optional[int] = None
) -> bool:
    q = db.query(MLModelRun).filter(
        MLModelRun.task_type == task_type,
        MLModelRun.is_champion.is_(True),
        MLModelRun.status == "completed",
    )
    if organization_id is not None:
        q = q.filter(MLModelRun.organization_id == organization_id)
    else:
        q = q.filter(MLModelRun.organization_id.is_(None))
    return q.first() is not None


def _select_best_index(runs: List[Dict[str, Any]], primary_metric: str) -> int:
    """Select champion index strictly using validation metric when available to prevent test leakage."""
    lower_is_better = primary_metric in ("rmse", "mae", "mape", "wape")
    best_idx = 0
    best_val = runs[0].get("val_metric_value", runs[0]["primary_metric_value"])
    for idx, r in enumerate(runs[1:], start=1):
        val = r.get("val_metric_value", r["primary_metric_value"])
        if (lower_is_better and val < best_val) or (not lower_is_better and val > best_val):
            best_val = val
            best_idx = idx
    return best_idx


def _compute_feature_contract(task_type: str, df: pd.DataFrame) -> Tuple[List[str], Dict[str, Any], Dict[str, Any]]:
    from mlops.governance import compute_training_schema_stats

    if task_type == "churn_prediction":
        from ml_pipelines.churn import (
            CHURN_CATEGORICAL_FEATURES,
            CHURN_NUMERIC_FEATURES,
            _ensure_churn_features,
        )

        feat_df = _ensure_churn_features(df)
        cols = [c for c in (CHURN_NUMERIC_FEATURES + CHURN_CATEGORICAL_FEATURES) if c in feat_df.columns]
        transforms = {
            "numeric_imputer": "median",
            "numeric_scaler": "StandardScaler",
            "categorical_encoder": "OneHotEncoder(handle_unknown=ignore)",
            "derived_features": ["avg_monthly_spend", "tickets_per_year", "engagement_health_index"],
        }
        return cols, transforms, compute_training_schema_stats(feat_df, cols)
    if task_type == "sales_forecasting":
        from ml_pipelines.forecasting import FORECAST_FEATURES, build_forecast_features, prepare_sales_series

        feat_df = build_forecast_features(prepare_sales_series(df, freq="D")).dropna(subset=FORECAST_FEATURES)
        transforms = {
            "lags": [1, 2, 7, 14, 21],
            "rolling_windows": ["ema_7", "rolling_mean_7", "rolling_median_7", "rolling_std_7", "rolling_mean_30"],
            "cyclical_calendar": ["day_of_week_sin/cos", "day_of_month", "is_weekend", "is_month_end"],
            "target_modes_hpo": ["raw", "residual_ema7"],
        }
        return list(FORECAST_FEATURES), transforms, compute_training_schema_stats(feat_df, list(FORECAST_FEATURES))
    cols = [str(c) for c in df.columns if c not in ("id", "dataset_id", "is_synthetic")][:20]
    return cols, {"pipeline": task_type}, compute_training_schema_stats(df, cols)


def execute_training_sync(
    db: Session,
    *,
    task_type: str,
    dataset_id: Optional[int] = None,
    horizon_days: int = 30,
    n_clusters: Optional[int] = None,
    contamination: float = 0.05,
    high_risk_threshold: float = 0.65,
    medium_risk_threshold: float = 0.35,
    user: Optional[User] = None,
    existing_job_id: Optional[str] = None,
) -> List[MLModelRun]:
    from mlops.governance import (
        build_model_card,
        compute_file_sha256,
        evaluate_promotion_gate,
        register_feature_set_version,
    )

    t0 = time.perf_counter()
    settings = get_settings()
    dataset = _resolve_dataset(db, task_type, dataset_id, user=user)
    df, _ = load_dataset_dataframe(dataset, prefer_cleaned=True)
    job_id = existing_job_id or uuid.uuid4().hex[:12]
    artifact_dir = settings.data_dir_path / "models" / task_type / job_id

    org_id = user.organization_id if user else dataset.organization_id
    had_champion = _has_existing_champion(db, task_type, organization_id=org_id)
    feat_cols, feat_transforms, training_schema = _compute_feature_contract(task_type, df)
    fsv = register_feature_set_version(
        db,
        task_type=task_type,
        features=feat_cols,
        transformations=feat_transforms,
        stats=training_schema,
        dataset_id=dataset.id,
        organization_id=user.organization_id if user else dataset.organization_id,
    )

    if task_type == "sales_forecasting":
        from ml_pipelines.forecasting import train_and_evaluate_forecasting

        try:
            raw_runs, pred_bundle = train_and_evaluate_forecasting(
                df, artifact_dir=artifact_dir, horizon_days=horizon_days
            )
        except ValueError as exc:
            raise ValidationError(str(exc)) from exc
        pred_summary = {
            "champion_algorithm": pred_bundle["champion_algorithm"],
            "horizon_days": pred_bundle["horizon_days"],
            "total_predicted_revenue": pred_bundle["total_predicted_revenue"],
            "avg_daily_predicted": pred_bundle["avg_daily_predicted"],
            "empirical_interval_coverage_pct": pred_bundle["empirical_interval_coverage_pct"],
            "calibration_sample_days": pred_bundle["calibration_sample_days"],
            "interval_calibrated": pred_bundle["interval_calibrated"],
            "interval_is_approximate": pred_bundle["interval_is_approximate"],
            "calibration_status": pred_bundle["calibration_status"],
            "confidence_interval_method": pred_bundle["confidence_interval_method"],
        }
    elif task_type == "churn_prediction":
        from ml_pipelines.churn import train_and_evaluate_churn

        try:
            raw_runs, pred_bundle = train_and_evaluate_churn(
                df,
                artifact_dir=artifact_dir,
                high_risk_threshold=high_risk_threshold,
                medium_risk_threshold=medium_risk_threshold,
            )
        except ValueError as exc:
            raise ValidationError(str(exc)) from exc
        pred_summary = {
            "champion_algorithm": pred_bundle["champion_algorithm"],
            "total_customers": pred_bundle["total_customers"],
            "high_risk_count": pred_bundle["high_risk_count"],
            "medium_risk_count": pred_bundle["medium_risk_count"],
            "low_risk_count": pred_bundle["low_risk_count"],
            "avg_churn_probability": pred_bundle["avg_churn_probability"],
            "revenue_at_risk_monthly": pred_bundle["revenue_at_risk_monthly"],
        }
        score_map = {str(r["customer_id"]): r for r in pred_bundle.get("scored_records", [])}
        for rec in db.query(CustomerChurnRecord).filter(CustomerChurnRecord.dataset_id == dataset.id).all():
            raw_cid = strip_tenant_key_prefix(rec.customer_id)
            if raw_cid in score_map:
                s = score_map[raw_cid]
                rec.predicted_churn_prob = float(s["predicted_churn_prob"])
                rec.predicted_churn_label = int(s["predicted_churn_label"])
                rec.risk_tier = str(s["risk_tier"])
        dc_q = db.query(DimCustomer)
        if not dataset.is_synthetic and org_id is not None:
            dc_q = dc_q.filter(DimCustomer.customer_id.like(f"ORG{org_id}::%"))
        else:
            dc_q = dc_q.filter(DimCustomer.is_synthetic.is_(True))
        for dc in dc_q.all():
            raw_cid = strip_tenant_key_prefix(dc.customer_id)
            if raw_cid in score_map:
                dc.churn_risk_tier = str(score_map[raw_cid]["risk_tier"])
    elif task_type == "customer_segmentation":
        from ml_pipelines.segmentation import train_and_evaluate_segmentation

        try:
            single_run, pred_bundle = train_and_evaluate_segmentation(
                df, artifact_dir=artifact_dir, n_clusters=n_clusters
            )
        except ValueError as exc:
            raise ValidationError(str(exc)) from exc
        raw_runs = [single_run]
        pred_summary = {
            "total_customers": pred_bundle["total_customers"],
            "n_clusters": pred_bundle["n_clusters"],
            "silhouette_score": pred_bundle["silhouette_score"],
        }
        seg_map = {str(k): v for k, v in pred_bundle.get("customer_segment_map", {}).items()}
        dc_q = db.query(DimCustomer)
        if not dataset.is_synthetic and org_id is not None:
            dc_q = dc_q.filter(DimCustomer.customer_id.like(f"ORG{org_id}::%"))
        else:
            dc_q = dc_q.filter(DimCustomer.is_synthetic.is_(True))
        for dc in dc_q.all():
            raw_cid = strip_tenant_key_prefix(dc.customer_id)
            if raw_cid in seg_map:
                dc.rfm_segment = str(seg_map[raw_cid])
    elif task_type == "anomaly_detection":
        from ml_pipelines.anomaly import train_and_evaluate_anomalies

        try:
            single_run, pred_bundle = train_and_evaluate_anomalies(
                df, artifact_dir=artifact_dir, contamination=contamination
            )
        except ValueError as exc:
            raise ValidationError(str(exc)) from exc
        raw_runs = [single_run]
        pred_summary = pred_bundle["summary"]
        score_map = {str(r["transaction_id"]): r for r in pred_bundle.get("scored_records", [])}
        for rec in db.query(AnomalyTransaction).filter(AnomalyTransaction.dataset_id == dataset.id).all():
            raw_tid = strip_tenant_key_prefix(rec.transaction_id)
            if raw_tid in score_map:
                s = score_map[raw_tid]
                rec.anomaly_score = float(s["anomaly_score"])
                rec.is_anomaly = bool(s["is_anomaly"])
    else:
        raise ValidationError(f"Unsupported task_type: {task_type}")

    elapsed_sec = round(time.perf_counter() - t0, 3)
    TRAINING_DURATION.labels(task_type).observe(elapsed_sec)

    if existing_job_id:
        db.query(MLModelRun).filter(
            MLModelRun.job_id == existing_job_id, MLModelRun.status.in_(["queued", "running"])
        ).delete()

    best_idx = _select_best_index(raw_runs, raw_runs[0]["primary_metric_name"])
    saved_runs: List[MLModelRun] = []
    base_reg_name = REGISTRY_NAMES[task_type]
    reg_name = (
        f"{base_reg_name}-Org-{org_id}"
        if (not dataset.is_synthetic and org_id is not None)
        else base_reg_name
    )
    storage = get_storage_adapter()

    for idx, r in enumerate(raw_runs):
        from mlops.mlflow_tracker import log_model_run_to_mlflow, set_mlflow_champion_alias

        art_path = r.get("artifact_path")
        art_sha = compute_file_sha256(Path(art_path)) if art_path else None
        art_storage_key: Optional[str] = None
        if art_path and Path(art_path).exists() and storage.backend_name == "s3":
            key = build_tenant_storage_key(
                org_id,
                f"models/{task_type}",
                f"{job_id}_{Path(art_path).name}",
                is_synthetic=bool(dataset.is_synthetic),
            )
            storage.save_bytes(key, Path(art_path).read_bytes())
            art_storage_key = key

        gate_passed, gate_report = evaluate_promotion_gate(task_type, r, raw_runs)
        prelim_ver = f"v{idx + 1}"
        model_card = build_model_card(
            task_type=task_type,
            algorithm=r["algorithm"],
            model_version=prelim_ver,
            dataset=dataset,
            feature_set_version=fsv.version,
            hyperparameters=r["hyperparameters"],
            metrics=r["metrics"],
            promotion_gate=gate_report,
            feature_importance=r.get("feature_importance"),
            artifact_sha256=art_sha,
            hpo_summary=r.get("hpo_summary"),
        )

        mlflow_meta = log_model_run_to_mlflow(
            task_type=task_type,
            algorithm=r["algorithm"],
            hyperparameters=r["hyperparameters"],
            metrics=r["metrics"],
            artifact_path=art_path,
            dataset_id=dataset.id,
            dataset_version=dataset.version,
            training_duration_sec=elapsed_sec,
            registered_model_name=reg_name,
            feature_set_version=fsv.version,
            artifact_sha256=art_sha,
            model_card=model_card,
        )
        final_ver = mlflow_meta.get("model_version") or prelim_ver
        model_card["model_details"]["version"] = final_ver

        is_champ = (not had_champion) and (idx == best_idx) and gate_passed
        if is_champ:
            set_mlflow_champion_alias(reg_name, mlflow_meta.get("model_version"))

        stage = "champion" if is_champ else ("candidate" if gate_passed else "rejected")

        row = MLModelRun(
            job_id=f"{job_id}-{idx+1}",
            task_type=task_type,
            algorithm=r["algorithm"],
            dataset_id=dataset.id,
            dataset_version=dataset.version,
            organization_id=org_id,
            status="completed",
            progress_pct=100,
            mlflow_run_id=mlflow_meta.get("mlflow_run_id"),
            mlflow_experiment_id=mlflow_meta.get("mlflow_experiment_id"),
            artifact_path=art_path,
            artifact_sha256=art_sha,
            artifact_storage_key=art_storage_key,
            feature_set_version=fsv.version,
            lifecycle_stage=stage,
            promotion_gate_passed=gate_passed,
            promotion_gate_json=gate_report,
            model_card_json=model_card,
            training_schema_json=training_schema,
            hpo_summary_json=r.get("hpo_summary"),
            hyperparameters_json=r["hyperparameters"],
            metrics_json=r["metrics"],
            primary_metric_name=r["primary_metric_name"],
            primary_metric_value=r["primary_metric_value"],
            feature_importance_json=r["feature_importance"],
            extra_payload_json=r["extra_payload"],
            is_champion=is_champ,
            model_version=final_ver,
            training_duration_sec=elapsed_sec,
            trained_by_id=user.id if user else None,
            completed_at=datetime.now(timezone.utc),
        )
        db.add(row)
        saved_runs.append(row)

    db.flush()
    top_run = saved_runs[best_idx]
    db.add(
        PredictionResult(
            task_type=task_type,
            organization_id=org_id,
            model_run_id=top_run.id,
            dataset_id=dataset.id,
            summary_json=pred_summary,
            predictions_json={
                k: v for k, v in pred_bundle.items() if k not in ("scored_records", "customer_segment_map")
            },
        )
    )
    db.commit()
    invalidate_analytics_cache()
    for row in saved_runs:
        db.refresh(row)

    PREDICTION_COUNT.labels(task_type, "batch").inc()
    record_activity(
        db,
        action="MODEL_TRAINING_COMPLETED",
        category="training",
        resource_type="ml_model_run",
        resource_id=str(top_run.id),
        description=(
            f"Trained {len(saved_runs)} model(s) for {task_type} ({dataset.version}, {fsv.version}) in {elapsed_sec}s. "
            f"Top: {top_run.algorithm} ({top_run.primary_metric_name}={top_run.primary_metric_value}). "
            + ("Pending manual evaluation/promotion." if had_champion else "Set as initial champion.")
        ),
        user=user,
        metadata={"task_type": task_type, "dataset_id": dataset.id, "feature_set_version": fsv.version},
    )
    return saved_runs


def queue_background_training(
    db: Session, *, task_type: str, dataset_id: Optional[int], user: User
) -> MLModelRun:
    ds = _resolve_dataset(db, task_type, dataset_id, user=user)
    job_id = uuid.uuid4().hex[:12]
    row = MLModelRun(
        job_id=job_id,
        task_type=task_type,
        algorithm="PipelineEnsemble",
        dataset_id=ds.id,
        dataset_version=ds.version,
        organization_id=user.organization_id,
        status="queued",
        progress_pct=10,
        primary_metric_name="pending",
        trained_by_id=user.id,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


def background_training_worker(
    *,
    job_id: str,
    task_type: str,
    dataset_id: Optional[int],
    horizon_days: int,
    n_clusters: Optional[int],
    contamination: float,
    high_risk_threshold: float,
    medium_risk_threshold: float,
    user_id: int,
) -> None:
    db = SessionLocal()
    try:
        queued = db.query(MLModelRun).filter(MLModelRun.job_id == job_id).first()
        if queued:
            queued.status = "running"
            queued.progress_pct = 35
            db.commit()
        user = db.query(User).filter(User.id == user_id).first()
        execute_training_sync(
            db,
            task_type=task_type,
            dataset_id=dataset_id,
            horizon_days=horizon_days,
            n_clusters=n_clusters,
            contamination=contamination,
            high_risk_threshold=high_risk_threshold,
            medium_risk_threshold=medium_risk_threshold,
            user=user,
            existing_job_id=job_id,
        )
    except Exception as exc:
        queued = db.query(MLModelRun).filter(MLModelRun.job_id == job_id).first()
        if queued:
            queued.status = "failed"
            queued.error_message = str(exc)
            queued.completed_at = datetime.now(timezone.utc)
            db.add(queued)
            db.commit()
    finally:
        db.close()


def promote_champion_model(
    db: Session,
    model_run_id: int,
    actor: User,
    reason: str,
    is_rollback: bool = False,
    force_override: bool = False,
) -> MLModelRun:
    from mlops.governance import create_model_alert, verify_artifact_integrity

    target = db.query(MLModelRun).filter(MLModelRun.id == model_run_id).first()
    if not target:
        raise NotFoundError(f"Model run id={model_run_id} not found.")
    if target.status != "completed":
        raise ValidationError("Only completed models can be promoted or rolled back to.")

    # Enforce promotion approval rules unless rollback or explicit justified override
    if not is_rollback and target.promotion_gate_passed is False and not force_override:
        raise ValidationError(
            "Promotion gate rejected this candidate (failed baseline or quality rules). "
            "Review promotion_gate_json or provide force_override=true with audit reason."
        )

    # Verify cryptographic artifact integrity before promotion when artifact path exists
    if target.artifact_path and target.artifact_sha256:
        integrity = verify_artifact_integrity(target.artifact_path, target.artifact_sha256)
        if not integrity["verified"]:
            create_model_alert(
                db,
                task_type=target.task_type,
                alert_type="artifact_integrity",
                severity="critical",
                title=f"Artifact integrity check failed for run #{target.id}",
                message=integrity["reason"],
                organization_id=target.organization_id,
                model_run_id=target.id,
                metrics=integrity,
            )
            raise ValidationError(integrity["reason"])

    champ_scope_q = db.query(MLModelRun).filter(
        MLModelRun.task_type == target.task_type,
        MLModelRun.is_champion.is_(True),
    )
    if target.organization_id is not None:
        champ_scope_q = champ_scope_q.filter(MLModelRun.organization_id == target.organization_id)
    else:
        champ_scope_q = champ_scope_q.filter(MLModelRun.organization_id.is_(None))
    current_champ = champ_scope_q.first()
    prev_champ_id = current_champ.id if current_champ else None

    champ_scope_q.update({"is_champion": False, "lifecycle_stage": "archived"})

    target.is_champion = True
    target.lifecycle_stage = "champion"
    target.approved_by_id = actor.id
    if is_rollback and prev_champ_id and prev_champ_id != target.id:
        target.rolled_back_from_id = prev_champ_id
    db.add(target)
    db.commit()
    invalidate_analytics_cache()
    db.refresh(target)

    base_reg_name = REGISTRY_NAMES.get(target.task_type)
    if base_reg_name:
        from mlops.mlflow_tracker import set_mlflow_champion_alias

        target_ds = (
            db.query(Dataset).filter(Dataset.id == target.dataset_id).first()
            if target.dataset_id
            else None
        )
        reg_name = (
            f"{base_reg_name}-Org-{target.organization_id}"
            if (target_ds and not target_ds.is_synthetic and target.organization_id is not None)
            else base_reg_name
        )
        set_mlflow_champion_alias(reg_name, target.model_version)

    action_code = "MODEL_ROLLED_BACK" if is_rollback else "CHAMPION_MODEL_PROMOTED"
    record_activity(
        db,
        action=action_code,
        category="mlops",
        resource_type="ml_model_run",
        resource_id=str(target.id),
        description=(
            f"{'Rolled back' if is_rollback else 'Promoted'} {target.algorithm} "
            f"(id={target.id}, v={target.model_version}, {target.primary_metric_name}={target.primary_metric_value}) "
            f"for {target.task_type}. Reason: {reason}"
        ),
        user=actor,
        metadata={
            "model_run_id": target.id,
            "previous_champion_id": prev_champ_id,
            "force_override": force_override,
        },
    )
    return target


_PIPELINE_LOCK = threading.RLock()
_PIPELINE_CACHE: Dict[Tuple[str, int], Any] = {}
_PIPELINE_CACHE_MAX = 4


def _load_cached_pipeline(artifact_path: str, expected_sha256: Optional[str] = None) -> Any:
    import joblib
    from mlops.governance import verify_artifact_integrity

    path_obj = Path(artifact_path)
    mtime_ns = path_obj.stat().st_mtime_ns
    key = (str(path_obj), mtime_ns)
    with _PIPELINE_LOCK:
        cached = _PIPELINE_CACHE.get(key)
        if cached is not None:
            return cached
        if expected_sha256:
            check = verify_artifact_integrity(artifact_path, expected_sha256)
            if not check["verified"]:
                raise ModelNotReadyError(f"Refusing to load corrupted model artifact: {check['reason']}")
        pipe = joblib.load(artifact_path)
        if len(_PIPELINE_CACHE) >= _PIPELINE_CACHE_MAX:
            _PIPELINE_CACHE.clear()
        _PIPELINE_CACHE[key] = pipe
        return pipe


def _load_active_churn_model(
    db: Session,
    *,
    organization_id: Optional[int] = None,
    only_synthetic: bool = False,
) -> MLModelRun:
    base_q = filter_org_scoped_query(
        db,
        db.query(MLModelRun).filter(
            MLModelRun.task_type == "churn_prediction",
            MLModelRun.status == "completed",
        ),
        MLModelRun,
        organization_id=organization_id,
        only_synthetic=only_synthetic,
    )
    run = (
        base_q.filter(MLModelRun.is_champion.is_(True))
        .order_by(MLModelRun.completed_at.desc())
        .first()
    ) or base_q.order_by(MLModelRun.completed_at.desc()).first()

    if run is None and organization_id is not None and not only_synthetic:
        if not org_has_cleaned_private_datasets(db, organization_id, dataset_type="customer_churn"):
            fallback_q = filter_org_scoped_query(
                db,
                db.query(MLModelRun).filter(
                    MLModelRun.task_type == "churn_prediction",
                    MLModelRun.status == "completed",
                ),
                MLModelRun,
                only_synthetic=True,
            )
            run = (
                fallback_q.filter(MLModelRun.is_champion.is_(True))
                .order_by(MLModelRun.completed_at.desc())
                .first()
            ) or fallback_q.order_by(MLModelRun.completed_at.desc()).first()
    resolved_path: Optional[Path] = None
    if run and run.artifact_path:
        cand = Path(run.artifact_path)
        if cand.exists():
            resolved_path = cand
        else:
            fname = run.artifact_path.replace("\\", "/").rsplit("/", 1)[-1]
            pretrained_root = Path(
                os.environ.get("PRETRAINED_MODELS_DIR", str(Path(__file__).resolve().parents[3] / "pretrained_models"))
            )
            for search_root in (
                get_settings().data_dir_path / "models" / "churn_prediction",
                pretrained_root / "churn_prediction",
            ):
                if (search_root / fname).exists():
                    resolved_path = search_root / fname
                    break
                if search_root.exists():
                    nested = sorted(search_root.rglob(fname))
                    if nested:
                        resolved_path = nested[-1]
                        break
            if resolved_path is None and run.artifact_storage_key:
                storage = get_storage_adapter()
                if storage.exists(run.artifact_storage_key):
                    resolved_path = storage.resolve_local_path(run.artifact_storage_key)
    if not run or resolved_path is None:
        raise ModelNotReadyError("No trained churn model artifact found. Train churn models first.")
    run.artifact_path = str(resolved_path)
    return run


def _probability_uncertainty(prob: float) -> Dict[str, Any]:
    """Compute binary predictive entropy and confidence score for uncertainty reporting."""
    p = min(max(float(prob), 1e-6), 1.0 - 1e-6)
    entropy = -(p * math.log2(p) + (1.0 - p) * math.log2(1.0 - p))
    confidence = round(max(0.0, min(1.0, 1.0 - entropy)), 4)
    margin = round(min(0.18, 0.04 + 0.14 * entropy), 4)
    return {
        "confidence_score": confidence,
        "uncertainty_entropy": round(entropy, 4),
        "confidence_interval_90": [
            round(max(0.0, p - margin), 4),
            round(min(1.0, p + margin), 4),
        ],
        "confidence_band": "High" if confidence >= 0.65 else ("Moderate" if confidence >= 0.30 else "Uncertain"),
    }


def predict_churn_records(
    db: Session,
    records: List[Dict[str, Any]],
    high_thresh: float = 0.65,
    med_thresh: float = 0.35,
    organization_id: Optional[int] = None,
    only_synthetic: bool = False,
) -> List[Dict[str, Any]]:
    import pandas as pd
    from ml_pipelines.churn import _ensure_churn_features
    from ml_pipelines.explainability import compute_local_shap_drivers
    from mlops.governance import validate_serving_consistency

    t0 = time.perf_counter()
    model_run = _load_active_churn_model(
        db, organization_id=organization_id, only_synthetic=only_synthetic
    )
    pipe = _load_cached_pipeline(model_run.artifact_path, expected_sha256=model_run.artifact_sha256)

    rows = []
    for rec in records:
        r = dict(rec)
        if r.get("total_charges") is None:
            r["total_charges"] = round(float(r["monthly_charges"]) * int(r["tenure_months"]), 2)
        rows.append(r)

    df = _ensure_churn_features(pd.DataFrame(rows))
    consistency = validate_serving_consistency(model_run.training_schema_json, df)

    probs = pipe.predict_proba(df)[:, 1]
    prep = pipe.named_steps["preprocessor"]
    X_trans = prep.transform(df)
    feat_names = [n.split("__", 1)[-1] for n in prep.get_feature_names_out()]
    drivers_list = compute_local_shap_drivers(pipe.named_steps["classifier"], X_trans, feat_names, top_k=4)

    outputs = []
    for idx, prob in enumerate(probs):
        p = float(prob)
        tier = "High" if p >= high_thresh else ("Medium" if p >= med_thresh else "Low")
        unc = _probability_uncertainty(p)
        outputs.append(
            {
                "model_run_id": model_run.id,
                "algorithm": model_run.algorithm,
                "model_version": model_run.model_version,
                "feature_set_version": model_run.feature_set_version,
                "churn_probability": round(p, 4),
                "churn_probability_pct": round(p * 100.0, 2),
                "predicted_churn": p >= 0.5,
                "risk_tier": tier,
                "confidence_score": unc["confidence_score"],
                "uncertainty_entropy": unc["uncertainty_entropy"],
                "confidence_interval_90": unc["confidence_interval_90"],
                "confidence_band": unc["confidence_band"],
                "serving_consistency": consistency,
                "top_shap_drivers": drivers_list[idx] if idx < len(drivers_list) else [],
            }
        )

    elapsed_sec = time.perf_counter() - t0
    INFERENCE_LATENCY.labels("churn_prediction").observe(elapsed_sec)
    mode = "single" if len(records) == 1 else "batch"
    PREDICTION_COUNT.labels("churn_prediction", mode).inc(len(records))

    # Persist lightweight inference monitoring telemetry
    try:
        db.add(
            InferenceLog(
                organization_id=organization_id or model_run.organization_id,
                task_type="churn_prediction",
                model_run_id=model_run.id,
                mode=mode,
                latency_ms=round(elapsed_sec * 1000.0, 2),
                prediction_value=outputs[0]["churn_probability"] if outputs else None,
                confidence_score=outputs[0]["confidence_score"] if outputs else None,
                skew_detected=bool(consistency.get("skew_detected", False)),
                skew_details_json=consistency if consistency.get("skew_detected") else None,
            )
        )
        db.commit()
    except Exception:
        db.rollback()

    del df, X_trans
    if len(records) > 10:
        gc.collect()
    return outputs
