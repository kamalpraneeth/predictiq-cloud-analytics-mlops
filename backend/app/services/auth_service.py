"""Enterprise authentication, Argon2id, brute-force lockout, session rotation, multi-tenancy, and API keys."""

import re
import secrets
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.exceptions import ForbiddenError, NotFoundError, UnauthorizedError, ValidationError
from app.core.rate_limiter import auth_rate_limiter
from app.core.security import (
    create_access_token,
    generate_opaque_token,
    hash_password,
    hash_token,
    sanitize_text_input,
    validate_password_strength,
    verify_password,
)
from app.core.storage import get_storage_adapter
from app.models.dataset import Dataset
from app.models.ml_run import MLModelRun
from app.models.monitoring import MonitoringReport
from app.models.organization import ApiKey, Organization, UserSession, Workspace
from app.models.rag import AssistantConversation, KnowledgeDocument
from app.models.user import User
from app.schemas.auth import UserLogin, UserRegister
from app.services.activity_service import record_activity
from app.services.email_service import send_transactional_email

ALLOWED_API_KEY_SCOPES = {
    "analytics:read",
    "datasets:read",
    "datasets:write",
    "predictions:read",
    "predictions:write",
    "models:read",
    "monitoring:read",
    "assistant:read",
    "reports:export",
}

DEMO_ORG_SLUG = "predictiq-demo"
DEMO_ORG_NAME = "PredictIQ Enterprise Workspace"
DEFAULT_WS_SLUG = "default"


def _slugify(name: str) -> str:
    base = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")
    return (base or "workspace")[:80]


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _as_utc(dt: Optional[datetime]) -> Optional[datetime]:
    if dt is None:
        return None
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=timezone.utc)


def ensure_default_organization(db: Session) -> Tuple[Organization, Workspace]:
    """Ensure the default demo/enterprise organization and default workspace exist."""
    org = db.query(Organization).filter(Organization.slug == DEMO_ORG_SLUG).first()
    if not org:
        org = Organization(
            name=DEMO_ORG_NAME,
            slug=DEMO_ORG_SLUG,
            plan_tier="enterprise",
            is_demo=True,
            is_active=True,
        )
        db.add(org)
        db.flush()

    ws = (
        db.query(Workspace)
        .filter(Workspace.organization_id == org.id, Workspace.slug == DEFAULT_WS_SLUG)
        .first()
    )
    if not ws:
        ws = Workspace(
            organization_id=org.id,
            name="Default Analytics Workspace",
            slug=DEFAULT_WS_SLUG,
            description="Primary star-schema analytics, MLOps, and BI workspace.",
            is_default=True,
        )
        db.add(ws)
        db.flush()
    db.commit()
    db.refresh(org)
    db.refresh(ws)
    return org, ws


def create_organization_with_workspace(
    db: Session, *, name: str, plan_tier: str = "enterprise", actor: Optional[User] = None
) -> Tuple[Organization, Workspace]:
    clean_name = sanitize_text_input(name, max_length=160)
    if len(clean_name) < 2:
        raise ValidationError("Organization name must be at least 2 characters.")
    base_slug = _slugify(clean_name)
    slug = base_slug
    if db.query(Organization).filter(Organization.slug == slug).first():
        slug = f"{base_slug}-{uuid.uuid4().hex[:6]}"
    org = Organization(
        name=clean_name,
        slug=slug,
        plan_tier=plan_tier,
        is_demo=False,
        is_active=True,
    )
    db.add(org)
    db.flush()
    ws = Workspace(
        organization_id=org.id,
        name="Primary Workspace",
        slug=DEFAULT_WS_SLUG,
        description=f"Default workspace for {clean_name}",
        is_default=True,
    )
    db.add(ws)
    db.commit()
    db.refresh(org)
    db.refresh(ws)
    record_activity(
        db,
        action="ORGANIZATION_CREATED",
        category="tenant",
        resource_type="organization",
        resource_id=str(org.id),
        organization_id=org.id,
        description=f"Created organization '{org.name}' (slug={org.slug})",
        user=actor,
    )
    return org, ws


