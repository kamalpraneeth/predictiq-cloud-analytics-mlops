"""Health, liveness, readiness, startup probes, cgroup telemetry, and Prometheus metrics."""

import os
import platform
import shutil
import threading
import time
from datetime import datetime, timezone
from typing import Any, Dict, Optional

from fastapi import APIRouter, Depends, Response, status
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.config import get_settings
from app.core.database import engine, get_db
from app.core.metrics import (
    APP_HEALTH_GAUGE,
    CONTAINER_MEMORY_MB_GAUGE,
    DB_POOL_CHECKED_OUT_GAUGE,
    HTTP_ERROR_COUNT,
    HTTP_REQUEST_COUNT,
    MODEL_ALERTS_OPEN_GAUGE,
    PROCESS_RSS_MB_GAUGE,
    render_prometheus_metrics,
)
from app.core.security import redact_uri_credentials
from app.core.storage import get_storage_health
from app.models.dataset import Dataset
from app.models.etl_run import ETLRun
from app.models.ml_run import MLModelRun
from app.models.mlops_governance import ModelAlert
from app.models.monitoring import MonitoringReport
from app.models.user import User
from app.services.email_service import get_email_provider_status
from app.services.scheduler_service import get_scheduler_status

router = APIRouter(tags=["Health & Telemetry"])
_PROCESS_STARTED_AT = time.monotonic()
_STARTUP_COMPLETE = True
_STARTUP_PHASE = "ready"
_STARTUP_ERROR: Optional[str] = None
_STARTUP_EVENT = threading.Event()
_STARTUP_EVENT.set()


def set_startup_status(complete: bool, phase: str = "ready", error: Optional[str] = None) -> None:
    """Update runtime bootstrap readiness state for /health/startup and /health/ready probes."""
    global _STARTUP_COMPLETE, _STARTUP_PHASE, _STARTUP_ERROR
    _STARTUP_COMPLETE = bool(complete)
    _STARTUP_PHASE = phase
    _STARTUP_ERROR = error
    if _STARTUP_COMPLETE:
        _STARTUP_EVENT.set()
    else:
        _STARTUP_EVENT.clear()


def is_startup_complete() -> bool:
    return _STARTUP_COMPLETE


def wait_for_startup(timeout: float = 20.0) -> bool:
    if _STARTUP_COMPLETE:
        return True
    return _STARTUP_EVENT.wait(timeout=timeout)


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
    return None


def _read_cgroup_int(paths: tuple[str, ...]) -> Optional[int]:
    for path in paths:
        try:
            with open(path, "r", encoding="utf-8") as fh:
                raw = fh.read().strip()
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


def _read_cgroup_memory_stat_mb() -> Dict[str, Optional[float]]:
    """Read cgroup v2 memory.stat breakdown (anon, file, kernel, slab) in MB."""
    wanted = ("anon", "file", "inactive_file", "kernel", "slab")
    out: Dict[str, Optional[float]] = {k: None for k in wanted}
    for path in ("/sys/fs/cgroup/memory.stat", "/sys/fs/cgroup/memory/memory.stat"):
        try:
            with open(path, "r", encoding="utf-8") as fh:
                for line in fh:
                    parts = line.split()
                    if len(parts) == 2 and parts[0] in out:
                        out[parts[0]] = round(int(parts[1]) / 1048576.0, 1)
            return out
        except (OSError, ValueError):
            continue
    return out


