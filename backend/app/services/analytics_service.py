"""Star-schema BI dashboards, dynamic filtering, cohort retention, and EDA service."""

from __future__ import annotations

from datetime import date
import gc
import threading
import time
from typing import TYPE_CHECKING, Any, Callable, Dict, List, Optional, Tuple

from sqlalchemy import case, func
from sqlalchemy.orm import Session

if TYPE_CHECKING:
    import pandas as pd

from analytics.sql_warehouse_queries import STAR_SCHEMA_QUERIES, run_named_warehouse_query
from app.core.config import get_settings
from app.models.activity_log import ActivityLog
from app.models.analytics_record import CustomerChurnRecord
from app.models.ml_run import MLModelRun
from app.models.prediction import PredictionResult
from app.models.user import User
from app.models.warehouse import (
    DimCustomer,
    DimDate,
    DimProduct,
    DimRegion,
    FactSales,
)
from app.services.tenant_scope import (
    filter_org_scoped_query,
    resolve_scoped_dataset_ids,
    strip_tenant_key_prefix,
)


_CACHE_LOCK = threading.RLock()
_CACHE_GENERATION = 0
_ANALYTICS_CACHE: Dict[Tuple[Any, ...], Tuple[float, Any]] = {}
_ANALYTICS_CACHE_TTL_SEC = 15.0
_ANALYTICS_CACHE_MAX_ENTRIES = 24


def invalidate_analytics_cache() -> None:
    """Invalidate cached BI/dashboard payloads after ETL, dataset, or ML writes."""
    global _CACHE_GENERATION
    with _CACHE_LOCK:
        _CACHE_GENERATION += 1
        _ANALYTICS_CACHE.clear()


def _cached_analytics(
    db: Session, name: str, params: Tuple[Any, ...], loader: Callable[[], Any]
) -> Any:
    bind = db.get_bind()
    bind_key = str(getattr(bind, "url", id(bind)))
    now = time.monotonic()
    with _CACHE_LOCK:
        gen = _CACHE_GENERATION
        cache_key = (bind_key, gen, name, params)
        hit = _ANALYTICS_CACHE.get(cache_key)
        if hit is not None and (now - hit[0]) < _ANALYTICS_CACHE_TTL_SEC:
            return hit[1]

    result = loader()

    with _CACHE_LOCK:
        if _CACHE_GENERATION == gen:
            expired = [k for k, v in _ANALYTICS_CACHE.items() if (now - v[0]) >= _ANALYTICS_CACHE_TTL_SEC]
            for ek in expired:
                _ANALYTICS_CACHE.pop(ek, None)
            if len(_ANALYTICS_CACHE) >= _ANALYTICS_CACHE_MAX_ENTRIES:
                oldest_key = min(_ANALYTICS_CACHE, key=lambda k: _ANALYTICS_CACHE[k][0])
                _ANALYTICS_CACHE.pop(oldest_key, None)
            _ANALYTICS_CACHE[(bind_key, gen, name, params)] = (time.monotonic(), result)
    return result


def _load_filtered_star_sales(
    db: Session,
    *,
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
    region: Optional[str] = None,
    category: Optional[str] = None,
    product: Optional[str] = None,
    customer_segment: Optional[str] = None,
    subscription_type: Optional[str] = None,
    dataset_ids: Optional[List[int]] = None,
) -> pd.DataFrame:
    import pandas as pd

    if dataset_ids is not None and len(dataset_ids) == 0:
        return pd.DataFrame()
    query = (
        db.query(
            FactSales.order_id,
            FactSales.quantity,
            FactSales.unit_price,
            FactSales.discount_pct,
            FactSales.revenue,
            FactSales.cost,
            FactSales.profit,
            FactSales.payment_method,
            FactSales.is_outlier,
            FactSales.is_synthetic,
            DimDate.full_date.label("order_date"),
            DimDate.year,
            DimDate.quarter,
            DimDate.month,
            DimRegion.region_name.label("region"),
            DimProduct.product_name.label("product"),
            DimProduct.category,
            DimCustomer.customer_id,
            DimCustomer.rfm_segment,
            DimCustomer.plan_tier,
        )
        .join(DimDate, FactSales.date_key == DimDate.date_key)
        .join(DimRegion, FactSales.region_key == DimRegion.region_key)
        .join(DimProduct, FactSales.product_key == DimProduct.product_key)
        .join(DimCustomer, FactSales.customer_key == DimCustomer.customer_key)
    )

    if dataset_ids is not None:
        query = query.filter(FactSales.dataset_id.in_(dataset_ids))
    if start_date:
        query = query.filter(DimDate.full_date >= start_date)
    if end_date:
        query = query.filter(DimDate.full_date <= end_date)
    if region and region != "All":
        query = query.filter(DimRegion.region_name == region)
    if category and category != "All":
        query = query.filter(DimProduct.category == category)
    if product and product != "All":
        query = query.filter(DimProduct.product_name == product)
    if customer_segment and customer_segment != "All":
        query = query.filter(DimCustomer.rfm_segment == customer_segment)
    if subscription_type and subscription_type != "All":
        query = query.filter(DimCustomer.plan_tier == subscription_type)

    rows = query.all()
    if not rows:
        return pd.DataFrame()
    cols = [col["name"] for col in query.column_descriptions]
    df = pd.DataFrame.from_records(rows, columns=cols)
    df["order_id"] = df["order_id"].map(strip_tenant_key_prefix)
    df["customer_id"] = df["customer_id"].map(strip_tenant_key_prefix)
    return df


