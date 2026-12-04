"""Operational ML analytics tables for customer churn and transaction anomaly telemetry."""

from datetime import datetime
from typing import Optional

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class CustomerChurnRecord(Base):
    __tablename__ = "customer_churn_records"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    dataset_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("datasets.id", ondelete="CASCADE"), nullable=False, index=True
    )
    customer_id: Mapped[str] = mapped_column(String(100), unique=True, index=True, nullable=False)
    region: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    plan_tier: Mapped[str] = mapped_column(String(50), nullable=False)
    contract_type: Mapped[str] = mapped_column(String(50), nullable=False)
    payment_method: Mapped[str] = mapped_column(String(80), default="Electronic Check", nullable=False)
    tenure_months: Mapped[int] = mapped_column(Integer, nullable=False)
    monthly_charges: Mapped[float] = mapped_column(Float, nullable=False)
    total_charges: Mapped[float] = mapped_column(Float, nullable=False)
    support_tickets: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    login_frequency_30d: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    payment_delay_days: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    auto_pay: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    churned: Mapped[int] = mapped_column(Integer, nullable=False)
    predicted_churn_prob: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    predicted_churn_label: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    risk_tier: Mapped[Optional[str]] = mapped_column(String(30), nullable=True)
    is_synthetic: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


class AnomalyTransaction(Base):
    __tablename__ = "anomaly_transactions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    dataset_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("datasets.id", ondelete="CASCADE"), nullable=False, index=True
    )
    transaction_id: Mapped[str] = mapped_column(String(100), unique=True, index=True, nullable=False)
    timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    customer_id: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    category: Mapped[str] = mapped_column(String(100), nullable=False)
    region: Mapped[str] = mapped_column(String(100), nullable=False)
    amount: Mapped[float] = mapped_column(Float, nullable=False)
    quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    hour_of_day: Mapped[int] = mapped_column(Integer, nullable=False)
    velocity_24h: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    distance_from_home_km: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    anomaly_score: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    is_anomaly: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    ground_truth_anomaly: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    is_synthetic: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
