"""APScheduler background automation for scheduled ETL and drift monitoring."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, Dict, List

from app.core.config import get_settings
from app.core.database import SessionLocal
from app.core.logging import get_logger

if TYPE_CHECKING:
    from apscheduler.schedulers.background import BackgroundScheduler

logger = get_logger("predictiq.scheduler")
_scheduler: "BackgroundScheduler | None" = None


def _scheduled_etl_job() -> None:
    from app.models.dataset import Dataset
    from app.services.etl_service import execute_etl_for_dataset

    db = SessionLocal()
    try:
        pending = (
            db.query(Dataset)
            .filter(Dataset.status.in_(["uploaded", "validated"]))
            .all()
        )
        for ds in pending:
            execute_etl_for_dataset(db, ds.id, trigger_mode="scheduled")
    except Exception as exc:
        logger.warning("Scheduled ETL job warning: %s", exc)
    finally:
        db.close()


def _scheduled_monitoring_job() -> None:
    from app.services.monitoring_service import run_drift_monitoring

    db = SessionLocal()
    try:
        run_drift_monitoring(db, task_type="customer_churn")
    except Exception as exc:
        logger.warning("Scheduled monitoring job warning: %s", exc)
    finally:
        db.close()


def start_scheduler(*, force: bool = False) -> None:
    global _scheduler
    settings = get_settings()
    if not settings.SCHEDULER_ENABLED or _scheduler is not None:
        return
    if (
        not force
        and settings.SCHEDULED_ETL_INTERVAL_MINUTES <= 0
        and settings.SCHEDULED_MONITORING_INTERVAL_MINUTES <= 0
    ):
        # Defer importing/starting APScheduler until a recurring interval is actually configured
        return

    from apscheduler.schedulers.background import BackgroundScheduler

    sched = BackgroundScheduler(daemon=True)
    if settings.SCHEDULED_ETL_INTERVAL_MINUTES > 0:
        sched.add_job(
            _scheduled_etl_job,
            "interval",
            minutes=settings.SCHEDULED_ETL_INTERVAL_MINUTES,
            id="scheduled_etl",
            replace_existing=True,
        )
    if settings.SCHEDULED_MONITORING_INTERVAL_MINUTES > 0:
        sched.add_job(
            _scheduled_monitoring_job,
            "interval",
            minutes=settings.SCHEDULED_MONITORING_INTERVAL_MINUTES,
            id="scheduled_monitoring",
            replace_existing=True,
        )
    sched.start()
    _scheduler = sched


def stop_scheduler() -> None:
    global _scheduler
    if _scheduler is not None:
        _scheduler.shutdown(wait=False)
        _scheduler = None


def configure_schedule_intervals(
    *, etl_minutes: int | None = None, monitoring_minutes: int | None = None
) -> Dict[str, Any]:
    global _scheduler
    if _scheduler is None and (
        (etl_minutes is not None and etl_minutes > 0)
        or (monitoring_minutes is not None and monitoring_minutes > 0)
    ):
        start_scheduler(force=True)
    if _scheduler is not None:
        if etl_minutes is not None:
            if etl_minutes > 0:
                _scheduler.add_job(
                    _scheduled_etl_job,
                    "interval",
                    minutes=etl_minutes,
                    id="scheduled_etl",
                    replace_existing=True,
                )
            elif _scheduler.get_job("scheduled_etl"):
                _scheduler.remove_job("scheduled_etl")
        if monitoring_minutes is not None:
            if monitoring_minutes > 0:
                _scheduler.add_job(
                    _scheduled_monitoring_job,
                    "interval",
                    minutes=monitoring_minutes,
                    id="scheduled_monitoring",
                    replace_existing=True,
                )
            elif _scheduler.get_job("scheduled_monitoring"):
                _scheduler.remove_job("scheduled_monitoring")
    return get_scheduler_status()


def get_scheduler_status() -> Dict[str, Any]:
    if _scheduler is None:
        return {"running": False, "jobs": []}
    jobs: List[Dict[str, Any]] = [
        {
            "id": j.id,
            "next_run_time": j.next_run_time.isoformat() if j.next_run_time else None,
        }
        for j in _scheduler.get_jobs()
    ]
    return {"running": bool(_scheduler.running), "jobs": jobs}