def get_filter_options(
    db: Session,
    *,
    sales_dataset_ids: Optional[List[int]] = None,
    churn_dataset_ids: Optional[List[int]] = None,
) -> Dict[str, List[str]]:
    def _compute() -> Dict[str, List[str]]:
        if sales_dataset_ids is None and churn_dataset_ids is None:
            categories = [r[0] for r in db.query(DimProduct.category).distinct().order_by(DimProduct.category).all()]
            products = [r[0] for r in db.query(DimProduct.product_name).distinct().order_by(DimProduct.product_name).all()]
            regions = [r[0] for r in db.query(DimRegion.region_name).distinct().order_by(DimRegion.region_name).all()]
            segments = [
                r[0]
                for r in db.query(DimCustomer.rfm_segment)
                .filter(DimCustomer.rfm_segment.isnot(None))
                .distinct()
                .order_by(DimCustomer.rfm_segment)
                .all()
            ]
            subscriptions = [
                r[0]
                for r in db.query(DimCustomer.plan_tier)
                .filter(DimCustomer.plan_tier.isnot(None))
                .distinct()
                .order_by(DimCustomer.plan_tier)
                .all()
            ]
            return {
                "categories": categories,
                "products": products,
                "regions": regions,
                "customer_segments": segments,
                "subscription_types": subscriptions,
            }

        categories: List[str] = []
        products: List[str] = []
        regions_set: set[str] = set()
        segments_set: set[str] = set()
        subs_set: set[str] = set()

        if sales_dataset_ids:
            categories = [
                r[0]
                for r in db.query(DimProduct.category)
                .join(FactSales, FactSales.product_key == DimProduct.product_key)
                .filter(FactSales.dataset_id.in_(sales_dataset_ids))
                .distinct()
                .order_by(DimProduct.category)
                .all()
            ]
            products = [
                r[0]
                for r in db.query(DimProduct.product_name)
                .join(FactSales, FactSales.product_key == DimProduct.product_key)
                .filter(FactSales.dataset_id.in_(sales_dataset_ids))
                .distinct()
                .order_by(DimProduct.product_name)
                .all()
            ]
            regions_set.update(
                r[0]
                for r in db.query(DimRegion.region_name)
                .join(FactSales, FactSales.region_key == DimRegion.region_key)
                .filter(FactSales.dataset_id.in_(sales_dataset_ids))
                .distinct()
                .all()
            )
            segments_set.update(
                r[0]
                for r in db.query(DimCustomer.rfm_segment)
                .join(FactSales, FactSales.customer_key == DimCustomer.customer_key)
                .filter(
                    FactSales.dataset_id.in_(sales_dataset_ids),
                    DimCustomer.rfm_segment.isnot(None),
                )
                .distinct()
                .all()
            )
            subs_set.update(
                r[0]
                for r in db.query(DimCustomer.plan_tier)
                .join(FactSales, FactSales.customer_key == DimCustomer.customer_key)
                .filter(
                    FactSales.dataset_id.in_(sales_dataset_ids),
                    DimCustomer.plan_tier.isnot(None),
                )
                .distinct()
                .all()
            )

        if churn_dataset_ids:
            regions_set.update(
                r[0]
                for r in db.query(CustomerChurnRecord.region)
                .filter(CustomerChurnRecord.dataset_id.in_(churn_dataset_ids))
                .distinct()
                .all()
            )
            subs_set.update(
                r[0]
                for r in db.query(CustomerChurnRecord.plan_tier)
                .filter(CustomerChurnRecord.dataset_id.in_(churn_dataset_ids))
                .distinct()
                .all()
            )

        return {
            "categories": categories,
            "products": products,
            "regions": sorted(regions_set),
            "customer_segments": sorted(segments_set),
            "subscription_types": sorted(subs_set),
        }

    cache_key = (
        tuple(sorted(sales_dataset_ids)) if sales_dataset_ids is not None else None,
        tuple(sorted(churn_dataset_ids)) if churn_dataset_ids is not None else None,
    )
    return _cached_analytics(db, "filter_options", cache_key, _compute)


