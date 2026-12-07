"""Prediction retrieval, single-customer & batch churn inference routes."""

from math import ceil
from typing import Any, Dict, Optional

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.config import get_settings
from app.core.database import get_db
from app.core.rate_limiter import inference_rate_limiter
from app.models.analytics_record import AnomalyTransaction, CustomerChurnRecord
from app.models.dataset import Dataset
from app.models.ml_run import MLModelRun
from app.models.prediction import PredictionResult
from app.models.user import User
from app.schemas.ml import BatchChurnPredictRequest, SingleChurnPredictRequest, TaskType
from app.services import training_service
from app.services.tenant_scope import (
    filter_org_scoped_query,
    is_demo_or_viewer,
    resolve_scoped_dataset_ids,
    strip_tenant_key_prefix,
)

router = APIRouter(prefix="/predictions", tags=["Predictions & Inference"])


@router.get("/latest/{task_type}")
def get_latest_predictions(
    task_type: TaskType,
    dataset_id: Optional[int] = Query(default=None),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    only_syn = is_demo_or_viewer(user)
    scoped_ds_ids, is_private = resolve_scoped_dataset_ids(
        db,
        organization_id=user.organization_id,
        dataset_id=dataset_id,
        only_synthetic=only_syn,
        user=user,
    )
    pred_q = filter_org_scoped_query(
        db,
        db.query(PredictionResult).filter(PredictionResult.task_type == task_type),
        PredictionResult,
        organization_id=user.organization_id,
        only_synthetic=only_syn,
        private_workspace=is_private,
    )
    run_q = filter_org_scoped_query(
        db,
        db.query(MLModelRun).filter(MLModelRun.task_type == task_type, MLModelRun.status == "completed"),
        MLModelRun,
        organization_id=user.organization_id,
        only_synthetic=only_syn,
        private_workspace=is_private,
    )
    if dataset_id is not None and scoped_ds_ids:
        pred_q = pred_q.filter(PredictionResult.dataset_id.in_(scoped_ds_ids))
        run_q = run_q.filter(MLModelRun.dataset_id.in_(scoped_ds_ids))
    pred = pred_q.order_by(PredictionResult.created_at.desc()).first()
    runs = run_q.order_by(MLModelRun.created_at.desc()).limit(12).all()
    champion = next((r for r in runs if r.is_champion), runs[0] if runs else None)

    is_synthetic = False
    if pred and pred.dataset_id:
        ds = db.query(Dataset).filter(Dataset.id == pred.dataset_id).first()
        is_synthetic = bool(ds.is_synthetic) if ds else False

    return {
        "task_type": task_type,
        "has_predictions": pred is not None,
        "is_synthetic": is_synthetic,
        "summary": pred.summary_json if pred else {},
        "predictions": pred.predictions_json if pred else {},
        "champion_model": {
            "id": champion.id,
            "algorithm": champion.algorithm,
            "metrics": champion.metrics_json,
            "primary_metric_name": champion.primary_metric_name,
            "primary_metric_value": champion.primary_metric_value,
            "feature_importance": champion.feature_importance_json,
            "extra_payload": champion.extra_payload_json,
            "mlflow_run_id": champion.mlflow_run_id,
            "model_version": champion.model_version,
        }
        if champion
        else None,
        "compared_models": [
            {
                "id": r.id,
                "algorithm": r.algorithm,
                "metrics": r.metrics_json,
                "is_champion": r.is_champion,
                "primary_metric_name": r.primary_metric_name,
                "primary_metric_value": r.primary_metric_value,
                "extra_payload": r.extra_payload_json,
            }
            for r in runs[:5]
        ],
        "generated_at": pred.created_at.isoformat() if pred else None,
    }


@router.post("/churn/single")
def predict_single_churn(
    payload: SingleChurnPredictRequest,
    request: Request,
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    client_ip = request.client.host if request.client else "local"
    inference_rate_limiter.check_and_record_custom(
        f"churn_single:{client_ip}:{_user.id}",
        max_attempts=get_settings().INFERENCE_RATE_LIMIT_MAX_ATTEMPTS,
        window_seconds=60,
    )
    return training_service.predict_churn_records(
        db,
        [payload.model_dump()],
        organization_id=_user.organization_id,
        only_synthetic=is_demo_or_viewer(_user),
    )[0]


@router.post("/churn/batch")
def predict_batch_churn(
    payload: BatchChurnPredictRequest,
    request: Request,
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    client_ip = request.client.host if request.client else "local"
    inference_rate_limiter.check_and_record_custom(
        f"churn_batch:{client_ip}:{_user.id}",
        max_attempts=max(10, get_settings().INFERENCE_RATE_LIMIT_MAX_ATTEMPTS // 2),
        window_seconds=60,
    )
    results = training_service.predict_churn_records(
        db,
        [r.model_dump() for r in payload.records],
        organization_id=_user.organization_id,
        only_synthetic=is_demo_or_viewer(_user),
    )
    return {"count": len(results), "predictions": results}


@router.get("/churn/customers")
def list_scored_churn_customers(
    risk_tier: Optional[str] = Query(default=None),
    dataset_id: Optional[int] = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    churn_ds_ids, _ = resolve_scoped_dataset_ids(
        db,
        organization_id=user.organization_id,
        dataset_type="customer_churn" if dataset_id is None else None,
        dataset_id=dataset_id,
        only_synthetic=is_demo_or_viewer(user),
        user=user,
    )
    if churn_ds_ids is not None and len(churn_ds_ids) == 0:
        return {"items": [], "total": 0, "page": page, "page_size": page_size, "total_pages": 1}
    q = db.query(CustomerChurnRecord)
    if churn_ds_ids is not None:
        q = q.filter(CustomerChurnRecord.dataset_id.in_(churn_ds_ids))
    if risk_tier and risk_tier != "All":
        q = q.filter(CustomerChurnRecord.risk_tier == risk_tier)
    total = q.count()
    items = (
        q.order_by(CustomerChurnRecord.predicted_churn_prob.desc().nullslast())
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )
    return {
        "items": [
            {
                "customer_id": strip_tenant_key_prefix(c.customer_id),
                "region": c.region,
                "plan_tier": c.plan_tier,
                "contract_type": c.contract_type,
                "tenure_months": c.tenure_months,
                "monthly_charges": c.monthly_charges,
                "support_tickets": c.support_tickets,
                "predicted_churn_prob": c.predicted_churn_prob,
                "risk_tier": c.risk_tier or "Unscored",
                "is_synthetic": c.is_synthetic,
            }
            for c in items
        ],
        "total": total,
        "page": page,
        "page_size": page_size,
        "total_pages": max(1, ceil(total / page_size)),
    }


@router.get("/anomalies/transactions")
def list_scored_anomalies(
    only_anomalies: bool = Query(default=True),
    dataset_id: Optional[int] = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    anom_ds_ids, _ = resolve_scoped_dataset_ids(
        db,
        organization_id=user.organization_id,
        dataset_type="anomaly_transactions" if dataset_id is None else None,
        dataset_id=dataset_id,
        only_synthetic=is_demo_or_viewer(user),
        user=user,
    )
    if anom_ds_ids is not None and len(anom_ds_ids) == 0:
        return {"items": [], "total": 0, "page": page, "page_size": page_size, "total_pages": 1}
    q = db.query(AnomalyTransaction)
    if anom_ds_ids is not None:
        q = q.filter(AnomalyTransaction.dataset_id.in_(anom_ds_ids))
    if only_anomalies:
        q = q.filter(AnomalyTransaction.is_anomaly.is_(True))
    total = q.count()
    items = (
        q.order_by(AnomalyTransaction.anomaly_score.desc().nullslast())
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )
    return {
        "items": [
            {
                "transaction_id": strip_tenant_key_prefix(a.transaction_id),
                "timestamp": a.timestamp.isoformat(),
                "customer_id": strip_tenant_key_prefix(a.customer_id),
                "category": a.category,
                "region": a.region,
                "amount": a.amount,
                "quantity": a.quantity,
                "velocity_24h": a.velocity_24h,
                "distance_from_home_km": a.distance_from_home_km,
                "anomaly_score": a.anomaly_score,
                "is_anomaly": a.is_anomaly,
                "is_synthetic": a.is_synthetic,
            }
            for a in items
        ],
        "total": total,
        "page": page,
        "page_size": page_size,
        "total_pages": max(1, ceil(total / page_size)),
    }
