"""Idempotent ETL execution populating Star Schema Warehouse and ML analytical tables."""

from __future__ import annotations

import hashlib
import time
import uuid
from datetime import date, datetime, timezone
from typing import TYPE_CHECKING, Dict, Optional

from sqlalchemy.orm import Session

if TYPE_CHECKING:
    import pandas as pd

from app.core.exceptions import ValidationError
from app.core.metrics import ETL_DURATION, ETL_FAILURES
from app.core.storage import build_tenant_storage_key, get_storage_adapter
from app.models.analytics_record import AnomalyTransaction, CustomerChurnRecord
from app.models.etl_run import ETLRun
from app.models.user import User
from app.models.warehouse import (
    DimCustomer,
    DimDate,
    DimProduct,
    DimRegion,
    FactSales,
)
from app.services.activity_service import record_activity
from app.services.dataset_service import get_dataset_or_404, load_dataset_dataframe
from app.services.tenant_scope import make_tenant_key

MONTH_NAMES = [
    "", "January", "February", "March", "April", "May", "June",
    "July", "August", "September", "October", "November", "December",
]
DAY_NAMES = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]


def _date_key(d: date) -> int:
    return d.year * 10000 + d.month * 100 + d.day


def _load_star_schema_sales(
    db: Session,
    dataset_id: int,
    cleaned_df: pd.DataFrame,
    is_synthetic: bool,
    load_mode: str,
    organization_id: Optional[int] = None,
) -> int:
    """Idempotently load retail transactions into dim_* and fact_sales tables."""
    import pandas as pd

    required = {"order_id", "order_date", "customer_id", "product", "revenue"}
    if not required.issubset(set(cleaned_df.columns)):
        return 0

    if load_mode == "full":
        db.query(FactSales).filter(FactSales.dataset_id == dataset_id).delete()
        db.flush()

    # Upsert DimDate
    existing_dates = {r[0] for r in db.query(DimDate.date_key).all()}
    unique_dates = pd.to_datetime(cleaned_df["order_date"]).dt.date.unique()
    for d in unique_dates:
        dk = _date_key(d)
        if dk not in existing_dates:
            next_day = pd.Timestamp(d) + pd.Timedelta(days=1)
            db.add(
                DimDate(
                    date_key=dk,
                    full_date=d,
                    year=d.year,
                    quarter=(d.month - 1) // 3 + 1,
                    month=d.month,
                    month_name=MONTH_NAMES[d.month],
                    week_of_year=int(d.isocalendar().week),
                    day_of_month=d.day,
                    day_of_week=d.weekday(),
                    day_name=DAY_NAMES[d.weekday()],
                    is_weekend=d.weekday() >= 5,
                    is_month_end=next_day.month != d.month,
                )
            )
            existing_dates.add(dk)

    # Upsert DimRegion
    region_map: Dict[str, int] = {
        r.region_name: r.region_key for r in db.query(DimRegion).all()
    }
    regions_series = (
        cleaned_df["region"].astype(str) if "region" in cleaned_df.columns else pd.Series(["Global"])
    )
    for reg in regions_series.unique():
        if reg not in region_map:
            obj = DimRegion(
                region_name=reg,
                market_tier="Primary" if reg in ("North America", "Europe") else "Growth",
            )
            db.add(obj)
            db.flush()
            region_map[reg] = obj.region_key

    # Upsert DimProduct (namespaced by organization for non-synthetic uploads to avoid collisions)
    product_map: Dict[str, int] = {
        p.product_id: p.product_key for p in db.query(DimProduct).all()
    }
    for _, row in cleaned_df.drop_duplicates(subset=["product"]).iterrows():
        raw_pid = row.get("product_id")
        base_pid = (
            str(raw_pid)
            if pd.notna(raw_pid) and str(raw_pid).strip()
            else f"PRD-{hashlib.sha256(str(row['product']).encode('utf-8')).hexdigest()[:8].upper()}"
        )
        pid = make_tenant_key(organization_id, base_pid, is_synthetic=is_synthetic)
        if pid not in product_map:
            obj = DimProduct(
                product_id=pid,
                product_name=str(row["product"]),
                category=str(row.get("category", "General")),
                standard_unit_price=float(row.get("unit_price", row["revenue"])),
                standard_unit_cost=float(row.get("cost", 0.0)) / max(int(row.get("quantity", 1)), 1)
                if "cost" in cleaned_df.columns and pd.notna(row.get("cost"))
                else 0.0,
            )
            db.add(obj)
            db.flush()
            product_map[pid] = obj.product_key

    # Upsert DimCustomer (namespaced by organization for non-synthetic uploads)
    customer_map: Dict[str, int] = {
        c.customer_id: c.customer_key for c in db.query(DimCustomer).all()
    }
    new_customers = []
    for _, row in cleaned_df.drop_duplicates(subset=["customer_id"]).iterrows():
        cid = make_tenant_key(organization_id, str(row["customer_id"]), is_synthetic=is_synthetic)
        reg = str(row.get("region", "Global"))
        if cid not in customer_map:
            new_customers.append(
                DimCustomer(
                    customer_id=cid,
                    region_key=region_map.get(reg),
                    is_synthetic=is_synthetic,
                )
            )
            customer_map[cid] = -1
    if new_customers:
        db.add_all(new_customers)
        db.flush()
        for obj in new_customers:
            customer_map[obj.customer_id] = obj.customer_key

    # Incremental check against existing order_ids (namespaced per org & dataset for tenant uploads)
    existing_orders = {r[0] for r in db.query(FactSales.order_id).all()}
    new_facts = []
    for _, row in cleaned_df.iterrows():
        oid = make_tenant_key(
            organization_id,
            str(row["order_id"]),
            is_synthetic=is_synthetic,
            dataset_id=dataset_id,
        )
        if oid in existing_orders:
            continue
        existing_orders.add(oid)
        d = pd.to_datetime(row["order_date"]).date()
        raw_pid = row.get("product_id")
        base_pid = (
            str(raw_pid)
            if pd.notna(raw_pid) and str(raw_pid).strip()
            else f"PRD-{hashlib.sha256(str(row['product']).encode('utf-8')).hexdigest()[:8].upper()}"
        )
        pid = make_tenant_key(organization_id, base_pid, is_synthetic=is_synthetic)
        cid = make_tenant_key(organization_id, str(row["customer_id"]), is_synthetic=is_synthetic)
        reg = str(row.get("region", "Global"))
        has_cost = "cost" in cleaned_df.columns and pd.notna(row.get("cost"))
        has_profit = "profit" in cleaned_df.columns and pd.notna(row.get("profit"))
        new_facts.append(
            FactSales(
                dataset_id=dataset_id,
                order_id=oid,
                date_key=_date_key(d),
                customer_key=customer_map[cid],
                product_key=product_map[pid],
                region_key=region_map[reg],
                quantity=int(row.get("quantity", 1)),
                unit_price=float(row.get("unit_price", row["revenue"])),
                discount_pct=float(row.get("discount_pct", 0.0)),
                revenue=float(row["revenue"]),
                cost=float(row["cost"]) if has_cost else None,
                profit=float(row["profit"]) if has_profit else None,
                payment_method=str(row.get("payment_method", "Invoice")),
                is_outlier=bool(row.get("is_outlier", False)),
                is_synthetic=is_synthetic,
            )
        )

    if new_facts:
        db.bulk_save_objects(new_facts)
    return len(new_facts)


