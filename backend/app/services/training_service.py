"""ML training jobs, MLflow logging, champion promotion/rollback, and real-time/batch inference."""

import gc
import os
import threading
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import joblib
import pandas as pd
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import SessionLocal
from app.core.exceptions import ModelNotReadyError, NotFoundError, ValidationError
from app.core.metrics import INFERENCE_LATENCY, PREDICTION_COUNT, TRAINING_DURATION
from app.models.analytics_record import AnomalyTransaction, CustomerChurnRecord
from app.models.dataset import Dataset
from app.models.ml_run import MLModelRun
from app.models.prediction import PredictionResult
from app.models.user import User
from app.models.warehouse import DimCustomer
from app.services.activity_service import record_activity
from app.services.analytics_service import invalidate_analytics_cache
from app.services.dataset_service import load_dataset_dataframe
from ml_pipelines.churn import _ensure_churn_features
from ml_pipelines.explainability import compute_local_shap_drivers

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


def _resolve_dataset(db: Session, task_type: str, dataset_id: Optional[int]) -> Dataset:
    expected = TASK_TO_DATASET_TYPE[task_type]
    if dataset_id is not None:
        ds = db.query(Dataset).filter(Dataset.id == dataset_id).first()
        if not ds:
            raise NotFoundError(f"Dataset id={dataset_id} not found.")
        return ds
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


def _has_existing_champion(db: Session, task_type: str) -> bool:
    return (
        db.query(MLModelRun)
        .filter(
            MLModelRun.task_type == task_type,
            MLModelRun.is_champion.is_(True),
            MLModelRun.status == "completed",
        )
        .first()
        is not None
    )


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
    t0 = time.perf_counter()
    settings = get_settings()
    dataset = _resolve_dataset(db, task_type, dataset_id)
    df, _ = load_dataset_dataframe(dataset, prefer_cleaned=True)
    artifact_dir = settings.data_dir_path / "models" / task_type
    job_id = existing_job_id or uuid.uuid4().hex[:12]

    had_champion = _has_existing_champion(db, task_type)

    if task_type == "sales_forecasting":
        from ml_pipelines.forecasting import train_and_evaluate_forecasting

        raw_runs, pred_bundle = train_and_evaluate_forecasting(
            df, artifact_dir=artifact_dir, horizon_days=horizon_days
        )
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

        raw_runs, pred_bundle = train_and_evaluate_churn(
            df,
            artifact_dir=artifact_dir,
            high_risk_threshold=high_risk_threshold,
            medium_risk_threshold=medium_risk_threshold,
        )
        pred_summary = {
            "champion_algorithm": pred_bundle["champion_algorithm"],
            "total_customers": pred_bundle["total_customers"],
            "high_risk_count": pred_bundle["high_risk_count"],
            "medium_risk_count": pred_bundle["medium_risk_count"],
            "low_risk_count": pred_bundle["low_risk_count"],
            "avg_churn_probability": pred_bundle["avg_churn_probability"],
            "revenue_at_risk_monthly": pred_bundle["revenue_at_risk_monthly"],
        }
        score_map = {r["customer_id"]: r for r in pred_bundle.get("scored_records", [])}
        for rec in db.query(CustomerChurnRecord).filter(CustomerChurnRecord.dataset_id == dataset.id).all():
            if rec.customer_id in score_map:
                s = score_map[rec.customer_id]
                rec.predicted_churn_prob = float(s["predicted_churn_prob"])
                rec.predicted_churn_label = int(s["predicted_churn_label"])
                rec.risk_tier = str(s["risk_tier"])
        for dc in db.query(DimCustomer).all():
            if dc.customer_id in score_map:
                dc.churn_risk_tier = str(score_map[dc.customer_id]["risk_tier"])
    elif task_type == "customer_segmentation":
        from ml_pipelines.segmentation import train_and_evaluate_segmentation

        single_run, pred_bundle = train_and_evaluate_segmentation(
            df, artifact_dir=artifact_dir, n_clusters=n_clusters
        )
        raw_runs = [single_run]
        pred_summary = {
            "total_customers": pred_bundle["total_customers"],
            "n_clusters": pred_bundle["n_clusters"],
            "silhouette_score": pred_bundle["silhouette_score"],
        }
        seg_map = pred_bundle.get("customer_segment_map", {})
        for dc in db.query(DimCustomer).all():
            if dc.customer_id in seg_map:
                dc.rfm_segment = str(seg_map[dc.customer_id])
    elif task_type == "anomaly_detection":
        from ml_pipelines.anomaly import train_and_evaluate_anomalies

        single_run, pred_bundle = train_and_evaluate_anomalies(
            df, artifact_dir=artifact_dir, contamination=contamination
        )
        raw_runs = [single_run]
        pred_summary = pred_bundle["summary"]
        score_map = {r["transaction_id"]: r for r in pred_bundle.get("scored_records", [])}
        for rec in db.query(AnomalyTransaction).filter(AnomalyTransaction.dataset_id == dataset.id).all():
            if rec.transaction_id in score_map:
                s = score_map[rec.transaction_id]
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
    reg_name = REGISTRY_NAMES[task_type]

    for idx, r in enumerate(raw_runs):
        from mlops.mlflow_tracker import log_model_run_to_mlflow, set_mlflow_champion_alias

        mlflow_meta = log_model_run_to_mlflow(
            task_type=task_type,
            algorithm=r["algorithm"],
            hyperparameters=r["hyperparameters"],
            metrics=r["metrics"],
            artifact_path=r["artifact_path"],
            dataset_id=dataset.id,
            dataset_version=dataset.version,
            training_duration_sec=elapsed_sec,
            registered_model_name=reg_name,
        )
        is_champ = (not had_champion) and (idx == best_idx)
        if is_champ:
            set_mlflow_champion_alias(reg_name, mlflow_meta.get("model_version"))

        row = MLModelRun(
            job_id=f"{job_id}-{idx+1}",
            task_type=task_type,
            algorithm=r["algorithm"],
            dataset_id=dataset.id,
            dataset_version=dataset.version,
            status="completed",
            progress_pct=100,
            mlflow_run_id=mlflow_meta.get("mlflow_run_id"),
            mlflow_experiment_id=mlflow_meta.get("mlflow_experiment_id"),
            artifact_path=r["artifact_path"],
            hyperparameters_json=r["hyperparameters"],
            metrics_json=r["metrics"],
            primary_metric_name=r["primary_metric_name"],
            primary_metric_value=r["primary_metric_value"],
            feature_importance_json=r["feature_importance"],
            extra_payload_json=r["extra_payload"],
            is_champion=is_champ,
            model_version=mlflow_meta.get("model_version") or f"v{idx+1}",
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
        description=(
            f"Trained {len(saved_runs)} model(s) for {task_type} ({dataset.version}) in {elapsed_sec}s. "
            f"Top: {top_run.algorithm} ({top_run.primary_metric_name}={top_run.primary_metric_value}). "
            + ("Pending manual evaluation/promotion." if had_champion else "Set as initial champion.")
        ),
        user=user,
        metadata={"task_type": task_type, "dataset_id": dataset.id},
    )
    return saved_runs