def _compute_monthly_growth_metrics(
    df: pd.DataFrame, *, reporting_cutoff_date: Optional[date] = None
) -> Tuple[pd.DataFrame, Dict[str, Any]]:
    """Aggregate monthly revenue using an explicit reporting cutoff date (zero day-count heuristics)."""
    import pandas as pd

    if df.empty:
        return pd.DataFrame(columns=["month_label", "revenue", "profit", "orders", "active_days", "is_completed_month"]), {
            "completed_mom_growth_pct": None,
            "yoy_growth_pct": None,
            "latest_completed_month": None,
            "prior_completed_month": None,
            "partial_month": None,
            "reporting_cutoff_date": reporting_cutoff_date.isoformat() if reporting_cutoff_date else None,
            "completed_through_date": None,
            "growth_basis": "insufficient_completed_periods",
        }

    work = df.copy()
    work["order_dt"] = pd.to_datetime(work["order_date"])
    work["order_day"] = work["order_dt"].dt.date

    cutoff_dt = (
        reporting_cutoff_date
        or get_settings().reporting_cutoff_date_parsed
        or work["order_day"].max()
    )
    work = work[work["order_day"] <= cutoff_dt].copy()
    if work.empty:
        return pd.DataFrame(columns=["month_label", "revenue", "profit", "orders", "active_days", "is_completed_month"]), {
            "completed_mom_growth_pct": None,
            "yoy_growth_pct": None,
            "latest_completed_month": None,
            "prior_completed_month": None,
            "partial_month": None,
            "reporting_cutoff_date": cutoff_dt.isoformat(),
            "completed_through_date": None,
            "growth_basis": "insufficient_completed_periods",
        }

    cutoff_month_end = (pd.Timestamp(cutoff_dt) + pd.offsets.MonthEnd(0)).date()
    if cutoff_dt >= cutoff_month_end:
        completed_cutoff_end = cutoff_month_end
    else:
        completed_cutoff_end = (pd.Timestamp(cutoff_dt).replace(day=1) - pd.Timedelta(days=1)).date()

    min_data_dt = work["order_day"].min()
    first_period = pd.Period(min_data_dt, freq="M")

    work["month_label"] = work["order_dt"].dt.to_period("M").astype(str)
    monthly = (
        work.groupby("month_label", as_index=False)
        .agg(
            revenue=("revenue", "sum"),
            profit=("profit", "sum"),
            orders=("order_id", "nunique"),
            active_days=("order_day", "nunique"),
        )
        .sort_values("month_label")
        .reset_index(drop=True)
    )

    def _is_completed_period(label: str) -> bool:
        per = pd.Period(label, freq="M")
        m_end = per.end_time.date()
        if m_end > completed_cutoff_end:
            return False
        if per == first_period and min_data_dt.day > 1:
            return False
        return True

    monthly["is_completed_month"] = monthly["month_label"].apply(_is_completed_period)
    completed = monthly[monthly["is_completed_month"]].copy()
    completed_by_label = {
        str(row["month_label"]): float(row["revenue"]) for _, row in completed.iterrows()
    }

    completed_mom_pct: Optional[float] = None
    yoy_pct: Optional[float] = None
    latest_comp_label: Optional[str] = None
    prior_comp_label: Optional[str] = None
    latest_comp_rev: Optional[float] = None

    if not completed.empty:
        latest_row = completed.iloc[-1]
        latest_comp_label = str(latest_row["month_label"])
        latest_comp_rev = float(latest_row["revenue"])
        curr_period = pd.Period(latest_comp_label, freq="M")

        adj_prev_label = str(curr_period - 1)
        if adj_prev_label in completed_by_label:
            prev_rev = completed_by_label[adj_prev_label]
            prior_comp_label = adj_prev_label
            if prev_rev > 0:
                completed_mom_pct = round(((latest_comp_rev - prev_rev) / prev_rev) * 100.0, 2)

        py_label = str(curr_period - 12)
        if py_label in completed_by_label:
            py_rev = completed_by_label[py_label]
            if py_rev > 0:
                yoy_pct = round(((latest_comp_rev - py_rev) / py_rev) * 100.0, 2)

    partial_month: Optional[Dict[str, Any]] = None
    cutoff_period_label = pd.Period(cutoff_dt, freq="M").strftime("%Y-%m")
    if cutoff_dt < cutoff_month_end:
        trailing = monthly[monthly["month_label"] == cutoff_period_label]
        if not trailing.empty:
            last_any = trailing.iloc[-1]
            last_rev = float(last_any["revenue"])
            vs_comp = (
                round(((last_rev - latest_comp_rev) / latest_comp_rev) * 100.0, 2)
                if (latest_comp_rev is not None and latest_comp_rev > 0)
                else None
            )
            partial_month = {
                "month": str(last_any["month_label"]),
                "active_days": int(last_any["active_days"]),
                "cutoff_day": int(cutoff_dt.day),
                "revenue": round(last_rev, 2),
                "vs_latest_completed_pct": vs_comp,
            }

    return monthly, {
        "completed_mom_growth_pct": completed_mom_pct,
        "yoy_growth_pct": yoy_pct,
        "latest_completed_month": latest_comp_label,
        "prior_completed_month": prior_comp_label,
        "partial_month": partial_month,
        "reporting_cutoff_date": cutoff_dt.isoformat(),
        "completed_through_date": completed_cutoff_end.isoformat(),
        "growth_basis": (
            "explicit_reporting_cutoff_date"
            if completed_mom_pct is not None
            else "insufficient_completed_periods"
        ),
    }


def get_executive_dashboard(
    db: Session,
    *,
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
    reporting_cutoff_date: Optional[date] = None,
    region: Optional[str] = None,
    category: Optional[str] = None,
    product: Optional[str] = None,
    customer_segment: Optional[str] = None,
    subscription_type: Optional[str] = None,
    organization_id: Optional[int] = None,
    only_synthetic: bool = False,
    dataset_id: Optional[int] = None,
    user: Optional[User] = None,
) -> Dict[str, Any]:
    sales_ds_ids, is_private = resolve_scoped_dataset_ids(
        db,
        organization_id=organization_id,
        dataset_type="retail_transactions" if dataset_id is None else None,
        dataset_id=dataset_id,
        only_synthetic=only_synthetic,
        user=user,
    )
    churn_ds_ids, _ = resolve_scoped_dataset_ids(
        db,
        organization_id=organization_id,
        dataset_type="customer_churn",
        only_synthetic=only_synthetic,
        user=user,
    )
    cache_params = (
        start_date,
        end_date,
        reporting_cutoff_date,
        region,
        category,
        product,
        customer_segment,
        subscription_type,
        organization_id,
        only_synthetic,
        dataset_id,
        tuple(sorted(sales_ds_ids)) if sales_ds_ids is not None else None,
        tuple(sorted(churn_ds_ids)) if churn_ds_ids is not None else None,
        is_private,
    )
    return _cached_analytics(
        db,
        "executive_dashboard",
        cache_params,
        lambda: _compute_executive_dashboard(
            db,
            start_date=start_date,
            end_date=end_date,
            reporting_cutoff_date=reporting_cutoff_date,
            region=region,
            category=category,
            product=product,
            customer_segment=customer_segment,
            subscription_type=subscription_type,
            organization_id=organization_id,
            only_synthetic=only_synthetic,
            sales_dataset_ids=sales_ds_ids,
            churn_dataset_ids=churn_ds_ids,
            is_private=is_private,
        ),
    )


def _compute_executive_dashboard(
    db: Session,
    *,
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
    reporting_cutoff_date: Optional[date] = None,
    region: Optional[str] = None,
    category: Optional[str] = None,
    product: Optional[str] = None,
    customer_segment: Optional[str] = None,
    subscription_type: Optional[str] = None,
    organization_id: Optional[int] = None,
    only_synthetic: bool = False,
    sales_dataset_ids: Optional[List[int]] = None,
    churn_dataset_ids: Optional[List[int]] = None,
    is_private: bool = False,
) -> Dict[str, Any]:
    import pandas as pd

    options = get_filter_options(
        db, sales_dataset_ids=sales_dataset_ids, churn_dataset_ids=churn_dataset_ids
    )
    df = _load_filtered_star_sales(
        db,
        start_date=start_date,
        end_date=end_date,
        region=region,
        category=category,
        product=product,
        customer_segment=customer_segment,
        subscription_type=subscription_type,
        dataset_ids=sales_dataset_ids,
    )

    act_q = db.query(ActivityLog)
    if organization_id is not None:
        act_q = act_q.filter(ActivityLog.organization_id == organization_id)
    if only_synthetic:
        act_q = act_q.filter(ActivityLog.category.notin_(["security", "tenant"]))
    activities = act_q.order_by(ActivityLog.created_at.desc()).limit(12).all()
    activity_list = [
        {
            "id": a.id,
            "user_email": a.user_email,
            "action": a.action,
            "category": a.category,
            "description": a.description,
            "created_at": a.created_at.isoformat(),
        }
        for a in activities
    ]

    fc_q = filter_org_scoped_query(
        db,
        db.query(PredictionResult).filter(PredictionResult.task_type == "sales_forecasting"),
        PredictionResult,
        organization_id=organization_id,
        only_synthetic=only_synthetic,
        private_workspace=is_private,
    )
    latest_forecast = fc_q.order_by(PredictionResult.created_at.desc()).first()
    predicted_30d = (
        latest_forecast.summary_json.get("total_predicted_revenue")
        if latest_forecast and latest_forecast.summary_json
        else None
    )

    if churn_dataset_ids is not None and len(churn_dataset_ids) == 0:
        total_churn_rows, scored_count, avg_prob, high_risk_sum, avg_churned, has_synth_churn_int = (
            0, 0, None, 0, None, 0
        )
    else:
        churn_query = db.query(CustomerChurnRecord)
        if churn_dataset_ids is not None:
            churn_query = churn_query.filter(CustomerChurnRecord.dataset_id.in_(churn_dataset_ids))
        if region and region != "All":
            churn_query = churn_query.filter(CustomerChurnRecord.region == region)
        if subscription_type and subscription_type != "All":
            churn_query = churn_query.filter(CustomerChurnRecord.plan_tier == subscription_type)
        total_churn_rows, scored_count, avg_prob, high_risk_sum, avg_churned, has_synth_churn_int = (
            churn_query.with_entities(
                func.count(CustomerChurnRecord.id),
                func.count(CustomerChurnRecord.predicted_churn_prob),
                func.avg(CustomerChurnRecord.predicted_churn_prob),
                func.sum(
                    case(
                        (
                            (CustomerChurnRecord.predicted_churn_prob.isnot(None))
                            & (CustomerChurnRecord.risk_tier == "High"),
                            1,
                        ),
                        else_=0,
                    )
                ),
                func.avg(CustomerChurnRecord.churned),
                func.max(case((CustomerChurnRecord.is_synthetic.is_(True), 1), else_=0)),
            ).one()
        )

    churn_rate_pct: Optional[float] = None
    retention_rate_pct: Optional[float] = None
    high_risk_count = 0
    if total_churn_rows:
        if scored_count and avg_prob is not None:
            churn_rate_pct = round(float(avg_prob) * 100.0, 2)
            high_risk_count = int(high_risk_sum or 0)
        elif avg_churned is not None:
            churn_rate_pct = round(float(avg_churned) * 100.0, 2)
        if churn_rate_pct is not None:
            retention_rate_pct = round(100.0 - churn_rate_pct, 2)

    champ_q = filter_org_scoped_query(
        db,
        db.query(MLModelRun).filter(MLModelRun.is_champion.is_(True), MLModelRun.status == "completed"),
        MLModelRun,
        organization_id=organization_id,
        only_synthetic=only_synthetic,
        private_workspace=is_private,
    )
    champion_run = champ_q.order_by(MLModelRun.completed_at.desc()).first()
    champion_summary = (
        {
            "task_type": champion_run.task_type,
            "algorithm": champion_run.algorithm,
            "metric_name": champion_run.primary_metric_name,
            "metric_value": champion_run.primary_metric_value,
        }
        if champion_run
        else None
    )

    if sales_dataset_ids is None and churn_dataset_ids is None:
        reg_query = db.query(DimCustomer)
        if customer_segment and customer_segment != "All":
            reg_query = reg_query.filter(DimCustomer.rfm_segment == customer_segment)
        if subscription_type and subscription_type != "All":
            reg_query = reg_query.filter(DimCustomer.plan_tier == subscription_type)
        registered_customers_count = int(reg_query.count())
    else:
        reg_ids: set[str] = set()
        if not df.empty:
            reg_ids.update(df["customer_id"].astype(str).tolist())
        if churn_dataset_ids:
            cq_ids = db.query(CustomerChurnRecord.customer_id).filter(
                CustomerChurnRecord.dataset_id.in_(churn_dataset_ids)
            )
            if subscription_type and subscription_type != "All":
                cq_ids = cq_ids.filter(CustomerChurnRecord.plan_tier == subscription_type)
            reg_ids.update(strip_tenant_key_prefix(r[0]) for r in cq_ids.all())
        registered_customers_count = len(reg_ids)

    if df.empty:
        return {
            "filter_options": options,
            "has_synthetic_data": bool(has_synth_churn_int),
            "kpis": {
                "total_revenue": 0.0,
                "total_profit": None,
                "profit_margin_pct": None,
                "total_orders": 0,
                "total_customers": 0,
                "registered_customers_count": registered_customers_count,
                "repeat_buyers_count": 0,
                "average_order_value": 0.0,
                "revenue_growth_pct": 0.0,
                "completed_mom_growth_pct": None,
                "yoy_growth_pct": None,
                "latest_completed_month": None,
                "prior_completed_month": None,
                "partial_month": None,
                "reporting_cutoff_date": reporting_cutoff_date.isoformat() if reporting_cutoff_date else None,
                "completed_through_date": None,
                "growth_basis": "insufficient_completed_periods",
                "customer_churn_rate_pct": churn_rate_pct,
                "customer_retention_rate_pct": retention_rate_pct,
                "repeat_customer_rate_pct": 0.0,
                "repeat_rate_all_registered_pct": 0.0,
                "high_risk_customers_count": high_risk_count,
                "predicted_future_revenue_30d": predicted_30d,
                "champion_model_summary": champion_summary,
            },
            "monthly_sales_trends": [],
            "revenue_by_category": [],
            "revenue_by_region": [],
            "top_products": [],
            "recent_activities": activity_list,
        }

    total_rev = round(float(df["revenue"].sum()), 2)
    profit_available = df["profit"].notna().any()
    total_profit = round(float(df["profit"].dropna().sum()), 2) if profit_available else None
    margin_pct = (
        round((total_profit / total_rev) * 100.0, 2)
        if profit_available and total_profit is not None and total_rev > 0
        else None
    )
    total_orders = int(df["order_id"].nunique())
    total_customers = int(df["customer_id"].nunique())
    aov = round(total_rev / max(total_orders, 1), 2)

    orders_per_cust = df.groupby("customer_id")["order_id"].nunique()
    repeat_buyers_count = int((orders_per_cust > 1).sum()) if len(orders_per_cust) else 0
    repeat_rate = round(float((orders_per_cust > 1).mean()) * 100.0, 2) if len(orders_per_cust) else 0.0
    repeat_rate_all_reg = (
        round((repeat_buyers_count / registered_customers_count) * 100.0, 2)
        if registered_customers_count > 0
        else 0.0
    )

    monthly, growth_meta = _compute_monthly_growth_metrics(
        df, reporting_cutoff_date=reporting_cutoff_date or end_date
    )
    growth_pct = (
        float(growth_meta["completed_mom_growth_pct"])
        if growth_meta["completed_mom_growth_pct"] is not None
        else 0.0
    )

    by_category = (
        df.groupby("category", as_index=False)
        .agg(revenue=("revenue", "sum"), profit=("profit", "sum"), orders=("order_id", "nunique"))
        .sort_values("revenue", ascending=False)
    )
    by_region = (
        df.groupby("region", as_index=False)
        .agg(revenue=("revenue", "sum"), profit=("profit", "sum"), orders=("order_id", "nunique"))
        .sort_values("revenue", ascending=False)
    )
    top_products = (
        df.groupby(["product", "category"], as_index=False)
        .agg(revenue=("revenue", "sum"), units_sold=("quantity", "sum"), profit=("profit", "sum"))
        .sort_values("revenue", ascending=False)
        .head(10)
    )

    result = {
        "filter_options": options,
        "has_synthetic_data": bool(df["is_synthetic"].any()),
        "kpis": {
            "total_revenue": total_rev,
            "total_profit": total_profit,
            "profit_margin_pct": margin_pct,
            "total_orders": total_orders,
            "total_customers": total_customers,
            "registered_customers_count": registered_customers_count,
            "repeat_buyers_count": repeat_buyers_count,
            "average_order_value": aov,
            "revenue_growth_pct": growth_pct,
            "completed_mom_growth_pct": growth_meta["completed_mom_growth_pct"],
            "yoy_growth_pct": growth_meta["yoy_growth_pct"],
            "latest_completed_month": growth_meta["latest_completed_month"],
            "prior_completed_month": growth_meta["prior_completed_month"],
            "partial_month": growth_meta["partial_month"],
            "reporting_cutoff_date": growth_meta["reporting_cutoff_date"],
            "completed_through_date": growth_meta["completed_through_date"],
            "growth_basis": growth_meta["growth_basis"],
            "customer_churn_rate_pct": churn_rate_pct,
            "customer_retention_rate_pct": retention_rate_pct,
            "repeat_customer_rate_pct": repeat_rate,
            "repeat_rate_all_registered_pct": repeat_rate_all_reg,
            "high_risk_customers_count": high_risk_count,
            "predicted_future_revenue_30d": predicted_30d,
            "champion_model_summary": champion_summary,
        },
        "monthly_sales_trends": [
            {
                "month": r["month_label"],
                "revenue": round(float(r["revenue"]), 2),
                "profit": round(float(r["profit"]), 2) if pd.notna(r["profit"]) else 0.0,
                "orders": int(r["orders"]),
            }
            for _, r in monthly.iterrows()
        ],
        "revenue_by_category": [
            {
                "category": r["category"],
                "revenue": round(float(r["revenue"]), 2),
                "profit": round(float(r["profit"]), 2) if pd.notna(r["profit"]) else 0.0,
                "orders": int(r["orders"]),
            }
            for _, r in by_category.iterrows()
        ],
        "revenue_by_region": [
            {
                "region": r["region"],
                "revenue": round(float(r["revenue"]), 2),
                "profit": round(float(r["profit"]), 2) if pd.notna(r["profit"]) else 0.0,
                "orders": int(r["orders"]),
            }
            for _, r in by_region.iterrows()
        ],
        "top_products": [
            {
                "product": r["product"],
                "category": r["category"],
                "revenue": round(float(r["revenue"]), 2),
                "units_sold": int(r["units_sold"]),
                "profit": round(float(r["profit"]), 2) if pd.notna(r["profit"]) else 0.0,
            }
            for _, r in top_products.iterrows()
        ],
        "recent_activities": activity_list,
    }
    del df, monthly, by_category, by_region, top_products
    gc.collect()
    return result


