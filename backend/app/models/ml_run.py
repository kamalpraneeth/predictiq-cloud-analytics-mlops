"""ML model training job, experiment tracking, registry, and rollback ORM model."""

from datetime import datetime, timezone
from typing import Any, Dict, Optional

from sqlalchemy import JSON, Boolean, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class MLModelRun(Base):
    __tablename__ = "ml_model_runs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    job_id: Mapped[str] = mapped_column(String(64), unique=True, index=True, nullable=False)
    task_type: Mapped[str] = mapped_column(String(50), nullable=False, index=True)
    algorithm: Mapped[str] = mapped_column(String(100), nullable=False)
    dataset_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("datasets.id", ondelete="SET NULL"), nullable=True
    )
    dataset_version: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    status: Mapped[str] = mapped_column(String(30), default="queued", nullable=False)
    progress_pct: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    mlflow_run_id: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    mlflow_experiment_id: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    artifact_path: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    artifact_sha256: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    artifact_storage_key: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    organization_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True, index=True)
    feature_set_version: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    lifecycle_stage: Mapped[str] = mapped_column(String(32), default="candidate", nullable=False)
    promotion_gate_passed: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    promotion_gate_json: Mapped[Optional[Dict[str, Any]]] = mapped_column(JSON, nullable=True)
    model_card_json: Mapped[Optional[Dict[str, Any]]] = mapped_column(JSON, nullable=True)
    training_schema_json: Mapped[Optional[Dict[str, Any]]] = mapped_column(JSON, nullable=True)
    hpo_summary_json: Mapped[Optional[Dict[str, Any]]] = mapped_column(JSON, nullable=True)
    approved_by_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    hyperparameters_json: Mapped[Optional[Dict[str, Any]]] = mapped_column(
        JSON, nullable=True
    )
    metrics_json: Mapped[Optional[Dict[str, Any]]] = mapped_column(JSON, nullable=True)
    primary_metric_name: Mapped[str] = mapped_column(String(50), default="score", nullable=False)
    primary_metric_value: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    feature_importance_json: Mapped[Optional[Dict[str, Any]]] = mapped_column(
        JSON, nullable=True
    )
    extra_payload_json: Mapped[Optional[Dict[str, Any]]] = mapped_column(
        JSON, nullable=True
    )
    is_champion: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    model_version: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    rolled_back_from_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    training_duration_sec: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    trained_by_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    error_message: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )
    completed_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
