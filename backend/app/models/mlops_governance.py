"""Advanced MLOps ORM models: feature versioning, model degradation alerts, and inference telemetry."""

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from sqlalchemy import JSON, Boolean, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class FeatureSetVersion(Base):
    __tablename__ = "feature_set_versions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    organization_id: Mapped[Optional[int]] = mapped_column(Integer, index=True, nullable=True)
    task_type: Mapped[str] = mapped_column(String(50), index=True, nullable=False)
    version: Mapped[str] = mapped_column(String(32), nullable=False)
    schema_hash: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    features_json: Mapped[List[str]] = mapped_column(JSON, nullable=False)
    transformations_json: Mapped[Dict[str, Any]] = mapped_column(JSON, nullable=False)
    stats_json: Mapped[Optional[Dict[str, Any]]] = mapped_column(JSON, nullable=True)
    dataset_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("datasets.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )


class ModelAlert(Base):
    __tablename__ = "model_alerts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    organization_id: Mapped[Optional[int]] = mapped_column(Integer, index=True, nullable=True)
    task_type: Mapped[str] = mapped_column(String(50), index=True, nullable=False)
    model_run_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("ml_model_runs.id", ondelete="SET NULL"), nullable=True
    )
    monitoring_report_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("monitoring_reports.id", ondelete="SET NULL"), nullable=True
    )
    alert_type: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    severity: Mapped[str] = mapped_column(String(20), default="warning", nullable=False)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    metrics_json: Mapped[Optional[Dict[str, Any]]] = mapped_column(JSON, nullable=True)
    status: Mapped[str] = mapped_column(String(30), default="open", nullable=False, index=True)
    acknowledged_by_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )
    resolved_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)


class InferenceLog(Base):
    __tablename__ = "inference_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    organization_id: Mapped[Optional[int]] = mapped_column(Integer, index=True, nullable=True)
    task_type: Mapped[str] = mapped_column(String(50), index=True, nullable=False)
    model_run_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("ml_model_runs.id", ondelete="SET NULL"), nullable=True, index=True
    )
    mode: Mapped[str] = mapped_column(String(20), default="single", nullable=False)
    latency_ms: Mapped[float] = mapped_column(Float, nullable=False)
    prediction_value: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    confidence_score: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    skew_detected: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    skew_details_json: Mapped[Optional[Dict[str, Any]]] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )
