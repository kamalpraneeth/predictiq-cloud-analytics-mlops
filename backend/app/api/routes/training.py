"""ML training jobs and evaluation comparison routes."""

from typing import List, Optional

from fastapi import APIRouter, BackgroundTasks, Depends, Query
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.api.deps import assert_tenant_resource_access, get_current_user, require_roles
from app.core.database import get_db
from app.core.exceptions import NotFoundError
from app.models.ml_run import MLModelRun
from app.models.user import User
from app.schemas.ml import MLModelRunOut, TrainRequest
from app.services import dataset_service, training_service

router = APIRouter(prefix="/training", tags=["ML Training"])


@router.post("/run", response_model=List[MLModelRunOut])
def trigger_training(
    payload: TrainRequest,
    background_tasks: BackgroundTasks,
    user: User = Depends(require_roles(["admin", "analyst"])),
    db: Session = Depends(get_db),
) -> List[MLModelRunOut]:
    if payload.dataset_id is not None:
        ds = dataset_service.get_dataset_or_404(db, payload.dataset_id)
        assert_tenant_resource_access(
            user, ds.organization_id, is_synthetic=ds.is_synthetic, resource_label="dataset"
        )
    if payload.run_async:
        queued = training_service.queue_background_training(
            db, task_type=payload.task_type, dataset_id=payload.dataset_id, user=user
        )
        background_tasks.add_task(
            training_service.background_training_worker,
            job_id=queued.job_id,
            task_type=payload.task_type,
            dataset_id=payload.dataset_id,
            horizon_days=payload.horizon_days,
            n_clusters=payload.n_clusters,
            contamination=payload.contamination,
            high_risk_threshold=payload.high_risk_threshold,
            medium_risk_threshold=payload.medium_risk_threshold,
            user_id=user.id,
        )
        return [MLModelRunOut.model_validate(queued)]

    runs = training_service.execute_training_sync(
        db,
        task_type=payload.task_type,
        dataset_id=payload.dataset_id,
        horizon_days=payload.horizon_days,
        n_clusters=payload.n_clusters,
        contamination=payload.contamination,
        high_risk_threshold=payload.high_risk_threshold,
        medium_risk_threshold=payload.medium_risk_threshold,
        user=user,
    )
    return [MLModelRunOut.model_validate(r) for r in runs]


@router.get("/runs", response_model=List[MLModelRunOut])
def list_training_runs(
    task_type: Optional[str] = Query(default=None),
    limit: int = Query(default=60, ge=1, le=200),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> List[MLModelRunOut]:
    q = db.query(MLModelRun)
    if user.organization_id is not None:
        q = q.filter(
            or_(
                MLModelRun.organization_id == user.organization_id,
                MLModelRun.organization_id.is_(None),
            )
        )
    if task_type and task_type != "All":
        q = q.filter(MLModelRun.task_type == task_type)
    return [MLModelRunOut.model_validate(r) for r in q.order_by(MLModelRun.created_at.desc()).limit(limit).all()]


@router.get("/runs/{run_id}", response_model=MLModelRunOut)
def get_training_run(
    run_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MLModelRunOut:
    run = db.query(MLModelRun).filter(MLModelRun.id == run_id).first()
    if not run:
        raise NotFoundError(f"Training run id={run_id} not found.")
    assert_tenant_resource_access(
        user, run.organization_id, is_synthetic=(run.organization_id is None), resource_label="training run"
    )
    return MLModelRunOut.model_validate(run)
