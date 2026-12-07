"""Runtime configurable thresholds, Ollama, storage mode, and APScheduler intervals."""

from typing import Any, Dict

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import redact_uri_credentials
from app.models.setting import SystemSetting
from app.models.user import User
from app.services.activity_service import record_activity
from app.services.scheduler_service import configure_schedule_intervals, get_scheduler_status


def get_runtime_settings(db: Session) -> Dict[str, Any]:
    env = get_settings()
    drift_t, psi_t, perf_t = env.DRIFT_SHARE_THRESHOLD, env.PSI_THRESHOLD, env.PERFORMANCE_DROP_THRESHOLD

    row = db.query(SystemSetting).filter(SystemSetting.key == "monitoring_thresholds").first()
    if row and isinstance(row.value_json, dict):
        drift_t = float(row.value_json.get("drift_share_threshold", drift_t))
        psi_t = float(row.value_json.get("psi_threshold", psi_t))
        perf_t = float(row.value_json.get("performance_drop_threshold", perf_t))

    storage_backend = env.STORAGE_BACKEND
    s_row = db.query(SystemSetting).filter(SystemSetting.key == "storage_config").first()
    if s_row and isinstance(s_row.value_json, dict):
        storage_backend = str(s_row.value_json.get("storage_backend", storage_backend))

    from app.services.assistant_service import check_ollama_availability

    return {
        "app_name": env.APP_NAME,
        "environment": env.APP_ENV,
        "database_dialect": "sqlite" if env.DATABASE_URL.startswith("sqlite") else "postgresql",
        "storage_backend": storage_backend,
        "s3_bucket_configured": bool(env.AWS_S3_BUCKET),
        "mlflow_tracking_uri": redact_uri_credentials(env.MLFLOW_TRACKING_URI),
        "drift_share_threshold": drift_t,
        "psi_threshold": psi_t,
        "performance_drop_threshold": perf_t,
        "scheduler": get_scheduler_status(),
        "ollama": check_ollama_availability(db),
    }


def update_runtime_settings(db: Session, updates: Dict[str, Any], actor: User) -> Dict[str, Any]:
    env = get_settings()
    if any(
        updates.get(k) is not None
        for k in ("drift_share_threshold", "psi_threshold", "performance_drop_threshold")
    ):
        row = db.query(SystemSetting).filter(SystemSetting.key == "monitoring_thresholds").first()
        cur = dict(row.value_json) if row else {
            "drift_share_threshold": env.DRIFT_SHARE_THRESHOLD,
            "psi_threshold": env.PSI_THRESHOLD,
            "performance_drop_threshold": env.PERFORMANCE_DROP_THRESHOLD,
        }
        for k in ("drift_share_threshold", "psi_threshold", "performance_drop_threshold"):
            if updates.get(k) is not None:
                cur[k] = float(updates[k])
        if row:
            row.value_json = cur
        else:
            row = SystemSetting(key="monitoring_thresholds", value_json=cur, description="Monitoring thresholds")
        db.add(row)

    if any(updates.get(k) is not None for k in ("ollama_enabled", "ollama_base_url", "ollama_model")):
        row = db.query(SystemSetting).filter(SystemSetting.key == "ollama_config").first()
        cur = dict(row.value_json) if row else {
            "enabled": env.OLLAMA_ENABLED,
            "base_url": env.OLLAMA_BASE_URL,
            "model": env.OLLAMA_MODEL,
        }
        if updates.get("ollama_enabled") is not None:
            cur["enabled"] = bool(updates["ollama_enabled"])
        if updates.get("ollama_base_url") is not None:
            cur["base_url"] = str(updates["ollama_base_url"]).strip()
        if updates.get("ollama_model") is not None:
            cur["model"] = str(updates["ollama_model"]).strip()
        if row:
            row.value_json = cur
        else:
            row = SystemSetting(key="ollama_config", value_json=cur, description="Ollama LLM config")
        db.add(row)

    if updates.get("storage_backend") is not None:
        row = db.query(SystemSetting).filter(SystemSetting.key == "storage_config").first()
        val = {"storage_backend": updates["storage_backend"]}
        if row:
            row.value_json = val
        else:
            row = SystemSetting(key="storage_config", value_json=val, description="Storage mode")
        db.add(row)

    if any(
        updates.get(k) is not None
        for k in ("scheduled_etl_interval_minutes", "scheduled_monitoring_interval_minutes")
    ):
        configure_schedule_intervals(
            etl_minutes=updates.get("scheduled_etl_interval_minutes"),
            monitoring_minutes=updates.get("scheduled_monitoring_interval_minutes"),
        )

    db.commit()
    record_activity(
        db,
        action="SETTINGS_UPDATED",
        category="settings",
        description="Updated platform monitoring, scheduler, or assistant configuration",
        user=actor,
        metadata={k: v for k, v in updates.items() if v is not None},
    )
    return get_runtime_settings(db)
