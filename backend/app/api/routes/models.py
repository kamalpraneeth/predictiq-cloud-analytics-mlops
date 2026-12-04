"""Model registry, champion promotion, and rollback routes."""

from typing import Any, Dict

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_roles
from app.core.database import get_db
from app.models.ml_run import MLModelRun
from app.models.user import User
from app.schemas.ml import ChampionActionRequest, MLModelRunOut
from app.services import training_service
from mlops.mlflow_tracker import list_mlflow_registry_summary

router = APIRouter(prefix="/models", tags=["Model Registry"])


@router.get("/registry")
def get_model_registry(
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    runs = (
        db.query(MLModelRun)
        .filter(MLModelRun.status == "completed")
        .order_by(MLModelRun.created_at.desc())
        .all()
    )
    return {
        "runs": [MLModelRunOut.model_validate(r).model_dump() for r in runs],
        "mlflow_registered_models": list_mlflow_registry_summary(),
    }


@router.post("/{run_id}/promote", response_model=MLModelRunOut)
def promote_model(
    run_id: int,
    payload: ChampionActionRequest,
    admin: User = Depends(require_roles(["admin"])),
    db: Session = Depends(get_db),
) -> MLModelRunOut:
    promoted = training_service.promote_champion_model(
        db,
        model_run_id=run_id,
        actor=admin,
        reason=payload.reason or "Promoted after evaluation",
        is_rollback=False,
    )
    return MLModelRunOut.model_validate(promoted)


@router.post("/{run_id}/rollback", response_model=MLModelRunOut)
def rollback_model(
    run_id: int,
    payload: ChampionActionRequest,
    admin: User = Depends(require_roles(["admin"])),
    db: Session = Depends(get_db),
) -> MLModelRunOut:
    rolled = training_service.promote_champion_model(
        db,
        model_run_id=run_id,
        actor=admin,
        reason=payload.reason or "Manual champion rollback",
        is_rollback=True,
    )
    return MLModelRunOut.model_validate(rolled)
