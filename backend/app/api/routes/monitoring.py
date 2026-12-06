"""Evidently AI data/prediction/concept drift, degradation alerts, and inference telemetry routes."""

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.api.deps import assert_tenant_resource_access, get_current_user, require_roles, require_scope
from app.core.database import get_db
from app.core.exceptions import NotFoundError
from app.core.metrics import MODEL_ALERTS_OPEN_GAUGE
from app.models.mlops_governance import InferenceLog, ModelAlert
from app.models.monitoring import MonitoringReport
from app.models.user import User
from app.schemas.ml import (
    AlertUpdateRequest,
    ConceptDriftRequest,
    MonitoringReportOut,
    MonitoringRunRequest,
)
from app.services import monitoring_service

router = APIRouter(prefix="/monitoring", tags=["Model Monitoring & Alerts"])


@router.post("/run", response_model=MonitoringReportOut)
def trigger_monitoring(
    payload: MonitoringRunRequest,
    user: User = Depends(require_roles(["admin", "analyst"])),
    db: Session = Depends(get_db),
) -> MonitoringReportOut:
    rep = monitoring_service.run_drift_monitoring(
        db,
        task_type=payload.task_type,
        drift_threshold_override=payload.drift_threshold,
        simulate_shift=payload.simulate_shift,
        user=user,
    )
    return MonitoringReportOut.model_validate(rep)


@router.post("/concept-drift")
def trigger_concept_drift(
    payload: ConceptDriftRequest,
    user: User = Depends(require_roles(["admin", "analyst"])),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    return monitoring_service.run_concept_drift_check(
        db,
        task_type=payload.task_type,
        samples=[s.model_dump() for s in payload.samples],
        user=user,
    )


@router.get("/reports", response_model=List[MonitoringReportOut])
def list_monitoring_reports(
    limit: int = Query(default=30, ge=1, le=100),
    user: User = Depends(require_scope("monitoring:read")),
    db: Session = Depends(get_db),
) -> List[MonitoringReportOut]:
    q = db.query(MonitoringReport)
    if user.organization_id is not None:
        q = q.filter(
            or_(
                MonitoringReport.organization_id == user.organization_id,
                MonitoringReport.organization_id.is_(None),
            )
        )
    reports = q.order_by(MonitoringReport.created_at.desc()).limit(limit).all()
    return [MonitoringReportOut.model_validate(r) for r in reports]


@router.get("/reports/{report_id}", response_model=MonitoringReportOut)
def get_monitoring_report(
    report_id: int,
    user: User = Depends(require_scope("monitoring:read")),
    db: Session = Depends(get_db),
) -> MonitoringReportOut:
    rep = db.query(MonitoringReport).filter(MonitoringReport.id == report_id).first()
    if not rep:
        raise NotFoundError(f"Monitoring report id={report_id} not found.")
    assert_tenant_resource_access(
        user, rep.organization_id, is_synthetic=(rep.organization_id is None), resource_label="monitoring report"
    )
    return MonitoringReportOut.model_validate(rep)


@router.get("/alerts")
def list_model_alerts(
    status_filter: Optional[str] = Query(default=None, alias="status"),
    limit: int = Query(default=50, ge=1, le=200),
    user: User = Depends(require_scope("monitoring:read")),
    db: Session = Depends(get_db),
) -> List[Dict[str, Any]]:
    q = db.query(ModelAlert)
    if user.organization_id is not None:
        q = q.filter(
            or_(
                ModelAlert.organization_id == user.organization_id,
                ModelAlert.organization_id.is_(None),
            )
        )
    if status_filter and status_filter != "all":
        q = q.filter(ModelAlert.status == status_filter)
    rows = q.order_by(ModelAlert.created_at.desc()).limit(limit).all()
    return [
        {
            "id": a.id,
            "task_type": a.task_type,
            "model_run_id": a.model_run_id,
            "monitoring_report_id": a.monitoring_report_id,
            "alert_type": a.alert_type,
            "severity": a.severity,
            "title": a.title,
            "message": a.message,
            "metrics": a.metrics_json,
            "status": a.status,
            "created_at": a.created_at.isoformat(),
            "resolved_at": a.resolved_at.isoformat() if a.resolved_at else None,
        }
        for a in rows
    ]


@router.patch("/alerts/{alert_id}")
def update_model_alert(
    alert_id: int,
    payload: AlertUpdateRequest,
    user: User = Depends(require_roles(["admin", "analyst"])),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    alert = db.query(ModelAlert).filter(ModelAlert.id == alert_id).first()
    if not alert:
        raise NotFoundError(f"Model alert id={alert_id} not found.")
    assert_tenant_resource_access(
        user, alert.organization_id, is_synthetic=(alert.organization_id is None), resource_label="model alert"
    )
    alert.status = payload.status
    alert.acknowledged_by_id = user.id
    if payload.status == "resolved":
        alert.resolved_at = datetime.now(timezone.utc)
    db.add(alert)
    db.commit()
    db.refresh(alert)
    MODEL_ALERTS_OPEN_GAUGE.set(db.query(ModelAlert).filter(ModelAlert.status == "open").count())
    return {
        "id": alert.id,
        "status": alert.status,
        "resolved_at": alert.resolved_at.isoformat() if alert.resolved_at else None,
    }


@router.get("/inference-telemetry")
def get_inference_telemetry(
    limit: int = Query(default=50, ge=1, le=200),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    q = db.query(InferenceLog)
    if user.organization_id is not None:
        q = q.filter(
            or_(
                InferenceLog.organization_id == user.organization_id,
                InferenceLog.organization_id.is_(None),
            )
        )
    logs = q.order_by(InferenceLog.created_at.desc()).limit(limit).all()
    latencies = [float(x.latency_ms) for x in logs]
    skew_count = sum(1 for x in logs if x.skew_detected)
    return {
        "total_logged": len(logs),
        "avg_latency_ms": round(sum(latencies) / len(latencies), 2) if latencies else 0.0,
        "skew_events": skew_count,
        "recent": [
            {
                "id": x.id,
                "task_type": x.task_type,
                "model_run_id": x.model_run_id,
                "mode": x.mode,
                "latency_ms": x.latency_ms,
                "prediction_value": x.prediction_value,
                "confidence_score": x.confidence_score,
                "skew_detected": x.skew_detected,
                "skew_details": x.skew_details_json,
                "created_at": x.created_at.isoformat(),
            }
            for x in logs[:20]
        ],
    }