def get_sales_analytics(
    db: Session,
    *,
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
    reporting_cutoff_date: Optional[date] = None,
    region: Optional[str] = None,
    category: Optional[str] = None,
    product: Optional[str] = None,
    organization_id: Optional[int] = None,
    only_synthetic: bool = False,
    dataset_id: Optional[int] = None,
    user: Optional[User] = None,
) -> Dict[str, Any]:
    sales_ds_ids, is_private = resolve_scoped_dataset_ids(
        db,
        organization_id=organization_id,
        dataset_type="retail_transactions" if dataset_id is None else None,
        dataset_id=dataset_id,
        only_synthetic=only_synthetic,
        user=user,
    )
    cache_params = (
        start_date,
        end_date,
        reporting_cutoff_date,
        region,
        category,
        product,
        organization_id,
        only_synthetic,
        dataset_id,
        tuple(sorted(sales_ds_ids)) if sales_ds_ids is not None else None,
        is_private,
    )
    return _cached_analytics(
        db,
        "sales_analytics",
        cache_params,
        lambda: _compute_sales_analytics(
            db,
            start_date=start_date,
            end_date=end_date,
            reporting_cutoff_date=reporting_cutoff_date,
            region=region,
            category=category,
            product=product,
            sales_dataset_ids=sales_ds_ids,
        ),
    )


