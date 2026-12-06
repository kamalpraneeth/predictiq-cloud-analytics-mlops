"""Business intelligence, star-schema SQL reporting, and audit log endpoints."""

from datetime import date
from math import ceil
from typing import Any, Dict, Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from analytics.sql_warehouse_queries import STAR_SCHEMA_QUERIES, run_named_warehouse_query
from app.api.deps import get_current_user, require_scope
from app.core.database import get_db
from app.core.exceptions import NotFoundError
from app.models.activity_log import ActivityLog
from app.models.user import User
from app.schemas.common import ActivityLogOut, PaginatedResponse
from app.services import analytics_service

router = APIRouter(prefix="/analytics", tags=["Business Intelligence"])


@router.get("/executive")
def executive_dashboard(
    start_date: Optional[date] = Query(default=None),
    end_date: Optional[date] = Query(default=None),
    reporting_cutoff_date: Optional[date] = Query(default=None),
    region: Optional[str] = Query(default=None),
    category: Optional[str] = Query(default=None),
    product: Optional[str] = Query(default=None),
    customer_segment: Optional[str] = Query(default=None),
    subscription_type: Optional[str] = Query(default=None),
    _user: User = Depends(require_scope("analytics:read")),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    return analytics_service.get_executive_dashboard(
        db,
        start_date=start_date,
        end_date=end_date,
        reporting_cutoff_date=reporting_cutoff_date,
        region=region,
        category=category,
        product=product,
        customer_segment=customer_segment,
        subscription_type=subscription_type,
    )


@router.get("/sales")
def sales_analytics(
    start_date: Optional[date] = Query(default=None),
    end_date: Optional[date] = Query(default=None),
    reporting_cutoff_date: Optional[date] = Query(default=None),
    region: Optional[str] = Query(default=None),
    category: Optional[str] = Query(default=None),
    product: Optional[str] = Query(default=None),
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    return analytics_service.get_sales_analytics(
        db,
        start_date=start_date,
        end_date=end_date,
        reporting_cutoff_date=reporting_cutoff_date,
        region=region,
        category=category,
        product=product,
    )


@router.get("/customers")
def customer_analytics(
    region: Optional[str] = Query(default=None),
    customer_segment: Optional[str] = Query(default=None),
    subscription_type: Optional[str] = Query(default=None),
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    return analytics_service.get_customer_analytics(
        db,
        region=region,
        customer_segment=customer_segment,
        subscription_type=subscription_type,
    )


@router.get("/warehouse-queries/{query_name}")
def run_warehouse_sql_report(
    query_name: str,
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    if query_name not in STAR_SCHEMA_QUERIES:
        raise NotFoundError(f"Unknown warehouse report query '{query_name}'.")
    return {
        "query_name": query_name,
        "title": STAR_SCHEMA_QUERIES[query_name]["title"],
        "rows": run_named_warehouse_query(db, query_name),
    }


@router.get("/activities", response_model=PaginatedResponse[ActivityLogOut])
def list_activities(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    category: Optional[str] = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> PaginatedResponse[ActivityLogOut]:
    q = db.query(ActivityLog)
    if current_user.organization_id is not None:
        q = q.filter(ActivityLog.organization_id == current_user.organization_id)
    if current_user.email == "demo@predictiq.ai":
        q = q.filter(ActivityLog.category.notin_(["security", "tenant"]))
    if category and category != "All":
        q = q.filter(ActivityLog.category == category)
    total = q.count()
    items = (
        q.order_by(ActivityLog.created_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )
    return PaginatedResponse[ActivityLogOut](
        items=[ActivityLogOut.model_validate(a) for a in items],
        total=total,
        page=page,
        page_size=page_size,
        total_pages=max(1, ceil(total / page_size)),
    )
