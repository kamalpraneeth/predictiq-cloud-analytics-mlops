"""FastAPI dependencies for JWT + session revocation, scoped API keys, RBAC, and tenant isolation."""

from datetime import datetime, timezone
from typing import Callable, Iterable, Optional

from fastapi import Depends, Header, Request
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.exceptions import ForbiddenError, UnauthorizedError
from app.core.security import decode_access_token
from app.models.organization import UserSession
from app.models.user import User
from app.services import auth_service

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/v1/auth/login", auto_error=False)


def _as_utc(dt: datetime) -> datetime:
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=timezone.utc)


def get_current_user(
    request: Request,
    token: str | None = Depends(oauth2_scheme),
    x_api_key: str | None = Header(default=None, alias="X-API-Key"),
    db: Session = Depends(get_db),
) -> User:
    if x_api_key and not token:
        user, scopes = auth_service.authenticate_api_key(db, x_api_key)
        request.state.auth_method = "api_key"
        request.state.api_key_scopes = set(scopes)
        request.state.session_id = None
        return user

    if not token:
        raise UnauthorizedError("Missing Bearer authentication token.")
    payload = decode_access_token(token)
    email = payload.get("sub")
    user = db.query(User).filter(User.email == email).first()
    if not user:
        raise UnauthorizedError("Authenticated user account was not found.")
    if not user.is_active:
        raise ForbiddenError("User account is deactivated.")

    sid = payload.get("sid")
    jti = payload.get("jti")
    if sid:
        sess = (
            db.query(UserSession)
            .filter(UserSession.session_id == sid, UserSession.user_id == user.id)
            .first()
        )
        now = datetime.now(timezone.utc)
        if not sess or sess.revoked_at is not None:
            raise UnauthorizedError("Session has been revoked. Please sign in again.")
        if _as_utc(sess.expires_at) <= now:
            raise UnauthorizedError("Session has expired. Please sign in again.")
        if jti and sess.access_jti != jti:
            raise UnauthorizedError("Access token superseded by token rotation.")

    request.state.auth_method = "jwt"
    request.state.session_id = sid
    request.state.api_key_scopes = None
    return user


def require_roles(allowed_roles: Iterable[str]) -> Callable[[User], User]:
    allowed = set(allowed_roles)

    def _role_checker(current_user: User = Depends(get_current_user)) -> User:
        if current_user.role not in allowed:
            raise ForbiddenError(
                f"Role '{current_user.role}' is not authorized for this action."
            )
        return current_user

    return _role_checker


def require_scope(required_scope: str) -> Callable[[Request, User], User]:
    """Enforce least-privilege scope checks when request authenticates via X-API-Key."""

    def _scope_checker(
        request: Request, current_user: User = Depends(get_current_user)
    ) -> User:
        scopes = getattr(request.state, "api_key_scopes", None)
        if scopes is not None and required_scope not in scopes:
            raise ForbiddenError(
                f"API key lacks required scope '{required_scope}'."
            )
        return current_user

    return _scope_checker


def assert_tenant_resource_access(
    user: User,
    resource_org_id: Optional[int],
    *,
    is_synthetic: bool = False,
    resource_label: str = "resource",
) -> None:
    """Enforce strict tenant-level isolation and demo/viewer synthetic-only guardrails."""
    is_demo_or_viewer = user.email == "demo@predictiq.ai" or user.role == "viewer"
    if is_demo_or_viewer and not is_synthetic:
        if resource_org_id is not None and user.organization_id is not None and resource_org_id != user.organization_id:
            raise ForbiddenError(f"Cross-tenant access to {resource_label} is forbidden.")
        raise ForbiddenError(
            f"Read-only viewer and demo sessions cannot access private non-synthetic {resource_label}."
        )
    if (
        resource_org_id is not None
        and user.organization_id is not None
        and resource_org_id != user.organization_id
    ):
        raise ForbiddenError(f"Cross-tenant access to {resource_label} is forbidden.")