def _persist_operational_tables(
    db: Session,
    dataset_id: int,
    dataset_type: str,
    cleaned_df: pd.DataFrame,
    is_synthetic: bool,
    load_mode: str,
    organization_id: Optional[int] = None,
) -> int:
    import pandas as pd

    if dataset_type == "retail_transactions":
        return _load_star_schema_sales(
            db, dataset_id, cleaned_df, is_synthetic, load_mode, organization_id=organization_id
        )

    if dataset_type == "customer_churn":
        required = {"customer_id", "tenure_months", "monthly_charges", "churned"}
        if not required.issubset(set(cleaned_df.columns)):
            return 0
        if load_mode == "full":
            db.query(CustomerChurnRecord).filter(
                CustomerChurnRecord.dataset_id == dataset_id
            ).delete()
            db.flush()
        existing = {r[0] for r in db.query(CustomerChurnRecord.customer_id).all()}
        region_map = {r.region_name: r.region_key for r in db.query(DimRegion).all()}
        dim_cust_by_id = {c.customer_id: c for c in db.query(DimCustomer).all()}
        new_rows = []
        new_dim_customers = []
        for _, r in cleaned_df.iterrows():
            cid = make_tenant_key(
                organization_id, str(r["customer_id"]), is_synthetic=is_synthetic
            )
            if cid in existing:
                continue
            existing.add(cid)
            plan_tier = str(r.get("plan_tier", "Growth"))
            contract_type = str(r.get("contract_type", "Month-to-Month"))
            new_rows.append(
                CustomerChurnRecord(
                    dataset_id=dataset_id,
                    customer_id=cid,
                    region=str(r.get("region", "Global")),
                    plan_tier=plan_tier,
                    contract_type=contract_type,
                    payment_method=str(r.get("payment_method", "Electronic Check")),
                    tenure_months=int(r["tenure_months"]),
                    monthly_charges=float(r["monthly_charges"]),
                    total_charges=float(
                        r.get("total_charges", float(r["monthly_charges"]) * int(r["tenure_months"]))
                    ),
                    support_tickets=int(r.get("support_tickets", 0)),
                    login_frequency_30d=int(r.get("login_frequency_30d", 10)),
                    payment_delay_days=int(r.get("payment_delay_days", 0)),
                    auto_pay=bool(r.get("auto_pay", True)),
                    churned=int(r["churned"]),
                    is_synthetic=is_synthetic,
                )
            )
            dc = dim_cust_by_id.get(cid)
            if dc:
                dc.plan_tier = plan_tier
                dc.contract_type = contract_type
            else:
                reg = str(r.get("region", "Global"))
                if reg not in region_map:
                    reg_obj = DimRegion(region_name=reg)
                    db.add(reg_obj)
                    db.flush()
                    region_map[reg] = reg_obj.region_key
                new_dc = DimCustomer(
                    customer_id=cid,
                    region_key=region_map[reg],
                    plan_tier=plan_tier,
                    contract_type=contract_type,
                    is_synthetic=is_synthetic,
                )
                dim_cust_by_id[cid] = new_dc
                new_dim_customers.append(new_dc)
        if new_dim_customers:
            db.bulk_save_objects(new_dim_customers)
        if new_rows:
            db.bulk_save_objects(new_rows)
        return len(new_rows)

    if dataset_type == "anomaly_transactions":
        required = {"transaction_id", "amount", "quantity"}
        if not required.issubset(set(cleaned_df.columns)):
            return 0
        if load_mode == "full":
            db.query(AnomalyTransaction).filter(
                AnomalyTransaction.dataset_id == dataset_id
            ).delete()
            db.flush()
        existing = {r[0] for r in db.query(AnomalyTransaction.transaction_id).all()}
        new_rows = []
        for _, r in cleaned_df.iterrows():
            tid = make_tenant_key(
                organization_id,
                str(r["transaction_id"]),
                is_synthetic=is_synthetic,
                dataset_id=dataset_id,
            )
            if tid in existing:
                continue
            existing.add(tid)
            ts = pd.to_datetime(r.get("timestamp", datetime.now(timezone.utc)), utc=True)
            new_rows.append(
                AnomalyTransaction(
                    dataset_id=dataset_id,
                    transaction_id=tid,
                    timestamp=ts.to_pydatetime(),
                    customer_id=str(r.get("customer_id", "CUST-0000")),
                    category=str(r.get("category", "General")),
                    region=str(r.get("region", "Global")),
                    amount=float(r["amount"]),
                    quantity=int(r["quantity"]),
                    hour_of_day=int(r.get("hour_of_day", ts.hour)),
                    velocity_24h=int(r.get("velocity_24h", 1)),
                    distance_from_home_km=float(r.get("distance_from_home_km", 0.0)),
                    ground_truth_anomaly=(
                        int(r["ground_truth_anomaly"])
                        if "ground_truth_anomaly" in cleaned_df.columns
                        and pd.notna(r.get("ground_truth_anomaly"))
                        else None
                    ),
                    is_synthetic=is_synthetic,
                )
            )
        if new_rows:
            db.bulk_save_objects(new_rows)
        return len(new_rows)
    return 0


