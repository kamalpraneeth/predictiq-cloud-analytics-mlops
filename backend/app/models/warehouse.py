"""Dimensional Star Schema Data Warehouse ORM models."""

from datetime import date
from typing import Optional

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class DimDate(Base):
    __tablename__ = "dim_date"

    date_key: Mapped[int] = mapped_column(Integer, primary_key=True)
    full_date: Mapped[date] = mapped_column(Date, unique=True, index=True, nullable=False)
    year: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    quarter: Mapped[int] = mapped_column(Integer, nullable=False)
    month: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    month_name: Mapped[str] = mapped_column(String(20), nullable=False)
    week_of_year: Mapped[int] = mapped_column(Integer, nullable=False)
    day_of_month: Mapped[int] = mapped_column(Integer, nullable=False)
    day_of_week: Mapped[int] = mapped_column(Integer, nullable=False)
    day_name: Mapped[str] = mapped_column(String(20), nullable=False)
    is_weekend: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_month_end: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


class DimRegion(Base):
    __tablename__ = "dim_region"

    region_key: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    region_name: Mapped[str] = mapped_column(String(100), unique=True, index=True, nullable=False)
    market_tier: Mapped[str] = mapped_column(String(50), default="Core", nullable=False)


class DimProduct(Base):
    __tablename__ = "dim_product"

    product_key: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    product_id: Mapped[str] = mapped_column(String(100), unique=True, index=True, nullable=False)
    product_name: Mapped[str] = mapped_column(String(255), nullable=False)
    category: Mapped[str] = mapped_column(String(100), index=True, nullable=False)
    standard_unit_price: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    standard_unit_cost: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)


class DimCustomer(Base):
    __tablename__ = "dim_customer"

    customer_key: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    customer_id: Mapped[str] = mapped_column(String(100), unique=True, index=True, nullable=False)
    region_key: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("dim_region.region_key", ondelete="SET NULL"), nullable=True
    )
    plan_tier: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    contract_type: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    rfm_segment: Mapped[Optional[str]] = mapped_column(String(80), nullable=True, index=True)
    churn_risk_tier: Mapped[Optional[str]] = mapped_column(String(30), nullable=True)
    is_synthetic: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


class FactSales(Base):
    __tablename__ = "fact_sales"
    __table_args__ = (
        CheckConstraint("quantity >= 0", name="ck_fact_sales_qty_nonneg"),
        CheckConstraint("unit_price >= 0", name="ck_fact_sales_price_nonneg"),
        Index("ix_fact_sales_date_region_prod", "date_key", "region_key", "product_key"),
    )

    sales_key: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    dataset_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("datasets.id", ondelete="CASCADE"), nullable=False, index=True
    )
    order_id: Mapped[str] = mapped_column(String(100), unique=True, index=True, nullable=False)
    date_key: Mapped[int] = mapped_column(
        Integer, ForeignKey("dim_date.date_key"), nullable=False, index=True
    )
    customer_key: Mapped[int] = mapped_column(
        Integer, ForeignKey("dim_customer.customer_key"), nullable=False, index=True
    )
    product_key: Mapped[int] = mapped_column(
        Integer, ForeignKey("dim_product.product_key"), nullable=False, index=True
    )
    region_key: Mapped[int] = mapped_column(
        Integer, ForeignKey("dim_region.region_key"), nullable=False, index=True
    )
    quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    unit_price: Mapped[float] = mapped_column(Float, nullable=False)
    discount_pct: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    revenue: Mapped[float] = mapped_column(Float, nullable=False)
    cost: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    profit: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    payment_method: Mapped[str] = mapped_column(String(50), default="Invoice", nullable=False)
    is_outlier: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_synthetic: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
