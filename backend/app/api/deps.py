"""FastAPI dependencies for JWT authentication and backend-enforced RBAC."""

from typing import Callable, Iterable

from fastapi import Depends
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.exceptions import ForbiddenError, UnauthorizedError
from app.core.security import decode_access_token
from app.models.user import User

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/v1/auth/login", auto_error=False)


def get_current_user(
    token: str | None = Depends(oauth2_scheme),
    db: Session = Depends(get_db),
) -> User:
    if not token:
        raise UnauthorizedError("Missing Bearer authentication token.")
    payload = decode_access_token(token)
    email = payload.get("sub")
    user = db.query(User).filter(User.email == email).first()
    if not user:
        raise UnauthorizedError("Authenticated user account was not found.")
    if not user.is_active:
        raise ForbiddenError("User account is deactivated.")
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
