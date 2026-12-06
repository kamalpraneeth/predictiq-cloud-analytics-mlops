"""Model drift, PSI/KS/Wasserstein monitoring, and retraining alert history ORM model."""

from datetime import datetime, timezone
from typing import Any, Dict, Optional

from sqlalchemy import JSON, Boolean, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class MonitoringReport(Base):
    __tablename__ = "monitoring_reports"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    task_type: Mapped[str] = mapped_column(String(50), nullable=False, index=True)
    organization_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True, index=True)
    model_run_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("ml_model_runs.id", ondelete="SET NULL"), nullable=True
    )
    reference_rows: Mapped[int] = mapped_column(Integer, nullable=False)
    current_rows: Mapped[int] = mapped_column(Integer, nullable=False)
    dataset_drift_detected: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    drifted_features_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    total_features_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    drift_share: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    drift_threshold: Mapped[float] = mapped_column(Float, default=0.30, nullable=False)
    avg_psi: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    retraining_recommended: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    recommendation_reason: Mapped[str] = mapped_column(Text, nullable=False)
    feature_drift_json: Mapped[Dict[str, Any]] = mapped_column(JSON, nullable=False)
    prediction_drift_json: Mapped[Optional[Dict[str, Any]]] = mapped_column(
        JSON, nullable=True
    )
    performance_summary_json: Mapped[Optional[Dict[str, Any]]] = mapped_column(
        JSON, nullable=True
    )
    report_html_key: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )
