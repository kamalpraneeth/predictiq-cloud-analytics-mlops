"""Authentication, Argon2 hashing, rate-limited login, RBAC, and local demo setup."""

import secrets
from datetime import datetime, timedelta, timezone
from typing import Tuple

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.exceptions import ForbiddenError, NotFoundError, UnauthorizedError, ValidationError
from app.core.rate_limiter import auth_rate_limiter
from app.core.security import create_access_token, hash_password, verify_password
from app.models.user import User
from app.schemas.auth import UserLogin, UserRegister
from app.services.activity_service import record_activity


def register_user(db: Session, payload: UserRegister, client_ip: str = "local") -> User:
    settings = get_settings()
    if not settings.self_registration_enabled:
        raise ForbiddenError(
            "Public self-registration is disabled in this environment. Request access from your workspace administrator or use Interactive Demo."
        )
    auth_rate_limiter.check_and_record(f"register:{client_ip}")
    existing = db.query(User).filter(User.email == payload.email.lower()).first()
    if existing:
        raise ValidationError("An account with this email already exists.")

    assigned_role = "viewer" if settings.APP_ENV.lower() == "production" else "analyst"
    user = User(
        email=payload.email.lower(),
        full_name=payload.full_name.strip(),
        hashed_password=hash_password(payload.password),
        role=assigned_role,
        is_active=True,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    record_activity(
        db,
        action="USER_REGISTERED",
        category="auth",
        description=f"Registered {assigned_role} account for {user.email}",
        user=user,
    )
    return user


def authenticate_user(
    db: Session, payload: UserLogin, client_ip: str = "local"
) -> Tuple[str, User]:
    auth_rate_limiter.check_and_record(f"login:{client_ip}:{payload.email.lower()}")
    user = db.query(User).filter(User.email == payload.email.lower()).first()
    if not user or not verify_password(payload.password, user.hashed_password):
        raise UnauthorizedError("Invalid email or password.")
    if not user.is_active:
        raise UnauthorizedError("User account is disabled.")

    user.last_login_at = datetime.now(timezone.utc)
    db.add(user)
    db.commit()
    db.refresh(user)

    token = create_access_token(subject=user.email, role=user.role)
    record_activity(
        db,
        action="USER_LOGIN",
        category="auth",
        description=f"{user.email} ({user.role}) signed in",
        user=user,
    )
    return token, user


def logout_user(db: Session, user: User) -> None:
    record_activity(
        db,
        action="USER_LOGOUT",
        category="auth",
        description=f"{user.email} signed out",
        user=user,
    )


def update_user_role(
    db: Session, user_id: int, role: str, is_active: bool | None, actor: User
) -> User:
    target = db.query(User).filter(User.id == user_id).first()
    if not target:
        raise NotFoundError(f"User id={user_id} not found.")
    target.role = role
    if is_active is not None:
        target.is_active = is_active
    db.add(target)
    db.commit()
    db.refresh(target)
    record_activity(
        db,
        action="USER_ROLE_UPDATED",
        category="auth",
        description=f"Updated {target.email} role to {target.role} (active={target.is_active})",
        user=actor,
    )
    return target


def ensure_public_demo_user(db: Session) -> User | None:
    """Ensure the isolated read-only interactive demo viewer user exists with an unguessable password."""
    settings = get_settings()
    if not settings.public_demo_enabled:
        return None
    demo_email = "demo@predictiq.ai"
    desired_name = "Interactive Demo Session (Read-Only)"
    existing = db.query(User).filter(User.email == demo_email).first()
    if existing:
        dirty = False
        if existing.role != "viewer":
            existing.role = "viewer"
            dirty = True
        if existing.full_name != desired_name:
            existing.full_name = desired_name
            dirty = True
        if dirty:
            db.add(existing)
            db.commit()
            db.refresh(existing)
        return existing
    demo_user = User(
        email=demo_email,
        full_name=desired_name,
        hashed_password=hash_password(secrets.token_urlsafe(32)),
        role="viewer",
        is_active=True,
    )
    db.add(demo_user)
    db.commit()
    db.refresh(demo_user)
    return demo_user


def issue_public_demo_token(db: Session, client_ip: str = "local") -> Tuple[str, User]:
    """Issue a scoped short-lived read-only viewer token for interactive product exploration."""
    settings = get_settings()
    if not settings.public_demo_enabled:
        raise ForbiddenError("Public demonstration mode is disabled on this environment.")
    auth_rate_limiter.check_and_record(f"demo:{client_ip}")
    demo_user = ensure_public_demo_user(db)
    if not demo_user or not demo_user.is_active:
        raise ForbiddenError("Public demonstration user is unavailable.")

    demo_user.last_login_at = datetime.now(timezone.utc)
    db.add(demo_user)
    db.commit()
    db.refresh(demo_user)

    token = create_access_token(
        subject=demo_user.email,
        role="viewer",
        expires_delta=timedelta(minutes=60),
        extra_claims={"is_demo": True},
    )
    return token, demo_user


def ensure_demo_users(db: Session) -> None:
    """Provision local demonstration accounts strictly in local development/test mode."""
    settings = get_settings()
    ensure_public_demo_user(db)
    if not settings.demo_accounts_enabled:
        return
    demo_accounts = [
        ("admin@predictiq.ai", "Workspace Administrator", "PredictIQ#Admin2026", "admin"),
        ("analyst@predictiq.ai", "Maya Lin (Data Scientist)", "PredictIQ#Analyst2026", "analyst"),
        ("viewer@predictiq.ai", "Jordan Reed (Executive)", "PredictIQ#Viewer2026", "viewer"),
    ]
    created = False
    for email, full_name, pwd, role in demo_accounts:
        if not db.query(User).filter(User.email == email).first():
            db.add(
                User(
                    email=email,
                    full_name=full_name,
                    hashed_password=hash_password(pwd),
                    role=role,
                    is_active=True,
                )
            )
            created = True
    if created:
        db.commit()


def token_expiry_minutes() -> int:
    return get_settings().ACCESS_TOKEN_EXPIRE_MINUTES
