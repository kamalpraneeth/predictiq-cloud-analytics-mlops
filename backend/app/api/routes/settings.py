"""Runtime settings configuration routes."""

from typing import Any, Dict

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_roles
from app.core.database import get_db
from app.models.user import User
from app.schemas.ml import SettingsUpdateRequest
from app.services import settings_service

router = APIRouter(prefix="/settings", tags=["Settings"])


@router.get("")
def get_settings_endpoint(
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    return settings_service.get_runtime_settings(db)


@router.patch("")
def update_settings_endpoint(
    payload: SettingsUpdateRequest,
    admin: User = Depends(require_roles(["admin"])),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    return settings_service.update_runtime_settings(
        db, payload.model_dump(exclude_none=True), actor=admin
    )
