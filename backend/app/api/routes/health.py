"""Health, readiness, system telemetry, and Prometheus metrics endpoints."""

import os
import platform
import shutil
import time
from datetime import datetime, timezone
from typing import Any, Dict, Optional

from fastapi import APIRouter, Depends, Response
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.config import get_settings
from app.core.database import get_db
from app.core.metrics import (
    APP_HEALTH_GAUGE,
    HTTP_ERROR_COUNT,
    HTTP_REQUEST_COUNT,
    render_prometheus_metrics,
)
from app.core.security import redact_uri_credentials
from app.models.dataset import Dataset
from app.models.etl_run import ETLRun
from app.models.ml_run import MLModelRun
from app.models.monitoring import MonitoringReport
from app.models.user import User
from app.services.scheduler_service import get_scheduler_status

router = APIRouter(tags=["Health & Telemetry"])
_PROCESS_STARTED_AT = time.monotonic()


def _read_process_rss_mb() -> Optional[float]:
    """Read current RSS memory cross-platform without external psutil dependency."""
    try:
        with open("/proc/self/status", "r", encoding="utf-8") as fh:
            for line in fh:
                if line.startswith("VmRSS:"):
                    kb = int(line.split()[1])
                    return round(kb / 1024.0, 1)
    except OSError:
        pass
    if os.name == "nt":
        try:
            import ctypes
            import ctypes.wintypes

            k32 = ctypes.windll.kernel32
            psapi = ctypes.windll.psapi
            k32.OpenProcess.restype = ctypes.wintypes.HANDLE
            h = k32.OpenProcess(0x1010, False, os.getpid())

            class _PMC(ctypes.Structure):
                _fields_ = [
                    ("cb", ctypes.wintypes.DWORD),
                    ("PageFaultCount", ctypes.wintypes.DWORD),
                    ("PeakWorkingSetSize", ctypes.c_size_t),
                    ("WorkingSetSize", ctypes.c_size_t),
                    ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
                    ("QuotaPagedPoolUsage", ctypes.c_size_t),
                    ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
                    ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
                    ("PagefileUsage", ctypes.c_size_t),
                    ("PeakPagefileUsage", ctypes.c_size_t),
                ]

            p = _PMC()
            p.cb = ctypes.sizeof(p)
            if psapi.GetProcessMemoryInfo(h, ctypes.byref(p), p.cb):
                return round(p.WorkingSetSize / 1048576.0, 1)
        except Exception:
            return None


def _read_cgroup_int(paths: tuple[str, ...]) -> Optional[int]:
    for path in paths:
        try:
            raw = open(path, "r", encoding="utf-8").read().strip()
            if raw and raw != "max":
                val = int(raw)
                if 0 < val < (1 << 50):
                    return val
        except (OSError, ValueError):
            continue
    return None


def _read_container_memory_mb() -> Dict[str, Optional[float]]:
    """Read Linux cgroup v2/v1 container total memory usage, peak, and limit."""
    cur = _read_cgroup_int(
        ("/sys/fs/cgroup/memory.current", "/sys/fs/cgroup/memory/memory.usage_in_bytes")
    )
    peak = _read_cgroup_int(
        ("/sys/fs/cgroup/memory.peak", "/sys/fs/cgroup/memory/memory.max_usage_in_bytes")
    )
    limit = _read_cgroup_int(
        ("/sys/fs/cgroup/memory.max", "/sys/fs/cgroup/memory/memory.limit_in_bytes")
    )
    return {
        "current_mb": round(cur / 1048576.0, 1) if cur is not None else None,
        "peak_mb": round(peak / 1048576.0, 1) if peak is not None else None,
        "limit_mb": round(limit / 1048576.0, 1) if limit is not None else None,
    }
    return None


def _read_cgroup_int(paths: tuple[str, ...]) -> Optional[int]:
    for path in paths:
        try:
            raw = open(path, "r", encoding="utf-8").read().strip()
            if raw and raw != "max":
                val = int(raw)
                if 0 < val < (1 << 50):
                    return val
        except (OSError, ValueError):
            continue
    return None


def _read_container_memory_mb() -> Dict[str, Optional[float]]:
    """Read Linux cgroup v2/v1 container total memory usage, peak, and limit."""
    cur = _read_cgroup_int(
        ("/sys/fs/cgroup/memory.current", "/sys/fs/cgroup/memory/memory.usage_in_bytes")
    )
    peak = _read_cgroup_int(
        ("/sys/fs/cgroup/memory.peak", "/sys/fs/cgroup/memory/memory.max_usage_in_bytes")
    )
    limit = _read_cgroup_int(
        ("/sys/fs/cgroup/memory.max", "/sys/fs/cgroup/memory/memory.limit_in_bytes")
    )
    return {
        "current_mb": round(cur / 1048576.0, 1) if cur is not None else None,
        "peak_mb": round(peak / 1048576.0, 1) if peak is not None else None,
        "limit_mb": round(limit / 1048576.0, 1) if limit is not None else None,
    }


def _sum_counter_samples(counter: Any) -> int:
    total = 0
    for metric in counter.collect():
        for sample in metric.samples:
            if sample.name.endswith("_total"):
                total += int(sample.value)
    return total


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
    try:
        db.execute(text("SELECT 1"))
    except Exception:
        db_ok = False

    APP_HEALTH_GAUGE.set(1 if db_ok else 0)
    return {
        "status": "ready" if db_ok else "degraded",
        "database": "connected" if db_ok else "error",
        "storage_backend": settings.STORAGE_BACKEND,
        "mlflow_tracking_uri": redact_uri_credentials(settings.MLFLOW_TRACKING_URI),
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

    usage = shutil.disk_usage(settings.data_dir_path)
    req_total = _sum_counter_samples(HTTP_REQUEST_COUNT)
    err_total = _sum_counter_samples(HTTP_ERROR_COUNT)

    cgroup_mem = _read_container_memory_mb()

    return {
        "status": "healthy" if db_ok else "degraded",
        "environment": settings.APP_ENV,
        "python_version": platform.python_version(),
        "os_platform": platform.platform(),
        "database_dialect": "sqlite" if settings.DATABASE_URL.startswith("sqlite") else "postgresql",
        "database_connected": db_ok,
        "storage_backend": settings.STORAGE_BACKEND,
        "mlflow_tracking_uri": redact_uri_credentials(settings.MLFLOW_TRACKING_URI),
        "uptime_seconds": round(time.monotonic() - _PROCESS_STARTED_AT, 1),
        "process_rss_mb": _read_process_rss_mb(),
        "container_memory_mb": cgroup_mem["current_mb"],
        "container_memory_peak_mb": cgroup_mem["peak_mb"],
        "container_memory_limit_mb": cgroup_mem["limit_mb"],
        "disk_free_mb": round(usage.free / 1048576.0, 1),
        "disk_used_pct": round((usage.used / max(usage.total, 1)) * 100.0, 1),
        "http_requests_total": req_total,
        "http_errors_total": err_total,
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