def create_workspace(
    db: Session, *, organization_id: int, name: str, description: Optional[str], actor: User
) -> Workspace:
    clean_name = sanitize_text_input(name, max_length=160)
    if len(clean_name) < 2:
        raise ValidationError("Workspace name must be at least 2 characters.")
    slug = _slugify(clean_name)
    existing = (
        db.query(Workspace)
        .filter(Workspace.organization_id == organization_id, Workspace.slug == slug)
        .first()
    )
    if existing:
        slug = f"{slug}-{uuid.uuid4().hex[:5]}"
    ws = Workspace(
        organization_id=organization_id,
        name=clean_name,
        slug=slug,
        description=sanitize_text_input(description, max_length=400) if description else None,
        is_default=False,
    )
    db.add(ws)
    db.commit()
    db.refresh(ws)
    record_activity(
        db,
        action="WORKSPACE_CREATED",
        category="tenant",
        resource_type="workspace",
        resource_id=str(ws.id),
        organization_id=organization_id,
        description=f"Created workspace '{ws.name}' in organization #{organization_id}",
        user=actor,
    )
    return ws


def _issue_session_tokens(
    db: Session,
    *,
    user: User,
    client_ip: str = "local",
    user_agent: str = "",
    access_ttl_minutes: Optional[int] = None,
    extra_claims: Optional[Dict[str, Any]] = None,
    token_family_id: Optional[str] = None,
) -> Tuple[str, str, str]:
    settings = get_settings()
    now = _utc_now()
    session_id = uuid.uuid4().hex
    jti = uuid.uuid4().hex
    refresh_raw = generate_opaque_token(40)
    family_id = token_family_id or uuid.uuid4().hex
    ttl_min = access_ttl_minutes or settings.ACCESS_TOKEN_EXPIRE_MINUTES
    expires_at = now + timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS)

    session_row = UserSession(
        session_id=session_id,
        user_id=user.id,
        organization_id=user.organization_id,
        access_jti=jti,
        refresh_token_hash=hash_token(refresh_raw),
        token_family_id=family_id,
        ip_address=client_ip[:64] if client_ip else None,
        user_agent=sanitize_text_input(user_agent, max_length=280) if user_agent else None,
        expires_at=expires_at,
        last_used_at=now,
    )
    db.add(session_row)
    db.commit()

    access_token = create_access_token(
        subject=user.email,
        role=user.role,
        expires_delta=timedelta(minutes=ttl_min),
        extra_claims=extra_claims,
        jti=jti,
        session_id=session_id,
        organization_id=user.organization_id,
    )
    return access_token, refresh_raw, session_id


def register_user(db: Session, payload: UserRegister, client_ip: str = "local") -> User:
    settings = get_settings()
    if not settings.self_registration_enabled:
        raise ForbiddenError(
            "Public self-registration is disabled in this environment. Request access from your workspace administrator or use Interactive Product Demo."
        )
    auth_rate_limiter.check_and_record(f"register:{client_ip}")
    validate_password_strength(payload.password)

    existing = db.query(User).filter(User.email == payload.email.lower()).first()
    if existing:
        raise ValidationError("An account with this email already exists.")

    if payload.organization_name:
        org, ws = create_organization_with_workspace(db, name=payload.organization_name)
    else:
        org, ws = ensure_default_organization(db)

    assigned_role = "viewer" if settings.APP_ENV.lower() == "production" else "analyst"
    if payload.organization_name and settings.APP_ENV.lower() != "production":
        assigned_role = "admin"

    raw_verify_token = generate_opaque_token(32)
    needs_verify = bool(settings.REQUIRE_EMAIL_VERIFICATION)

    user = User(
        email=payload.email.lower(),
        full_name=sanitize_text_input(payload.full_name, max_length=120),
        hashed_password=hash_password(payload.password),
        role=assigned_role,
        organization_id=org.id,
        workspace_id=ws.id,
        is_active=True,
        email_verified=not needs_verify,
        email_verification_token_hash=hash_token(raw_verify_token) if needs_verify else None,
        email_verification_expires_at=(_utc_now() + timedelta(hours=24)) if needs_verify else None,
        password_changed_at=_utc_now(),
    )
    db.add(user)
    db.commit()
    db.refresh(user)

    if needs_verify:
        send_transactional_email(
            to_email=user.email,
            subject="Verify your PredictIQ Enterprise email address",
            text_body=(
                f"Hello {user.full_name},\n\n"
                f"Use this verification token within 24 hours to activate your PredictIQ account:\n"
                f"{raw_verify_token}\n"
            ),
            token_meta={"type": "email_verification", "token": raw_verify_token, "email": user.email},
        )

    record_activity(
        db,
        action="USER_REGISTERED",
        category="auth",
        resource_type="user",
        resource_id=str(user.id),
        ip_address=client_ip,
        description=f"Registered {assigned_role} account for {user.email} (org={org.slug})",
        user=user,
    )
    return user


