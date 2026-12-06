"""Dataset ingestion (CSV/Excel/JSON/REST), public/synthetic loaders, preview, and download."""

from typing import List, Optional

from fastapi import APIRouter, Depends, File, Form, Query, Response, UploadFile, status
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.api.deps import assert_tenant_resource_access, require_roles, require_scope
from app.core.database import get_db
from app.models.dataset import Dataset
from app.models.user import User
from app.schemas.common import MessageResponse
from app.schemas.dataset import (
    DatasetOut,
    DatasetPreviewOut,
    DatasetType,
    RestApiIngestRequest,
    SyntheticGenerateRequest,
)
from app.services import dataset_service, etl_service

router = APIRouter(prefix="/datasets", tags=["Datasets"])


@router.get("", response_model=List[DatasetOut])
def list_datasets(
    dataset_type: Optional[str] = Query(default=None),
    user: User = Depends(require_scope("datasets:read")),
    db: Session = Depends(get_db),
) -> List[DatasetOut]:
    q = db.query(Dataset)
    if user.email == "demo@predictiq.ai" or user.role == "viewer":
        q = q.filter(Dataset.is_synthetic.is_(True))
    if user.organization_id is not None:
        q = q.filter(
            or_(
                Dataset.organization_id == user.organization_id,
                Dataset.organization_id.is_(None) & Dataset.is_synthetic.is_(True),
            )
        )
    if dataset_type and dataset_type != "All":
        q = q.filter(Dataset.dataset_type == dataset_type)
    return [DatasetOut.model_validate(d) for d in q.order_by(Dataset.created_at.desc()).all()]


@router.post("/upload", response_model=DatasetOut, status_code=status.HTTP_201_CREATED)
async def upload_dataset_file(
    file: UploadFile = File(...),
    name: Optional[str] = Form(default=None),
    dataset_type: DatasetType = Form(default="retail_transactions"),
    user: User = Depends(require_roles(["admin", "analyst"])),
    db: Session = Depends(get_db),
) -> DatasetOut:
    ds = await dataset_service.upload_dataset(
        db, file=file, name=name, dataset_type=dataset_type, user=user
    )
    return DatasetOut.model_validate(ds)


@router.post("/ingest-rest", response_model=DatasetOut, status_code=status.HTTP_201_CREATED)
def ingest_rest_dataset(
    payload: RestApiIngestRequest,
    user: User = Depends(require_roles(["admin", "analyst"])),
    db: Session = Depends(get_db),
) -> DatasetOut:
    ds = dataset_service.ingest_from_rest_api(
        db, url=str(payload.url), name=payload.name, dataset_type=payload.dataset_type, user=user
    )
    if payload.run_etl:
        etl_service.execute_etl_for_dataset(db, ds.id, user=user)
        db.refresh(ds)
    return DatasetOut.model_validate(ds)


@router.post("/synthetic", response_model=DatasetOut, status_code=status.HTTP_201_CREATED)
def generate_synthetic(
    payload: SyntheticGenerateRequest,
    user: User = Depends(require_roles(["admin", "analyst"])),
    db: Session = Depends(get_db),
) -> DatasetOut:
    ds = dataset_service.create_synthetic_dataset(
        db,
        dataset_type=payload.dataset_type,
        user=user,
        n_days=payload.n_days,
        n_customers=payload.n_customers,
        n_rows=payload.n_rows,
        seed=payload.seed,
    )
    if payload.run_etl:
        etl_service.execute_etl_for_dataset(db, ds.id, user=user)
        db.refresh(ds)
    return DatasetOut.model_validate(ds)


@router.post("/public", response_model=DatasetOut, status_code=status.HTTP_201_CREATED)
def import_public(
    source_id: str = Query(default="ibm_telco_churn"),
    run_etl: bool = Query(default=True),
    user: User = Depends(require_roles(["admin", "analyst"])),
    db: Session = Depends(get_db),
) -> DatasetOut:
    ds = dataset_service.import_public_dataset(db, source_id=source_id, user=user)
    if run_etl:
        etl_service.execute_etl_for_dataset(db, ds.id, user=user)
        db.refresh(ds)
    return DatasetOut.model_validate(ds)


def _assert_dataset_accessible(user: User, ds: Dataset) -> None:
    assert_tenant_resource_access(
        user,
        ds.organization_id,
        is_synthetic=ds.is_synthetic,
        resource_label="dataset",
    )


@router.get("/{dataset_id}", response_model=DatasetOut)
def get_dataset(
    dataset_id: int,
    user: User = Depends(require_scope("datasets:read")),
    db: Session = Depends(get_db),
) -> DatasetOut:
    ds = dataset_service.get_dataset_or_404(db, dataset_id)
    _assert_dataset_accessible(user, ds)
    return DatasetOut.model_validate(ds)


@router.get("/{dataset_id}/preview", response_model=DatasetPreviewOut)
def preview_dataset(
    dataset_id: int,
    limit: int = Query(default=50, ge=1, le=200),
    version: str = Query(default="auto", pattern="^(auto|raw|cleaned)$"),
    user: User = Depends(require_scope("datasets:read")),
    db: Session = Depends(get_db),
) -> DatasetPreviewOut:
    ds = dataset_service.get_dataset_or_404(db, dataset_id)
    _assert_dataset_accessible(user, ds)
    return DatasetPreviewOut(**dataset_service.preview_dataset(db, dataset_id, limit=limit, version=version))


@router.get("/{dataset_id}/download")
def download_dataset(
    dataset_id: int,
    export_format: str = Query(default="csv", pattern="^(csv|xlsx|json)$"),
    user: User = Depends(require_scope("reports:export")),
    db: Session = Depends(get_db),
) -> Response:
    ds = dataset_service.get_dataset_or_404(db, dataset_id)
    _assert_dataset_accessible(user, ds)
    content, media_type, filename = dataset_service.export_cleaned_dataset_bytes(
        db, dataset_id, export_format=export_format
    )
    return Response(
        content=content,
        media_type=media_type,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.delete("/{dataset_id}", response_model=MessageResponse)
def delete_dataset(
    dataset_id: int,
    user: User = Depends(require_roles(["admin"])),
    db: Session = Depends(get_db),
) -> MessageResponse:
    ds = dataset_service.get_dataset_or_404(db, dataset_id)
    _assert_dataset_accessible(user, ds)
    dataset_service.delete_dataset(db, dataset_id, user=user)
    return MessageResponse(message=f"Dataset {dataset_id} deleted.")
