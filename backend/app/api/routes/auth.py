"""Authentication, logout, and RBAC user management routes."""

from typing import List

from fastapi import APIRouter, Depends, Request, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_roles
from app.core.database import get_db
from app.models.user import User
from app.schemas.auth import (
    TokenResponse,
    UserLogin,
    UserOut,
    UserRegister,
    UserRoleUpdate,
)
from app.schemas.common import MessageResponse
from app.services import auth_service

router = APIRouter(prefix="/auth", tags=["Authentication"])


@router.post("/register", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
def register(
    payload: UserRegister,
    request: Request,
    db: Session = Depends(get_db),
) -> TokenResponse:
    client_ip = request.client.host if request.client else "local"
    user = auth_service.register_user(db, payload, client_ip=client_ip)
    token, logged_in_user = auth_service.authenticate_user(
        db, UserLogin(email=user.email, password=payload.password), client_ip=client_ip
    )
    return TokenResponse(
        access_token=token,
        expires_in_minutes=auth_service.token_expiry_minutes(),
        user=UserOut.model_validate(logged_in_user),
    )


@router.post("/login", response_model=TokenResponse)
def login(
    payload: UserLogin,
    request: Request,
    db: Session = Depends(get_db),
) -> TokenResponse:
    client_ip = request.client.host if request.client else "local"
    token, user = auth_service.authenticate_user(db, payload, client_ip=client_ip)
    return TokenResponse(
        access_token=token,
        expires_in_minutes=auth_service.token_expiry_minutes(),
        user=UserOut.model_validate(user),
    )


@router.post("/logout", response_model=MessageResponse)
def logout(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MessageResponse:
    auth_service.logout_user(db, current_user)
    return MessageResponse(message="Signed out and recorded in audit trail.")


@router.get("/me", response_model=UserOut)
def get_me(current_user: User = Depends(get_current_user)) -> UserOut:
    return UserOut.model_validate(current_user)


@router.get("/users", response_model=List[UserOut])
def list_users(
    _admin: User = Depends(require_roles(["admin"])),
    db: Session = Depends(get_db),
) -> List[UserOut]:
    users = db.query(User).order_by(User.id.asc()).all()
    return [UserOut.model_validate(u) for u in users]


@router.patch("/users/{user_id}/role", response_model=UserOut)
def change_user_role(
    user_id: int,
    payload: UserRoleUpdate,
    admin: User = Depends(require_roles(["admin"])),
    db: Session = Depends(get_db),
) -> UserOut:
    updated = auth_service.update_user_role(
        db, user_id=user_id, role=payload.role, is_active=payload.is_active, actor=admin
    )
    return UserOut.model_validate(updated)