def authenticate_user(
    db: Session,
    payload: UserLogin,
    client_ip: str = "local",
    user_agent: str = "",
) -> Tuple[str, User, str, str]:
    settings = get_settings()
    email_norm = payload.email.lower()
    auth_rate_limiter.check_and_record(f"login:{client_ip}:{email_norm}")

    user = db.query(User).filter(User.email == email_norm).first()
    now = _utc_now()

    if user and user.locked_until and _as_utc(user.locked_until) > now:
        remaining = int((_as_utc(user.locked_until) - now).total_seconds() // 60) + 1
        record_activity(
            db,
            action="USER_LOGIN_LOCKED",
            category="security",
            ip_address=client_ip,
            status="blocked",
            description=f"Blocked login for locked account {email_norm}",
            user=user,
        )
        raise ForbiddenError(
            f"Account temporarily locked after repeated failed attempts. Retry in ~{remaining} minute(s)."
        )

    if not user or not verify_password(payload.password, user.hashed_password):
        if user:
            user.failed_login_attempts = int(user.failed_login_attempts or 0) + 1
            if user.failed_login_attempts >= settings.MAX_FAILED_LOGIN_ATTEMPTS:
                user.locked_until = now + timedelta(minutes=settings.ACCOUNT_LOCKOUT_MINUTES)
            db.add(user)
            db.commit()
            record_activity(
                db,
                action="USER_LOGIN_FAILED",
                category="security",
                ip_address=client_ip,
                status="failed",
                description=f"Failed login attempt ({user.failed_login_attempts}/{settings.MAX_FAILED_LOGIN_ATTEMPTS}) for {email_norm}",
                user=user,
            )
        raise UnauthorizedError("Invalid email or password.")

    if not user.is_active:
        raise UnauthorizedError("User account is disabled.")

    if settings.REQUIRE_EMAIL_VERIFICATION and not user.email_verified:
        raise ForbiddenError("Email address must be verified before signing in.")

    if user.organization_id is None:
        org, ws = ensure_default_organization(db)
        user.organization_id = org.id
        user.workspace_id = ws.id

    user.failed_login_attempts = 0
    user.locked_until = None
    user.last_login_at = now
    db.add(user)
    db.commit()
    db.refresh(user)

    access_token, refresh_token, session_id = _issue_session_tokens(
        db,
        user=user,
        client_ip=client_ip,
        user_agent=user_agent,
    )
    record_activity(
        db,
        action="USER_LOGIN",
        category="auth",
        resource_type="session",
        resource_id=session_id,
        ip_address=client_ip,
        description=f"{user.email} ({user.role}) signed in",
        user=user,
    )
    return access_token, user, refresh_token, session_id


def rotate_refresh_token(
    db: Session,
    *,
    refresh_token: str,
    client_ip: str = "local",
    user_agent: str = "",
) -> Tuple[str, str, str, User]:
    """Rotate a refresh token; revoke entire token family immediately if reuse is detected."""
    auth_rate_limiter.check_and_record(f"refresh:{client_ip}")
    presented_hash = hash_token(refresh_token)
    now = _utc_now()

    # Reuse detection: check if an already-rotated token was replayed
    reused = (
        db.query(UserSession)
        .filter(UserSession.previous_refresh_hash == presented_hash)
        .first()
    )
    if reused:
        db.query(UserSession).filter(
            UserSession.token_family_id == reused.token_family_id,
            UserSession.revoked_at.is_(None),
        ).update({"revoked_at": now, "revoked_reason": "refresh_token_reuse_detected"})
        db.commit()
        user = db.query(User).filter(User.id == reused.user_id).first()
        record_activity(
            db,
            action="SECURITY_REFRESH_TOKEN_REUSE",
            category="security",
            resource_type="session",
            resource_id=reused.session_id,
            ip_address=client_ip,
            status="blocked",
            description=f"Revoked entire token family {reused.token_family_id} after refresh token replay.",
            user=user,
        )
        raise UnauthorizedError("Refresh token reuse detected. All sessions in this family were revoked.")

    sess = db.query(UserSession).filter(UserSession.refresh_token_hash == presented_hash).first()
    if not sess:
        raise UnauthorizedError("Invalid refresh token.")
    if sess.revoked_at is not None:
        # Presenting a revoked token also revokes any active siblings in the family
        db.query(UserSession).filter(
            UserSession.token_family_id == sess.token_family_id,
            UserSession.revoked_at.is_(None),
        ).update({"revoked_at": now, "revoked_reason": "revoked_token_replay"})
        db.commit()
        raise UnauthorizedError("Session has been revoked.")
    if _as_utc(sess.expires_at) <= now:
        sess.revoked_at = now
        sess.revoked_reason = "expired"
        db.add(sess)
        db.commit()
        raise UnauthorizedError("Refresh token has expired.")

    user = db.query(User).filter(User.id == sess.user_id).first()
    if not user or not user.is_active:
        raise UnauthorizedError("User account is inactive or missing.")

    settings = get_settings()
    new_jti = uuid.uuid4().hex
    new_refresh_raw = generate_opaque_token(40)
    sess.previous_refresh_hash = sess.refresh_token_hash
    sess.refresh_token_hash = hash_token(new_refresh_raw)
    sess.access_jti = new_jti
    sess.last_used_at = now
    sess.ip_address = client_ip[:64] if client_ip else sess.ip_address
    if user_agent:
        sess.user_agent = sanitize_text_input(user_agent, max_length=280)
    sess.expires_at = now + timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS)
    db.add(sess)
    db.commit()

    new_access = create_access_token(
        subject=user.email,
        role=user.role,
        jti=new_jti,
        session_id=sess.session_id,
        organization_id=user.organization_id,
        extra_claims={"is_demo": user.email == "demo@predictiq.ai"},
    )
    record_activity(
        db,
        action="SESSION_REFRESHED",
        category="auth",
        resource_type="session",
        resource_id=sess.session_id,
        ip_address=client_ip,
        description=f"Rotated refresh token for {user.email}",
        user=user,
    )
    return new_access, new_refresh_raw, sess.session_id, user