def _compute_sales_analytics(
    db: Session,
    *,
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
    reporting_cutoff_date: Optional[date] = None,
    region: Optional[str] = None,
    category: Optional[str] = None,
    product: Optional[str] = None,
    sales_dataset_ids: Optional[List[int]] = None,
) -> Dict[str, Any]:
    import pandas as pd

    options = get_filter_options(db, sales_dataset_ids=sales_dataset_ids)
    df = _load_filtered_star_sales(
        db,
        start_date=start_date,
        end_date=end_date,
        region=region,
        category=category,
        product=product,
        dataset_ids=sales_dataset_ids,
    )
    if df.empty:
        return {
            "filter_options": options,
            "has_synthetic_data": False,
            "summary": {},
            "daily_series": [],
            "quarterly_trends": [],
            "yoy_comparison": [],
            "payment_method_mix": [],
            "category_margins": [],
            "warehouse_sql_reports": {},
        }

    df["order_dt"] = pd.to_datetime(df["order_date"])
    total_rev = float(df["revenue"].sum())
    profit_avail = df["profit"].notna().any()
    total_profit = float(df["profit"].dropna().sum()) if profit_avail else None
    margin_pct = (
        round((total_profit / total_rev) * 100.0, 2)
        if total_profit is not None and total_rev > 0
        else None
    )

    daily = (
        df.groupby("order_dt", as_index=False)
        .agg(revenue=("revenue", "sum"), profit=("profit", "sum"), orders=("order_id", "nunique"))
        .sort_values("order_dt")
    )
    daily["rolling_7d_revenue"] = daily["revenue"].rolling(7, min_periods=1).mean()

    df["quarter_label"] = df["order_dt"].dt.to_period("Q").astype(str)
    quarterly = (
        df.groupby("quarter_label", as_index=False)
        .agg(revenue=("revenue", "sum"), profit=("profit", "sum"), orders=("order_id", "nunique"))
        .sort_values("quarter_label")
    )

    # YoY check: only present when >= 2 distinct years share overlapping months
    yoy_rows = []
    if df["year"].nunique() >= 2:
        ym = df.groupby(["month", "year"], as_index=False)["revenue"].sum()
        piv = ym.pivot(index="month", columns="year", values="revenue").dropna()
        years_sorted = sorted(piv.columns)
        if len(years_sorted) >= 2:
            prev_y, curr_y = years_sorted[-2], years_sorted[-1]
            for m, row in piv.iterrows():
                yoy_rows.append(
                    {
                        "month": int(m),
                        "previous_year": int(prev_y),
                        "previous_revenue": round(float(row[prev_y]), 2),
                        "current_year": int(curr_y),
                        "current_revenue": round(float(row[curr_y]), 2),
                    }
                )

    payment_mix = (
        df.groupby("payment_method", as_index=False)
        .agg(revenue=("revenue", "sum"), orders=("order_id", "nunique"))
        .sort_values("revenue", ascending=False)
    )
    cat_margins = (
        df.groupby("category", as_index=False)
        .agg(
            revenue=("revenue", "sum"),
            profit=("profit", "sum"),
            avg_discount=("discount_pct", "mean"),
            units=("quantity", "sum"),
        )
        .sort_values("revenue", ascending=False)
    )

    sql_reports = {
        key: {
            "title": STAR_SCHEMA_QUERIES[key]["title"],
            "rows": run_named_warehouse_query(db, key, dataset_ids=sales_dataset_ids)[:20],
        }
        for key in ("monthly_revenue_running_total_moving_avg", "regional_product_ranking")
    }

    _, sales_growth_meta = _compute_monthly_growth_metrics(
        df, reporting_cutoff_date=reporting_cutoff_date or end_date
    )

    result = {
        "filter_options": options,
        "has_synthetic_data": bool(df["is_synthetic"].any()),
        "summary": {
            "total_revenue": round(total_rev, 2),
            "total_profit": round(total_profit, 2) if total_profit is not None else None,
            "profit_margin_pct": margin_pct,
            "avg_discount_pct": round(float(df["discount_pct"].mean()), 2),
            "total_units": int(df["quantity"].sum()),
            "completed_mom_growth_pct": sales_growth_meta["completed_mom_growth_pct"],
            "yoy_growth_pct": sales_growth_meta["yoy_growth_pct"],
            "latest_completed_month": sales_growth_meta["latest_completed_month"],
            "prior_completed_month": sales_growth_meta["prior_completed_month"],
            "partial_month": sales_growth_meta["partial_month"],
            "reporting_cutoff_date": sales_growth_meta["reporting_cutoff_date"],
            "completed_through_date": sales_growth_meta["completed_through_date"],
            "growth_basis": sales_growth_meta["growth_basis"],
        },
        "daily_series": [
            {
                "date": r["order_dt"].strftime("%Y-%m-%d"),
                "revenue": round(float(r["revenue"]), 2),
                "profit": round(float(r["profit"]), 2) if pd.notna(r["profit"]) else 0.0,
                "rolling_7d_revenue": round(float(r["rolling_7d_revenue"]), 2),
            }
            for _, r in daily.tail(90).iterrows()
        ],
        "quarterly_trends": [
            {
                "quarter": r["quarter_label"],
                "revenue": round(float(r["revenue"]), 2),
                "profit": round(float(r["profit"]), 2) if pd.notna(r["profit"]) else 0.0,
                "orders": int(r["orders"]),
            }
            for _, r in quarterly.iterrows()
        ],
        "yoy_comparison": yoy_rows,
        "payment_method_mix": [
            {
                "payment_method": r["payment_method"],
                "revenue": round(float(r["revenue"]), 2),
                "orders": int(r["orders"]),
            }
            for _, r in payment_mix.iterrows()
        ],
        "category_margins": [
            {
                "category": r["category"],
                "revenue": round(float(r["revenue"]), 2),
                "profit": round(float(r["profit"]), 2) if pd.notna(r["profit"]) else 0.0,
                "margin_pct": round(
                    (float(r["profit"]) / float(r["revenue"])) * 100.0, 2
                )
                if pd.notna(r["profit"]) and r["revenue"] > 0
                else 0.0,
                "avg_discount_pct": round(float(r["avg_discount"]), 2),
                "units": int(r["units"]),
            }
            for _, r in cat_margins.iterrows()
        ],
        "warehouse_sql_reports": sql_reports,
    }
    del df, daily, quarterly, payment_mix, cat_margins
    gc.collect()
    return result


def get_customer_analytics(
    db: Session,
    *,
    region: Optional[str] = None,
    customer_segment: Optional[str] = None,
    subscription_type: Optional[str] = None,
    organization_id: Optional[int] = None,
    only_synthetic: bool = False,
    dataset_id: Optional[int] = None,
    user: Optional[User] = None,
) -> Dict[str, Any]:
    import pandas as pd

    sales_ds_ids, _ = resolve_scoped_dataset_ids(
        db,
        organization_id=organization_id,
        dataset_type="retail_transactions" if dataset_id is None else None,
        dataset_id=dataset_id,
        only_synthetic=only_synthetic,
        user=user,
    )
    churn_ds_ids, _ = resolve_scoped_dataset_ids(
        db,
        organization_id=organization_id,
        dataset_type="customer_churn",
        only_synthetic=only_synthetic,
        user=user,
    )
    options = get_filter_options(
        db, sales_dataset_ids=sales_ds_ids, churn_dataset_ids=churn_ds_ids
    )
    sales_df = _load_filtered_star_sales(
        db,
        region=region,
        customer_segment=customer_segment,
        subscription_type=subscription_type,
        dataset_ids=sales_ds_ids,
    )
    if churn_ds_ids is not None and len(churn_ds_ids) == 0:
        churn_rows = []
    else:
        churn_q = db.query(CustomerChurnRecord)
        if churn_ds_ids is not None:
            churn_q = churn_q.filter(CustomerChurnRecord.dataset_id.in_(churn_ds_ids))
        if region and region != "All":
            churn_q = churn_q.filter(CustomerChurnRecord.region == region)
        if subscription_type and subscription_type != "All":
            churn_q = churn_q.filter(CustomerChurnRecord.plan_tier == subscription_type)
        churn_rows = churn_q.all()

    churn_df = pd.DataFrame(
        [
            {
                "customer_id": strip_tenant_key_prefix(c.customer_id),
                "region": c.region,
                "plan_tier": c.plan_tier,
                "contract_type": c.contract_type,
                "payment_method": c.payment_method,
                "tenure_months": c.tenure_months,
                "monthly_charges": c.monthly_charges,
                "total_charges": c.total_charges,
                "support_tickets": c.support_tickets,
                "login_frequency_30d": c.login_frequency_30d,
                "churned": c.churned,
                "risk_tier": c.risk_tier,
                "is_synthetic": c.is_synthetic,
            }
            for c in churn_rows
        ]
    )

    cohorts = run_named_warehouse_query(
        db, "customer_retention_cohorts", dataset_ids=sales_ds_ids
    )
    ltv_rows = run_named_warehouse_query(
        db, "customer_ltv_and_churn_join", dataset_ids=sales_ds_ids
    )

    top_customers = []
    if not sales_df.empty:
        tc = (
            sales_df.groupby(["customer_id", "region"], as_index=False)
            .agg(
                lifetime_revenue=("revenue", "sum"),
                orders=("order_id", "nunique"),
                avg_order_value=("revenue", "mean"),
            )
            .sort_values("lifetime_revenue", ascending=False)
            .head(20)
        )
        top_customers = [
            {
                "customer_id": r["customer_id"],
                "region": r["region"],
                "lifetime_revenue": round(float(r["lifetime_revenue"]), 2),
                "orders": int(r["orders"]),
                "avg_order_value": round(float(r["avg_order_value"]), 2),
            }
            for _, r in tc.iterrows()
        ]

    from analytics.eda_stats import compute_statistical_eda

    eda = compute_statistical_eda(churn_df, target_col="churned") if not churn_df.empty else {}
    tier_breakdown = []
    if not churn_df.empty:
        tb = (
            churn_df.groupby("plan_tier", as_index=False)
            .agg(
                customers=("customer_id", "count"),
                churn_rate_pct=("churned", lambda s: round(float(s.mean()) * 100.0, 2)),
                avg_mrr=("monthly_charges", "mean"),
            )
        )
        tier_breakdown = [
            {
                "plan_tier": r["plan_tier"],
                "customers": int(r["customers"]),
                "churn_rate_pct": float(r["churn_rate_pct"]),
                "avg_mrr": round(float(r["avg_mrr"]), 2),
            }
            for _, r in tb.iterrows()
        ]

    res = {
        "filter_options": options,
        "has_synthetic_data": bool(
            (not sales_df.empty and sales_df["is_synthetic"].any())
            or (not churn_df.empty and churn_df["is_synthetic"].any())
        ),
        "top_customers": top_customers,
        "cohort_retention": cohorts,
        "warehouse_ltv_join": ltv_rows,
        "subscription_tier_churn": tier_breakdown,
        "statistical_eda": eda,
    }
    del sales_df, churn_df
    gc.collect()
    return res
