"""Reports, PDF executive summaries, and Power BI star-schema export endpoints."""

from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.database import get_db
from app.models.user import User
from app.services import report_service
from app.services.activity_service import record_activity

router = APIRouter(prefix="/reports", tags=["Reports & Power BI Exports"])


@router.get("/export")
def export_report(
    report_type: str = Query(
        default="executive_summary",
        pattern="^(executive_summary|sales_forecast|churn_risk|anomalies|model_runs|data_quality|drift_monitoring)$",
    ),
    export_format: str = Query(default="pdf", pattern="^(pdf|csv|xlsx|json)$"),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Response:
    content, media_type, filename = report_service.generate_analytics_export(
        db, report_type=report_type, export_format=export_format
    )
    record_activity(
        db,
        action="REPORT_EXPORTED",
        category="report",
        description=f"Exported {report_type} ({export_format.upper()})",
        user=user,
    )
    return Response(
        content=content,
        media_type=media_type,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/powerbi-bundle")
def export_powerbi_bundle(
    export_format: str = Query(default="zip", pattern="^(zip|xlsx)$"),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Response:
    content, media_type, filename = report_service.export_powerbi_bundle(
        db, export_format=export_format
    )
    record_activity(
        db,
        action="POWERBI_BUNDLE_EXPORTED",
        category="report",
        description=f"Exported Power BI Star Schema bundle ({export_format.upper()})",
        user=user,
    )
    return Response(
        content=content,
        media_type=media_type,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