def execute_etl_for_dataset(
    db: Session,
    dataset_id: int,
    *,
    user: Optional[User] = None,
    trigger_mode: str = "manual",
    load_mode: str = "incremental",
    max_retries: int = 2,
) -> ETLRun:
    dataset = get_dataset_or_404(db, dataset_id)
    etl_run = ETLRun(
        dataset_id=dataset.id,
        organization_id=user.organization_id if user else dataset.organization_id,
        triggered_by_id=user.id if user else None,
        trigger_mode=trigger_mode,
        load_mode=load_mode,
        status="running",
        started_at=datetime.now(timezone.utc),
    )
    db.add(etl_run)
    db.commit()
    db.refresh(etl_run)

    start_timer = time.perf_counter()
    last_exc: Optional[Exception] = None

    for attempt in range(max_retries):
        try:
            from data_engineering.etl import run_etl_pipeline

            raw_df, _ = load_dataset_dataframe(dataset, prefer_cleaned=False)
            if raw_df.empty:
                raise ValidationError("Cannot execute ETL on an empty dataset.")

            cleaned_df, summary = run_etl_pipeline(raw_df, dataset_type=dataset.dataset_type)
            cleaned_bytes = cleaned_df.to_csv(index=False).encode("utf-8")

            storage = get_storage_adapter()
            cleaned_key = build_tenant_storage_key(
                dataset.organization_id,
                "processed",
                f"{dataset.id}_{dataset.version}_{uuid.uuid4().hex[:8]}_cleaned.csv",
                is_synthetic=dataset.is_synthetic,
            )
            storage.save_bytes(cleaned_key, cleaned_bytes)

            rows_inserted = _persist_operational_tables(
                db,
                dataset_id=dataset.id,
                dataset_type=dataset.dataset_type,
                cleaned_df=cleaned_df,
                is_synthetic=dataset.is_synthetic,
                load_mode=load_mode,
                organization_id=dataset.organization_id,
            )

            dataset.cleaned_storage_key = cleaned_key
            dataset.row_count = summary["rows_out"]
            dataset.column_count = int(len(cleaned_df.columns))
            dataset.quality_score = summary["quality_score_after"]
            dataset.quality_report_json = summary["quality_after"]
            dataset.schema_columns_json = [
                {"name": str(c), "dtype": str(cleaned_df[c].dtype)} for c in cleaned_df.columns
            ]
            dataset.status = "cleaned"
            db.add(dataset)

            etl_run.status = "completed"
            etl_run.rows_in = summary["rows_in"]
            etl_run.rows_out = summary["rows_out"]
            etl_run.rows_inserted = rows_inserted
            etl_run.duplicates_removed = summary["duplicates_removed"]
            etl_run.missing_imputed = summary["missing_imputed"]
            etl_run.outliers_flagged = summary["outliers_flagged"]
            etl_run.retry_count = attempt
            etl_run.features_engineered = summary["features_engineered"]
            etl_run.quality_score_before = summary["quality_score_before"]
            etl_run.quality_score_after = summary["quality_score_after"]
            etl_run.duration_ms = summary["duration_ms"]
            etl_run.lineage_json = {
                "dataset_id": dataset.id,
                "dataset_version": dataset.version,
                "parent_dataset_id": dataset.parent_dataset_id,
                "raw_storage_key": dataset.raw_storage_key,
                "cleaned_storage_key": cleaned_key,
                "warehouse_target": (
                    "fact_sales + dim_*"
                    if dataset.dataset_type == "retail_transactions"
                    else dataset.dataset_type
                ),
            }
            etl_run.steps_log_json = summary["steps_log"]
            etl_run.completed_at = datetime.now(timezone.utc)
            db.add(etl_run)
            db.commit()
            from app.services.analytics_service import invalidate_analytics_cache

            invalidate_analytics_cache()
            db.refresh(etl_run)

            ETL_DURATION.labels(dataset.dataset_type).observe(time.perf_counter() - start_timer)
            record_activity(
                db,
                action="ETL_COMPLETED",
                category="etl",
                description=(
                    f"ETL ({load_mode}) on '{dataset.name}' [{dataset.version}]: "
                    f"{etl_run.rows_in}->{etl_run.rows_out} rows, inserted={rows_inserted}, "
                    f"quality {etl_run.quality_score_before}%->{etl_run.quality_score_after}%"
                ),
                user=user,
                metadata={"dataset_id": dataset.id, "etl_run_id": etl_run.id},
            )
            return etl_run
        except ValidationError:
            raise
        except Exception as exc:
            last_exc = exc
            db.rollback()

    ETL_FAILURES.labels(dataset.dataset_type).inc()
    etl_run = db.query(ETLRun).filter(ETLRun.id == etl_run.id).first() or etl_run
    etl_run.status = "failed"
    etl_run.retry_count = max_retries
    etl_run.error_message = str(last_exc)
    etl_run.completed_at = datetime.now(timezone.utc)
    db.add(etl_run)
    db.commit()
    raise last_exc or RuntimeError("ETL execution failed")