def _read_proc_memory_breakdown_mb() -> Dict[str, Optional[float]]:
    """Read synchronized Linux /proc/self/status and smaps_rollup (VmRSS, RssAnon, RssFile, PSS, USS)."""
    out: Dict[str, Optional[float]] = {
        "vm_rss_mb": None,
        "rss_anon_mb": None,
        "rss_file_mb": None,
        "rss_shmem_mb": None,
        "pss_mb": None,
        "uss_mb": None,
    }
    try:
        with open("/proc/self/status", "r", encoding="utf-8") as fh:
            for line in fh:
                if line.startswith("VmRSS:"):
                    out["vm_rss_mb"] = round(int(line.split()[1]) / 1024.0, 1)
                elif line.startswith("RssAnon:"):
                    out["rss_anon_mb"] = round(int(line.split()[1]) / 1024.0, 1)
                elif line.startswith("RssFile:"):
                    out["rss_file_mb"] = round(int(line.split()[1]) / 1024.0, 1)
                elif line.startswith("RssShmem:"):
                    out["rss_shmem_mb"] = round(int(line.split()[1]) / 1024.0, 1)
    except (OSError, ValueError):
        pass
    try:
        priv_clean = 0
        priv_dirty = 0
        with open("/proc/self/smaps_rollup", "r", encoding="utf-8") as fh:
            for line in fh:
                if line.startswith("Pss:"):
                    out["pss_mb"] = round(int(line.split()[1]) / 1024.0, 1)
                elif line.startswith("Private_Clean:"):
                    priv_clean = int(line.split()[1])
                elif line.startswith("Private_Dirty:"):
                    priv_dirty = int(line.split()[1])
        if priv_clean or priv_dirty:
            out["uss_mb"] = round((priv_clean + priv_dirty) / 1024.0, 1)
    except (OSError, ValueError):
        pass
    if out["vm_rss_mb"] is None:
        out["vm_rss_mb"] = _read_process_rss_mb()
    return out


def _read_synchronized_memory_snapshot() -> Dict[str, Any]:
    """Sample process RSS/PSS/USS and Linux cgroup memory counters together in a single snapshot."""
    ts = datetime.now(timezone.utc).isoformat()
    proc = _read_proc_memory_breakdown_mb()
    cgroup = _read_container_memory_mb()
    cstat = _read_cgroup_memory_stat_mb()
    rss = proc["vm_rss_mb"]
    cg_cur = cgroup["current_mb"]
    delta = round(rss - cg_cur, 1) if (rss is not None and cg_cur is not None) else None
    return {
        "sampled_at": ts,
        "process_rss_mb": rss,
        "process_pss_mb": proc["pss_mb"],
        "process_uss_mb": proc["uss_mb"],
        "process_rss_anon_mb": proc["rss_anon_mb"],
        "process_rss_file_mb": proc["rss_file_mb"],
        "process_rss_shmem_mb": proc["rss_shmem_mb"],
        "container_memory_mb": cg_cur,
        "container_memory_peak_mb": cgroup["peak_mb"],
        "container_memory_limit_mb": cgroup["limit_mb"],
        "cgroup_anon_mb": cstat["anon"],
        "cgroup_file_mb": cstat["file"],
        "cgroup_inactive_file_mb": cstat["inactive_file"],
        "cgroup_kernel_mb": cstat["kernel"],
        "rss_minus_cgroup_mb": delta,
        "accounting_note": (
            "Linux VmRSS counts all resident pages mapped into the process (including shared read-only "
            "libraries/overlayfs file pages), whereas cgroup v2 memory.current tracks pages charged to this "
            "container cgroup (anon + container file cache + kernel). When shared base-image pages are "
            "charged outside the container cgroup or reclaimed from clean page cache, VmRSS can exceed "
            "container memory.current while USS/cgroup anon reflects true private heap consumption."
        ),
    }


def _read_db_pool_stats() -> Dict[str, Any]:
    pool = getattr(engine, "pool", None)
    stats: Dict[str, Any] = {"pool_class": type(pool).__name__ if pool else "unknown"}
    for attr in ("size", "checkedin", "checkedout", "overflow"):
        fn = getattr(pool, attr, None)
        if callable(fn):
            try:
                stats[attr] = int(fn())
            except Exception:
                pass
    if "checkedout" in stats:
        DB_POOL_CHECKED_OUT_GAUGE.set(stats["checkedout"])
    return stats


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
        "version": settings.APP_VERSION,
        "environment": settings.APP_ENV,
        "startup_complete": _STARTUP_COMPLETE,
        "startup_phase": _STARTUP_PHASE,
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }


@router.get("/health/live")
def liveness_check() -> Dict[str, Any]:
    """Kubernetes liveness probe: confirms event loop & process responsiveness."""
    return {
        "status": "alive",
        "uptime_seconds": round(time.monotonic() - _PROCESS_STARTED_AT, 1),
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }


@router.get("/health/startup")
def startup_check() -> Response:
    """Kubernetes startup probe: confirms background bootstrap & DB connectivity are ready."""
    if not _STARTUP_COMPLETE:
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content={
                "status": "starting",
                "phase": _STARTUP_PHASE,
                "database": "initializing",
                "timestamp": datetime.now(timezone.utc).isoformat(),
            },
        )
    db_ok = True
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
    except Exception:
        db_ok = False
    payload = {
        "status": "started" if db_ok else "starting",
        "phase": _STARTUP_PHASE,
        "database": "connected" if db_ok else "unavailable",
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }
    code = status.HTTP_200_OK if db_ok else status.HTTP_503_SERVICE_UNAVAILABLE
    return JSONResponse(status_code=code, content=payload)


@router.get("/health/ready")
def readiness_check() -> Response:
    settings = get_settings()
    if not _STARTUP_COMPLETE:
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content={
                "status": "starting",
                "phase": _STARTUP_PHASE,
                "database": "initializing",
                "storage_backend": settings.STORAGE_BACKEND,
                "mlflow_tracking_uri": redact_uri_credentials(settings.MLFLOW_TRACKING_URI),
                "scheduler": get_scheduler_status(),
                "timestamp": datetime.now(timezone.utc).isoformat(),
            },
        )
    db_ok = True
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
    except Exception:
        db_ok = False

    APP_HEALTH_GAUGE.set(1 if db_ok else 0)
    payload = {
        "status": "ready" if db_ok else "degraded",
        "phase": _STARTUP_PHASE,
        "database": "connected" if db_ok else "error",
        "storage_backend": settings.STORAGE_BACKEND,
        "mlflow_tracking_uri": redact_uri_credentials(settings.MLFLOW_TRACKING_URI),
        "scheduler": get_scheduler_status(),
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }
    code = status.HTTP_200_OK if db_ok else status.HTTP_503_SERVICE_UNAVAILABLE
    return JSONResponse(status_code=code, content=payload)


@router.get("/metrics", include_in_schema=False)
def prometheus_metrics() -> Response:
    rss = _read_process_rss_mb()
    if rss is not None:
        PROCESS_RSS_MB_GAUGE.set(rss)
    cgroup = _read_container_memory_mb()
    if cgroup["current_mb"] is not None:
        CONTAINER_MEMORY_MB_GAUGE.set(cgroup["current_mb"])
    _read_db_pool_stats()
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

    mem_snap = _read_synchronized_memory_snapshot()
    rss_mb = mem_snap["process_rss_mb"]
    if rss_mb is not None:
        PROCESS_RSS_MB_GAUGE.set(rss_mb)
    if mem_snap["container_memory_mb"] is not None:
        CONTAINER_MEMORY_MB_GAUGE.set(mem_snap["container_memory_mb"])

    open_alerts = db.query(ModelAlert).filter(ModelAlert.status == "open").count()
    MODEL_ALERTS_OPEN_GAUGE.set(open_alerts)

    return {
        "status": "healthy" if db_ok else "degraded",
        "version": settings.APP_VERSION,
        "environment": settings.APP_ENV,
        "python_version": platform.python_version(),
        "os_platform": platform.platform(),
        "database_dialect": "sqlite" if settings.DATABASE_URL.startswith("sqlite") else "postgresql",
        "database_connected": db_ok,
        "database_pool": _read_db_pool_stats(),
        "storage_backend": settings.STORAGE_BACKEND,
        "storage": get_storage_health(),
        "email": get_email_provider_status(),
        "mlflow_tracking_uri": redact_uri_credentials(settings.MLFLOW_TRACKING_URI),
        "mlflow_artifact_root": settings.MLFLOW_ARTIFACT_ROOT,
        "otel_enabled": settings.OTEL_ENABLED,
        "uptime_seconds": round(time.monotonic() - _PROCESS_STARTED_AT, 1),
        "process_rss_mb": rss_mb,
        "container_memory_mb": mem_snap["container_memory_mb"],
        "container_memory_peak_mb": mem_snap["container_memory_peak_mb"],
        "container_memory_limit_mb": mem_snap["container_memory_limit_mb"],
        "memory_accounting": mem_snap,
        "disk_free_mb": round(usage.free / 1048576.0, 1),
        "disk_used_pct": round((usage.used / max(usage.total, 1)) * 100.0, 1),
        "http_requests_total": req_total,
        "http_errors_total": err_total,
        "open_model_alerts": open_alerts,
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