def revoke_session(
    db: Session, *, session_id: Optional[str], user: User, reason: str = "user_logout"
) -> None:
    if session_id:
        sess = (
            db.query(UserSession)
            .filter(UserSession.session_id == session_id, UserSession.user_id == user.id)
            .first()
        )
        if sess and sess.revoked_at is None:
            sess.revoked_at = _utc_now()
            sess.revoked_reason = reason
            db.add(sess)
            db.commit()


def revoke_all_user_sessions(
    db: Session, *, user_id: int, reason: str, exclude_session_id: Optional[str] = None
) -> int:
    q = db.query(UserSession).filter(
        UserSession.user_id == user_id,
        UserSession.revoked_at.is_(None),
    )
    if exclude_session_id:
        q = q.filter(UserSession.session_id != exclude_session_id)
    count = q.update({"revoked_at": _utc_now(), "revoked_reason": reason})
    db.commit()
    return int(count)


def logout_user(
    db: Session, user: User, session_id: Optional[str] = None, ip_address: str = "local"
) -> None:
    revoke_session(db, session_id=session_id, user=user, reason="user_logout")
    record_activity(
        db,
        action="USER_LOGOUT",
        category="auth",
        resource_type="session",
        resource_id=session_id,
        ip_address=ip_address,
        description=f"{user.email} signed out",
        user=user,
    )


def verify_email_token(db: Session, raw_token: str) -> User:
    tok_hash = hash_token(raw_token)
    user = db.query(User).filter(User.email_verification_token_hash == tok_hash).first()
    if not user:
        raise ValidationError("Invalid or already used email verification token.")
    if user.email_verification_expires_at and _as_utc(user.email_verification_expires_at) < _utc_now():
        raise ValidationError("Email verification token has expired. Request a new verification email.")
    user.email_verified = True
    user.email_verification_token_hash = None
    user.email_verification_expires_at = None
    db.add(user)
    db.commit()
    db.refresh(user)
    record_activity(
        db,
        action="EMAIL_VERIFIED",
        category="auth",
        resource_type="user",
        resource_id=str(user.id),
        description=f"Verified email for {user.email}",
        user=user,
    )
    return user