def queue_background_training(
    db: Session, *, task_type: str, dataset_id: Optional[int], user: User
) -> MLModelRun:
    ds = _resolve_dataset(db, task_type, dataset_id)
    job_id = uuid.uuid4().hex[:12]
    row = MLModelRun(
        job_id=job_id,
        task_type=task_type,
        algorithm="PipelineEnsemble",
        dataset_id=ds.id,
        dataset_version=ds.version,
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
    db: Session, model_run_id: int, actor: User, reason: str, is_rollback: bool = False
) -> MLModelRun:
    target = db.query(MLModelRun).filter(MLModelRun.id == model_run_id).first()
    if not target:
        raise NotFoundError(f"Model run id={model_run_id} not found.")
    if target.status != "completed":
        raise ValidationError("Only completed models can be promoted or rolled back to.")

    current_champ = (
        db.query(MLModelRun)
        .filter(MLModelRun.task_type == target.task_type, MLModelRun.is_champion.is_(True))
        .first()
    )
    prev_champ_id = current_champ.id if current_champ else None

    db.query(MLModelRun).filter(
        MLModelRun.task_type == target.task_type, MLModelRun.is_champion.is_(True)
    ).update({"is_champion": False})

    target.is_champion = True
    if is_rollback and prev_champ_id and prev_champ_id != target.id:
        target.rolled_back_from_id = prev_champ_id
    db.add(target)
    db.commit()
    invalidate_analytics_cache()
    db.refresh(target)

    reg_name = REGISTRY_NAMES.get(target.task_type)
    if reg_name:
        from mlops.mlflow_tracker import set_mlflow_champion_alias

        set_mlflow_champion_alias(reg_name, target.model_version)

    action_code = "MODEL_ROLLED_BACK" if is_rollback else "CHAMPION_MODEL_PROMOTED"
    record_activity(
        db,
        action=action_code,
        category="mlops",
        description=(
            f"{'Rolled back' if is_rollback else 'Promoted'} {target.algorithm} "
            f"(id={target.id}, v={target.model_version}, {target.primary_metric_name}={target.primary_metric_value}) "
            f"for {target.task_type}. Reason: {reason}"
        ),
        user=actor,
        metadata={"model_run_id": target.id, "previous_champion_id": prev_champ_id},
    )
    return target


