"""Reports, PDF executive summaries, and Power BI star-schema export endpoints."""

from typing import Optional

from fastapi import APIRouter, Depends, Query, Response
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_scope
from app.core.config import PROJECT_ROOT
from app.core.database import get_db
from app.core.exceptions import NotFoundError
from app.models.user import User
from app.services import report_service
from app.services.activity_service import record_activity
from app.services.tenant_scope import is_demo_or_viewer

router = APIRouter(prefix="/reports", tags=["Reports & Power BI Exports"])

POWERBI_ALLOWED_SCREENSHOTS = {
    "01_executive_overview.png",
    "02_sales_analytics.png",
    "03_customer_analytics.png",
    "04_regional_product.png",
    "05_predictive_intelligence.png",
}


@router.get("/export")
def export_report(
    report_type: str = Query(
        default="executive_summary",
        pattern="^(executive_summary|sales_forecast|churn_risk|anomalies|model_runs|data_quality|drift_monitoring)$",
    ),
    export_format: str = Query(default="pdf", pattern="^(pdf|csv|xlsx|json)$"),
    dataset_id: Optional[int] = Query(default=None),
    user: User = Depends(require_scope("reports:export")),
    db: Session = Depends(get_db),
) -> Response:
    only_synthetic = is_demo_or_viewer(user)
    content, media_type, filename = report_service.generate_analytics_export(
        db,
        report_type=report_type,
        export_format=export_format,
        organization_id=user.organization_id,
        only_synthetic=only_synthetic,
        dataset_id=dataset_id,
        user=user,
    )
    record_activity(
        db,
        action="REPORT_EXPORTED",
        category="report",
        resource_type="report",
        resource_id=report_type,
        description=f"Exported {report_type} ({export_format.upper()})",
        user=user,
    )
    return Response(
        content=content,
        media_type=media_type,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/powerbi-pbix")
def download_powerbi_pbix(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> FileResponse:
    pbix_path = (PROJECT_ROOT / "powerbi" / "PredictIQ_Enterprise_Analytics.pbix").resolve()
    if not pbix_path.exists():
        raise NotFoundError("Compiled Power BI .pbix report is not available on this host.")
    record_activity(
        db,
        action="POWERBI_PBIX_DOWNLOADED",
        category="report",
        description="Downloaded compiled Power BI report (PredictIQ_Enterprise_Analytics.pbix)",
        user=user,
    )
    return FileResponse(
        path=pbix_path,
        media_type="application/octet-stream",
        filename="PredictIQ_Enterprise_Analytics.pbix",
    )


@router.get("/powerbi-screenshot/{filename}")
def get_powerbi_screenshot(
    filename: str,
    _user: User = Depends(get_current_user),
) -> FileResponse:
    if filename not in POWERBI_ALLOWED_SCREENSHOTS:
        raise NotFoundError(f"Unknown Power BI screenshot '{filename}'.")
    shot_path = (PROJECT_ROOT / "powerbi" / "screenshots" / filename).resolve()
    if not shot_path.exists():
        raise NotFoundError(f"Screenshot '{filename}' is not present.")
    return FileResponse(path=shot_path, media_type="image/png")


@router.get("/powerbi-bundle")
def export_powerbi_bundle(
    export_format: str = Query(default="zip", pattern="^(zip|xlsx)$"),
    dataset_id: Optional[int] = Query(default=None),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Response:
    content, media_type, filename = report_service.export_powerbi_bundle(
        db,
        export_format=export_format,
        organization_id=user.organization_id,
        only_synthetic=is_demo_or_viewer(user),
        dataset_id=dataset_id,
        user=user,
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