def resend_verification_email(db: Session, email: str, client_ip: str = "local") -> Dict[str, Any]:
    auth_rate_limiter.check_and_record(f"verify_resend:{client_ip}:{email.lower()}")
    user = db.query(User).filter(User.email == email.lower()).first()
    if not user or user.email_verified:
        return {"status": "accepted"}
    raw_tok = generate_opaque_token(32)
    user.email_verification_token_hash = hash_token(raw_tok)
    user.email_verification_expires_at = _utc_now() + timedelta(hours=24)
    db.add(user)
    db.commit()
    delivery = send_transactional_email(
        to_email=user.email,
        subject="Verify your PredictIQ Enterprise email address",
        text_body=f"Verification token (valid 24h): {raw_tok}",
        token_meta={"type": "email_verification", "token": raw_tok, "email": user.email},
    )
    return {"status": "accepted", "delivery": delivery["provider"]}


def request_password_reset(db: Session, email: str, client_ip: str = "local") -> Dict[str, Any]:
    """Generate one-time hashed password reset token with anti-enumeration response."""
    auth_rate_limiter.check_and_record(f"pw_reset:{client_ip}:{email.lower()}")
    user = db.query(User).filter(User.email == email.lower()).first()
    if not user or not user.is_active or user.email == "demo@predictiq.ai":
        return {"status": "accepted"}
    raw_token = generate_opaque_token(32)
    user.password_reset_token_hash = hash_token(raw_token)
    user.password_reset_expires_at = _utc_now() + timedelta(minutes=30)
    db.add(user)
    db.commit()
    delivery = send_transactional_email(
        to_email=user.email,
        subject="PredictIQ Password Reset Request",
        text_body=(
            f"Hello {user.full_name},\n\n"
            f"Use this one-time password reset token within 30 minutes:\n{raw_token}\n"
        ),
        token_meta={"type": "password_reset", "token": raw_token, "email": user.email},
    )
    record_activity(
        db,
        action="PASSWORD_RESET_REQUESTED",
        category="security",
        resource_type="user",
        resource_id=str(user.id),
        ip_address=client_ip,
        description=f"Password reset initiated for {user.email}",
        user=user,
    )
    return {"status": "accepted", "delivery": delivery["provider"]}


def confirm_password_reset(
    db: Session, *, token: str, new_password: str, client_ip: str = "local"
) -> None:
    auth_rate_limiter.check_and_record(f"pw_reset_confirm:{client_ip}")
    validate_password_strength(new_password)
    tok_hash = hash_token(token)
    user = db.query(User).filter(User.password_reset_token_hash == tok_hash).first()
    if not user:
        raise ValidationError("Invalid or expired password reset token.")
    if not user.password_reset_expires_at or _as_utc(user.password_reset_expires_at) < _utc_now():
        user.password_reset_token_hash = None
        user.password_reset_expires_at = None
        db.add(user)
        db.commit()
        raise ValidationError("Password reset token has expired.")

    user.hashed_password = hash_password(new_password)
    user.password_reset_token_hash = None
    user.password_reset_expires_at = None
    user.failed_login_attempts = 0
    user.locked_until = None
    user.password_changed_at = _utc_now()
    db.add(user)
    db.commit()

    revoked = revoke_all_user_sessions(db, user_id=user.id, reason="password_reset")
    record_activity(
        db,
        action="PASSWORD_RESET_COMPLETED",
        category="security",
        resource_type="user",
        resource_id=str(user.id),
        ip_address=client_ip,
        description=f"Password reset completed for {user.email}; revoked {revoked} session(s).",
        user=user,
    )