_PIPELINE_LOCK = threading.RLock()
_PIPELINE_CACHE: Dict[Tuple[str, int], Any] = {}
_PIPELINE_CACHE_MAX = 4


def _load_cached_pipeline(artifact_path: str) -> Any:
    path_obj = Path(artifact_path)
    mtime_ns = path_obj.stat().st_mtime_ns
    key = (str(path_obj), mtime_ns)
    with _PIPELINE_LOCK:
        cached = _PIPELINE_CACHE.get(key)
        if cached is not None:
            return cached
        pipe = joblib.load(artifact_path)
        if len(_PIPELINE_CACHE) >= _PIPELINE_CACHE_MAX:
            _PIPELINE_CACHE.clear()
        _PIPELINE_CACHE[key] = pipe
        return pipe


def _load_active_churn_model(db: Session) -> MLModelRun:
    run = (
        db.query(MLModelRun)
        .filter(
            MLModelRun.task_type == "churn_prediction",
            MLModelRun.status == "completed",
            MLModelRun.is_champion.is_(True),
        )
        .order_by(MLModelRun.completed_at.desc())
        .first()
    ) or (
        db.query(MLModelRun)
        .filter(MLModelRun.task_type == "churn_prediction", MLModelRun.status == "completed")
        .order_by(MLModelRun.completed_at.desc())
        .first()
    )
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
            for fallback in (
                get_settings().data_dir_path / "models" / "churn_prediction" / fname,
                pretrained_root / "churn_prediction" / fname,
            ):
                if fallback.exists():
                    resolved_path = fallback
                    break
    if not run or resolved_path is None:
        raise ModelNotReadyError("No trained churn model artifact found. Train churn models first.")
    run.artifact_path = str(resolved_path)
    return run


def predict_churn_records(
    db: Session, records: List[Dict[str, Any]], high_thresh: float = 0.65, med_thresh: float = 0.35
) -> List[Dict[str, Any]]:
    t0 = time.perf_counter()
    model_run = _load_active_churn_model(db)
    pipe = _load_cached_pipeline(model_run.artifact_path)

    rows = []
    for rec in records:
        r = dict(rec)
        if r.get("total_charges") is None:
            r["total_charges"] = round(float(r["monthly_charges"]) * int(r["tenure_months"]), 2)
        rows.append(r)

    df = _ensure_churn_features(pd.DataFrame(rows))
    probs = pipe.predict_proba(df)[:, 1]
    prep = pipe.named_steps["preprocessor"]
    X_trans = prep.transform(df)
    feat_names = [n.split("__", 1)[-1] for n in prep.get_feature_names_out()]
    drivers_list = compute_local_shap_drivers(pipe.named_steps["classifier"], X_trans, feat_names, top_k=4)

    outputs = []
    for idx, prob in enumerate(probs):
        p = float(prob)
        tier = "High" if p >= high_thresh else ("Medium" if p >= med_thresh else "Low")
        outputs.append(
            {
                "model_run_id": model_run.id,
                "algorithm": model_run.algorithm,
                "churn_probability": round(p, 4),
                "churn_probability_pct": round(p * 100.0, 2),
                "predicted_churn": p >= 0.5,
                "risk_tier": tier,
                "top_shap_drivers": drivers_list[idx] if idx < len(drivers_list) else [],
            }
        )

    INFERENCE_LATENCY.labels("churn_prediction").observe(time.perf_counter() - t0)
    PREDICTION_COUNT.labels("churn_prediction", "single" if len(records) == 1 else "batch").inc(len(records))
    del df, X_trans
    if len(records) > 10:
        gc.collect()
    return outputs
