"""Evidently AI & statistical drift monitoring routes."""

from typing import List

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_roles
from app.core.database import get_db
from app.core.exceptions import NotFoundError
from app.models.monitoring import MonitoringReport
from app.models.user import User
from app.schemas.ml import MonitoringReportOut, MonitoringRunRequest
from app.services import monitoring_service

router = APIRouter(prefix="/monitoring", tags=["Model Monitoring"])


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


@router.get("/reports", response_model=List[MonitoringReportOut])
def list_monitoring_reports(
    limit: int = Query(default=30, ge=1, le=100),
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> List[MonitoringReportOut]:
    reports = (
        db.query(MonitoringReport)
        .order_by(MonitoringReport.created_at.desc())
        .limit(limit)
        .all()
    )
    return [MonitoringReportOut.model_validate(r) for r in reports]


@router.get("/reports/{report_id}", response_model=MonitoringReportOut)
def get_monitoring_report(
    report_id: int,
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MonitoringReportOut:
    rep = db.query(MonitoringReport).filter(MonitoringReport.id == report_id).first()
    if not rep:
        raise NotFoundError(f"Monitoring report id={report_id} not found.")
    return MonitoringReportOut.model_validate(rep)
