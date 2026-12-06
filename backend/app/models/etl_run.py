"""ETL execution history, incremental load metrics, and lineage ORM model."""

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from sqlalchemy import JSON, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class ETLRun(Base):
    __tablename__ = "etl_runs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    dataset_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("datasets.id", ondelete="CASCADE"), nullable=False, index=True
    )
    organization_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True, index=True)
    triggered_by_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    trigger_mode: Mapped[str] = mapped_column(String(30), default="manual", nullable=False)
    load_mode: Mapped[str] = mapped_column(String(30), default="incremental", nullable=False)
    status: Mapped[str] = mapped_column(String(50), default="pending", nullable=False)
    rows_in: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    rows_out: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    rows_inserted: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    duplicates_removed: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    missing_imputed: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    outliers_flagged: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    retry_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    features_engineered: Mapped[Optional[List[str]]] = mapped_column(JSON, nullable=True)
    quality_score_before: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    quality_score_after: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    duration_ms: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    lineage_json: Mapped[Optional[Dict[str, Any]]] = mapped_column(JSON, nullable=True)
    steps_log_json: Mapped[Optional[List[Dict[str, Any]]]] = mapped_column(
        JSON, nullable=True
    )
    error_message: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )
    completed_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
