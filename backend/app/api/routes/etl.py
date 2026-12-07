"""ETL execution and pipeline history endpoints."""

from typing import List

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import assert_tenant_resource_access, get_current_user, require_roles
from app.core.database import get_db
from app.core.exceptions import NotFoundError
from app.models.dataset import Dataset
from app.models.etl_run import ETLRun
from app.models.user import User
from app.schemas.dataset import ETLRunOut, ETLTriggerRequest
from app.services import dataset_service, etl_service
from app.services.tenant_scope import filter_org_scoped_query, is_demo_or_viewer

router = APIRouter(prefix="/etl", tags=["ETL Pipelines"])


def _enrich(db: Session, run: ETLRun) -> ETLRunOut:
    ds = db.query(Dataset).filter(Dataset.id == run.dataset_id).first()
    out = ETLRunOut.model_validate(run)
    out.dataset_name = ds.name if ds else f"Dataset #{run.dataset_id}"
    return out


@router.post("/run", response_model=ETLRunOut)
def run_etl(
    payload: ETLTriggerRequest,
    user: User = Depends(require_roles(["admin", "analyst"])),
    db: Session = Depends(get_db),
) -> ETLRunOut:
    ds = dataset_service.get_dataset_or_404(db, payload.dataset_id)
    assert_tenant_resource_access(user, ds.organization_id, is_synthetic=ds.is_synthetic, resource_label="dataset")
    run = etl_service.execute_etl_for_dataset(
        db, payload.dataset_id, user=user, load_mode=payload.load_mode
    )
    return _enrich(db, run)


@router.get("/runs", response_model=List[ETLRunOut])
def list_etl_runs(
    limit: int = Query(default=40, ge=1, le=200),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> List[ETLRunOut]:
    q = filter_org_scoped_query(
        db,
        db.query(ETLRun),
        ETLRun,
        organization_id=user.organization_id,
        only_synthetic=is_demo_or_viewer(user),
    )
    runs = q.order_by(ETLRun.started_at.desc()).limit(limit).all()
    ds_ids = {r.dataset_id for r in runs if r.dataset_id is not None}
    ds_map = (
        {d.id: d.name for d in db.query(Dataset).filter(Dataset.id.in_(ds_ids)).all()}
        if ds_ids
        else {}
    )
    items = []
    for r in runs:
        out = ETLRunOut.model_validate(r)
        out.dataset_name = ds_map.get(r.dataset_id, f"Dataset #{r.dataset_id}")
        items.append(out)
    return items


@router.get("/runs/{run_id}", response_model=ETLRunOut)
def get_etl_run(
    run_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ETLRunOut:
    run = db.query(ETLRun).filter(ETLRun.id == run_id).first()
    if not run:
        raise NotFoundError(f"ETL run id={run_id} not found.")
    assert_tenant_resource_access(
        user, run.organization_id, is_synthetic=(run.organization_id is None), resource_label="ETL run"
    )
    return _enrich(db, run)