def change_password(
    db: Session,
    *,
    user: User,
    current_password: str,
    new_password: str,
    current_session_id: Optional[str] = None,
    client_ip: str = "local",
) -> int:
    if user.email == "demo@predictiq.ai":
        raise ForbiddenError("Demo account password cannot be changed.")
    if not verify_password(current_password, user.hashed_password):
        raise UnauthorizedError("Current password is incorrect.")
    validate_password_strength(new_password)
    user.hashed_password = hash_password(new_password)
    user.password_changed_at = _utc_now()
    db.add(user)
    db.commit()
    revoked = revoke_all_user_sessions(
        db, user_id=user.id, reason="password_changed", exclude_session_id=current_session_id
    )
    record_activity(
        db,
        action="PASSWORD_CHANGED",
        category="security",
        resource_type="user",
        resource_id=str(user.id),
        ip_address=client_ip,
        description=f"Password updated for {user.email}; revoked {revoked} other session(s).",
        user=user,
    )
    return revoked


def create_api_key(
    db: Session,
    *,
    user: User,
    name: str,
    scopes: List[str],
    expires_in_days: int = 90,
) -> Tuple[ApiKey, str]:
    if user.email == "demo@predictiq.ai":
        raise ForbiddenError("Demo accounts cannot mint API keys.")
    if user.organization_id is None:
        org, ws = ensure_default_organization(db)
        user.organization_id = org.id
        user.workspace_id = ws.id
        db.add(user)
        db.commit()
    invalid = [s for s in scopes if s not in ALLOWED_API_KEY_SCOPES]
    if invalid:
        raise ValidationError(f"Unsupported API key scope(s): {invalid}")
    if user.role == "viewer" and any(s.endswith(":write") for s in scopes):
        raise ForbiddenError("Viewer role cannot create write-scoped API keys.")

    raw_key = f"piq_live_{generate_opaque_token(28)}"
    prefix = raw_key[:16]
    row = ApiKey(
        organization_id=user.organization_id,
        user_id=user.id,
        name=sanitize_text_input(name, max_length=120),
        key_prefix=prefix,
        key_hash=hash_token(raw_key),
        scopes_json=sorted(set(scopes)),
        expires_at=_utc_now() + timedelta(days=expires_in_days),
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    record_activity(
        db,
        action="API_KEY_CREATED",
        category="security",
        resource_type="api_key",
        resource_id=str(row.id),
        description=f"Created API key '{row.name}' ({prefix}...) with scopes {row.scopes_json}",
        user=user,
    )
    return row, raw_key


def revoke_api_key(db: Session, *, key_id: int, actor: User) -> ApiKey:
    key = (
        db.query(ApiKey)
        .filter(ApiKey.id == key_id, ApiKey.organization_id == actor.organization_id)
        .first()
    )
    if not key:
        raise NotFoundError(f"API key id={key_id} not found in your organization.")
    if key.user_id != actor.id and actor.role != "admin":
        raise ForbiddenError("Only the key owner or organization admin can revoke this API key.")
    key.revoked_at = _utc_now()
    db.add(key)
    db.commit()
    db.refresh(key)
    record_activity(
        db,
        action="API_KEY_REVOKED",
        category="security",
        resource_type="api_key",
        resource_id=str(key.id),
        description=f"Revoked API key '{key.name}' ({key.key_prefix}...)",
        user=actor,
    )
    return key


def authenticate_api_key(db: Session, raw_key: str) -> Tuple[User, List[str]]:
    row = db.query(ApiKey).filter(ApiKey.key_hash == hash_token(raw_key)).first()
    if not row or row.revoked_at is not None:
        raise UnauthorizedError("Invalid or revoked API key.")
    if row.expires_at and _as_utc(row.expires_at) < _utc_now():
        raise UnauthorizedError("API key has expired.")
    user = db.query(User).filter(User.id == row.user_id).first()
    if not user or not user.is_active:
        raise UnauthorizedError("API key owner account is inactive.")
    row.last_used_at = _utc_now()
    db.add(row)
    db.commit()
    return user, list(row.scopes_json or [])


def delete_own_account(db: Session, *, user: User, password: str, client_ip: str = "local") -> None:
    if user.email == "demo@predictiq.ai":
        raise ForbiddenError("The public interactive demo account cannot be deleted.")
    if not verify_password(password, user.hashed_password):
        raise UnauthorizedError("Password confirmation failed.")
    email = user.email
    uid = user.id
    org_id = user.organization_id
    revoke_all_user_sessions(db, user_id=uid, reason="account_deleted")
    db.query(ApiKey).filter(ApiKey.user_id == uid).delete()
    db.query(AssistantConversation).filter(AssistantConversation.user_id == uid).delete()
    db.delete(user)
    db.commit()
    record_activity(
        db,
        action="ACCOUNT_DELETED",
        category="security",
        resource_type="user",
        resource_id=str(uid),
        organization_id=org_id,
        ip_address=client_ip,
        description=f"User {email} permanently deleted their account and active sessions.",
    )


def delete_organization_and_data(
    db: Session, *, org_id: int, actor: User, client_ip: str = "local"
) -> Dict[str, Any]:
    org = db.query(Organization).filter(Organization.id == org_id).first()
    if not org:
        raise NotFoundError(f"Organization id={org_id} not found.")
    if org.is_demo or org.slug == DEMO_ORG_SLUG:
        raise ForbiddenError("The default demo organization cannot be deleted.")
    if actor.organization_id != org.id or actor.role != "admin":
        raise ForbiddenError("Only an administrator of this organization can delete workspace data.")

    from app.models.analytics_record import AnomalyTransaction, CustomerChurnRecord
    from app.models.etl_run import ETLRun
    from app.models.mlops_governance import FeatureSetVersion, InferenceLog, ModelAlert
    from app.models.prediction import PredictionResult
    from app.models.warehouse import FactSales
    from app.services.analytics_service import invalidate_analytics_cache

    storage = get_storage_adapter()
    datasets = db.query(Dataset).filter(Dataset.organization_id == org.id).all()
    ds_ids = [d.id for d in datasets]
    if ds_ids:
        db.query(FactSales).filter(FactSales.dataset_id.in_(ds_ids)).delete(synchronize_session=False)
        db.query(CustomerChurnRecord).filter(CustomerChurnRecord.dataset_id.in_(ds_ids)).delete(
            synchronize_session=False
        )
        db.query(AnomalyTransaction).filter(AnomalyTransaction.dataset_id.in_(ds_ids)).delete(
            synchronize_session=False
        )
        db.query(PredictionResult).filter(PredictionResult.dataset_id.in_(ds_ids)).delete(
            synchronize_session=False
        )
        db.query(ETLRun).filter(ETLRun.dataset_id.in_(ds_ids)).delete(synchronize_session=False)
        db.query(FeatureSetVersion).filter(FeatureSetVersion.dataset_id.in_(ds_ids)).delete(
            synchronize_session=False
        )
    for ds in datasets:
        storage.delete(ds.raw_storage_key)
        if ds.cleaned_storage_key:
            storage.delete(ds.cleaned_storage_key)
        db.delete(ds)

    db.query(PredictionResult).filter(PredictionResult.organization_id == org.id).delete(
        synchronize_session=False
    )
    db.query(ETLRun).filter(ETLRun.organization_id == org.id).delete(synchronize_session=False)
    db.query(InferenceLog).filter(InferenceLog.organization_id == org.id).delete(synchronize_session=False)
    db.query(ModelAlert).filter(ModelAlert.organization_id == org.id).delete(synchronize_session=False)
    db.query(FeatureSetVersion).filter(FeatureSetVersion.organization_id == org.id).delete(
        synchronize_session=False
    )
    deleted_docs = db.query(KnowledgeDocument).filter(KnowledgeDocument.organization_id == org.id).delete()
    deleted_convs = db.query(AssistantConversation).filter(AssistantConversation.organization_id == org.id).delete()
    deleted_runs = db.query(MLModelRun).filter(MLModelRun.organization_id == org.id).delete()
    deleted_mon = db.query(MonitoringReport).filter(MonitoringReport.organization_id == org.id).delete()
    db.query(ApiKey).filter(ApiKey.organization_id == org.id).delete()
    db.query(UserSession).filter(UserSession.organization_id == org.id).delete()

    org_name = org.name
    db.delete(org)
    db.commit()
    invalidate_analytics_cache()

    record_activity(
        db,
        action="ORGANIZATION_DELETED",
        category="tenant",
        resource_type="organization",
        resource_id=str(org_id),
        ip_address=client_ip,
        description=(
            f"Deleted organization '{org_name}' (id={org_id}) including {len(datasets)} dataset(s), "
            f"{deleted_docs} RAG doc(s), {deleted_runs} model run(s)."
        ),
        user=actor,
    )
    return {
        "organization_id": org_id,
        "deleted_datasets": len(datasets),
        "deleted_documents": int(deleted_docs),
        "deleted_conversations": int(deleted_convs),
        "deleted_model_runs": int(deleted_runs),
        "deleted_monitoring_reports": int(deleted_mon),
    }


def update_user_role(
    db: Session, user_id: int, role: str, is_active: bool | None, actor: User
) -> User:
    target = db.query(User).filter(User.id == user_id).first()
    if not target:
        raise NotFoundError(f"User id={user_id} not found.")
    if actor.organization_id is not None and target.organization_id != actor.organization_id:
        raise ForbiddenError("Cross-tenant user administration is forbidden.")
    target.role = role
    if is_active is not None:
        target.is_active = is_active
        if not is_active:
            revoke_all_user_sessions(db, user_id=target.id, reason="account_deactivated")
    db.add(target)
    db.commit()
    db.refresh(target)
    record_activity(
        db,
        action="USER_ROLE_UPDATED",
        category="auth",
        resource_type="user",
        resource_id=str(target.id),
        description=f"Updated {target.email} role to {target.role} (active={target.is_active})",
        user=actor,
    )
    return target


def ensure_public_demo_user(db: Session) -> User | None:
    """Ensure the isolated read-only interactive demo viewer user exists with an unguessable password."""
    settings = get_settings()
    if not settings.public_demo_enabled:
        return None
    org, ws = ensure_default_organization(db)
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
        if existing.organization_id is None:
            existing.organization_id = org.id
            existing.workspace_id = ws.id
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
        organization_id=org.id,
        workspace_id=ws.id,
        is_active=True,
        email_verified=True,
    )
    db.add(demo_user)
    db.commit()
    db.refresh(demo_user)
    return demo_user


def issue_public_demo_token(
    db: Session, client_ip: str = "local", user_agent: str = ""
) -> Tuple[str, User, str, str]:
    """Issue a scoped short-lived read-only viewer token for interactive product exploration."""
    settings = get_settings()
    if not settings.public_demo_enabled:
        raise ForbiddenError("Public demonstration mode is disabled on this environment.")
    auth_rate_limiter.check_and_record(f"demo:{client_ip}")
    demo_user = ensure_public_demo_user(db)
    if not demo_user or not demo_user.is_active:
        raise ForbiddenError("Public demonstration user is unavailable.")

    demo_user.last_login_at = _utc_now()
    db.add(demo_user)
    db.commit()
    db.refresh(demo_user)

    token, refresh_tok, sid = _issue_session_tokens(
        db,
        user=demo_user,
        client_ip=client_ip,
        user_agent=user_agent,
        access_ttl_minutes=60,
        extra_claims={"is_demo": True},
    )
    return token, demo_user, refresh_tok, sid


def ensure_demo_users(db: Session) -> None:
    """Provision local demonstration accounts strictly in local development/test mode."""
    settings = get_settings()
    ensure_public_demo_user(db)
    if not settings.demo_accounts_enabled:
        return
    org, ws = ensure_default_organization(db)
    demo_accounts = [
        ("admin@predictiq.ai", "Workspace Administrator", "PredictIQ#Admin2026", "admin"),
        ("analyst@predictiq.ai", "Maya Lin (Data Scientist)", "PredictIQ#Analyst2026", "analyst"),
        ("viewer@predictiq.ai", "Jordan Reed (Executive)", "PredictIQ#Viewer2026", "viewer"),
    ]
    created = False
    for email, full_name, pwd, role in demo_accounts:
        existing = db.query(User).filter(User.email == email).first()
        if not existing:
            db.add(
                User(
                    email=email,
                    full_name=full_name,
                    hashed_password=hash_password(pwd),
                    role=role,
                    organization_id=org.id,
                    workspace_id=ws.id,
                    is_active=True,
                    email_verified=True,
                )
            )
            created = True
        elif existing.organization_id is None:
            existing.organization_id = org.id
            existing.workspace_id = ws.id
            db.add(existing)
            created = True
    if created:
        db.commit()


def token_expiry_minutes() -> int:
    return get_settings().ACCESS_TOKEN_EXPIRE_MINUTES
