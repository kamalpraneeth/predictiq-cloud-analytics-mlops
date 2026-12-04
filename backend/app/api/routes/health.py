"""Health, readiness, system telemetry, and Prometheus metrics endpoints."""

import platform
from datetime import datetime, timezone
from typing import Any, Dict

from fastapi import APIRouter, Depends, Response
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.config import get_settings
from app.core.database import get_db
from app.core.metrics import APP_HEALTH_GAUGE, render_prometheus_metrics
from app.models.dataset import Dataset
from app.models.etl_run import ETLRun
from app.models.ml_run import MLModelRun
from app.models.monitoring import MonitoringReport
from app.models.user import User
from app.services.scheduler_service import get_scheduler_status

router = APIRouter(tags=["Health & Telemetry"])


@router.get("/health")
def health_check() -> Dict[str, Any]:
    settings = get_settings()
    return {
        "status": "healthy",
        "service": settings.APP_NAME,
        "environment": settings.APP_ENV,
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }


@router.get("/health/ready")
def readiness_check(db: Session = Depends(get_db)) -> Dict[str, Any]:
    settings = get_settings()
    db_ok = True
    db_error = None
    try:
        db.execute(text("SELECT 1"))
    except Exception as exc:
        db_ok = False
        db_error = str(exc)

    APP_HEALTH_GAUGE.set(1 if db_ok else 0)
    return {
        "status": "ready" if db_ok else "degraded",
        "database": "connected" if db_ok else f"error: {db_error}",
        "storage_backend": settings.STORAGE_BACKEND,
        "mlflow_tracking_uri": settings.MLFLOW_TRACKING_URI,
        "scheduler": get_scheduler_status(),
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }


@router.get("/metrics", include_in_schema=False)
def prometheus_metrics() -> Response:
    body, content_type = render_prometheus_metrics()
    return Response(content=body, media_type=content_type)


@router.get("/system/health")
def system_health_summary(
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    settings = get_settings()
    db_ok = True
    try:
        db.execute(text("SELECT 1"))
    except Exception:
        db_ok = False

    return {
        "status": "healthy" if db_ok else "degraded",
        "python_version": platform.python_version(),
        "os_platform": platform.platform(),
        "database_dialect": "sqlite" if settings.DATABASE_URL.startswith("sqlite") else "postgresql",
        "database_connected": db_ok,
        "storage_backend": settings.STORAGE_BACKEND,
        "mlflow_tracking_uri": settings.MLFLOW_TRACKING_URI,
        "scheduler": get_scheduler_status(),
        "counts": {
            "users": db.query(User).count(),
            "datasets": db.query(Dataset).count(),
            "etl_runs": db.query(ETLRun).count(),
            "model_runs": db.query(MLModelRun).count(),
            "monitoring_reports": db.query(MonitoringReport).count(),
        },
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }
