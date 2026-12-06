"""Authentication, refresh rotation, session revocation, password reset, orgs, workspaces & API keys."""

from typing import Any, Dict, List

from fastapi import APIRouter, Depends, Request, Response, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_roles
from app.core.config import get_settings
from app.core.database import get_db
from app.core.exceptions import ForbiddenError, NotFoundError
from app.models.organization import ApiKey, Organization, UserSession, Workspace
from app.models.user import User
from app.schemas.auth import (
    ApiKeyCreateRequest,
    ApiKeyOut,
    ChangePasswordRequest,
    DeleteAccountRequest,
    OrganizationCreateRequest,
    OrganizationOut,
    PasswordResetConfirm,
    PasswordResetRequest,
    RefreshTokenRequest,
    SessionOut,
    TokenResponse,
    UserLogin,
    UserOut,
    UserRegister,
    UserRoleUpdate,
    VerifyEmailRequest,
    WorkspaceCreateRequest,
    WorkspaceOut,
)
from app.schemas.common import MessageResponse
from app.services import auth_service

router = APIRouter(prefix="/auth", tags=["Authentication & Multi-Tenancy"])


def _serialize_user(db: Session, user: User) -> UserOut:
    out = UserOut.model_validate(user)
    out.is_demo = user.email == "demo@predictiq.ai"
    if user.organization_id:
        org = db.query(Organization).filter(Organization.id == user.organization_id).first()
        out.organization_name = org.name if org else None
    if user.workspace_id:
        ws = db.query(Workspace).filter(Workspace.id == user.workspace_id).first()
        out.workspace_name = ws.name if ws else None
    return out


def _set_no_store(response: Response) -> None:
    response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate"
    response.headers["Pragma"] = "no-cache"


@router.get("/public-config")
def get_public_auth_config() -> Dict[str, Any]:
    settings = get_settings()
    return {
        "public_demo_enabled": settings.public_demo_enabled,
        "dev_accounts_enabled": settings.demo_accounts_enabled,
        "self_registration_enabled": settings.self_registration_enabled,
        "email_verification_required": settings.REQUIRE_EMAIL_VERIFICATION,
        "environment": settings.APP_ENV,
        "self_registration_role": "viewer" if settings.APP_ENV.lower() == "production" else "analyst",
    }


@router.post("/demo", response_model=TokenResponse)
def login_public_demo(
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> TokenResponse:
    _set_no_store(response)
    client_ip = request.client.host if request.client else "local"
    ua = request.headers.get("user-agent", "")
    token, demo_user, refresh_tok, sid = auth_service.issue_public_demo_token(
        db, client_ip=client_ip, user_agent=ua
    )
    return TokenResponse(
        access_token=token,
        refresh_token=refresh_tok,
        session_id=sid,
        expires_in_minutes=60,
        user=_serialize_user(db, demo_user),
    )


@router.post("/register", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
def register(
    payload: UserRegister,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> TokenResponse:
    _set_no_store(response)
    client_ip = request.client.host if request.client else "local"
    ua = request.headers.get("user-agent", "")
    user = auth_service.register_user(db, payload, client_ip=client_ip)
    if get_settings().REQUIRE_EMAIL_VERIFICATION and not user.email_verified:
        # Return 201 without active token until email verified
        return TokenResponse(
            access_token="",
            refresh_token=None,
            session_id=None,
            expires_in_minutes=0,
            user=_serialize_user(db, user),
        )
    token, logged_in_user, refresh_tok, sid = auth_service.authenticate_user(
        db,
        UserLogin(email=user.email, password=payload.password),
        client_ip=client_ip,
        user_agent=ua,
    )
    return TokenResponse(
        access_token=token,
        refresh_token=refresh_tok,
        session_id=sid,
        expires_in_minutes=auth_service.token_expiry_minutes(),
        user=_serialize_user(db, logged_in_user),
    )


@router.post("/login", response_model=TokenResponse)
def login(
    payload: UserLogin,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> TokenResponse:
    _set_no_store(response)
    client_ip = request.client.host if request.client else "local"
    ua = request.headers.get("user-agent", "")
    token, user, refresh_tok, sid = auth_service.authenticate_user(
        db, payload, client_ip=client_ip, user_agent=ua
    )
    return TokenResponse(
        access_token=token,
        refresh_token=refresh_tok,
        session_id=sid,
        expires_in_minutes=auth_service.token_expiry_minutes(),
        user=_serialize_user(db, user),
    )


@router.post("/refresh", response_model=TokenResponse)
def refresh_session(
    payload: RefreshTokenRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> TokenResponse:
    _set_no_store(response)
    client_ip = request.client.host if request.client else "local"
    ua = request.headers.get("user-agent", "")
    access_tok, new_refresh, sid, user = auth_service.rotate_refresh_token(
        db, refresh_token=payload.refresh_token, client_ip=client_ip, user_agent=ua
    )
    return TokenResponse(
        access_token=access_tok,
        refresh_token=new_refresh,
        session_id=sid,
        expires_in_minutes=auth_service.token_expiry_minutes(),
        user=_serialize_user(db, user),
    )


@router.post("/logout", response_model=MessageResponse)
def logout(
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MessageResponse:
    client_ip = request.client.host if request.client else "local"
    sid = getattr(request.state, "session_id", None)
    auth_service.logout_user(db, current_user, session_id=sid, ip_address=client_ip)
    return MessageResponse(message="Signed out, session revoked, and recorded in audit trail.")


@router.post("/logout-all", response_model=MessageResponse)
def logout_all_sessions(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MessageResponse:
    count = auth_service.revoke_all_user_sessions(
        db, user_id=current_user.id, reason="user_logout_all"
    )
    return MessageResponse(
        message=f"Revoked {count} active session(s).",
        detail={"revoked_sessions": count},
    )


@router.get("/sessions", response_model=List[SessionOut])
def list_my_sessions(
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> List[SessionOut]:
    current_sid = getattr(request.state, "session_id", None)
    rows = (
        db.query(UserSession)
        .filter(UserSession.user_id == current_user.id)
        .order_by(UserSession.created_at.desc())
        .limit(20)
        .all()
    )
    out: List[SessionOut] = []
    for r in rows:
        item = SessionOut.model_validate(r)
        item.is_current = r.session_id == current_sid
        out.append(item)
    return out


@router.delete("/sessions/{session_id}", response_model=MessageResponse)
def revoke_specific_session(
    session_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MessageResponse:
    sess = (
        db.query(UserSession)
        .filter(UserSession.session_id == session_id, UserSession.user_id == current_user.id)
        .first()
    )
    if not sess:
        raise NotFoundError(f"Session '{session_id}' not found.")
    auth_service.revoke_session(db, session_id=session_id, user=current_user, reason="manual_revoke")
    return MessageResponse(message=f"Session '{session_id}' revoked.")


@router.post("/verify-email", response_model=MessageResponse)
def verify_email(
    payload: VerifyEmailRequest,
    db: Session = Depends(get_db),
) -> MessageResponse:
    user = auth_service.verify_email_token(db, payload.token)
    return MessageResponse(message=f"Email '{user.email}' verified successfully.")


@router.post("/resend-verification", response_model=MessageResponse)
def resend_verification(
    payload: PasswordResetRequest,
    request: Request,
    db: Session = Depends(get_db),
) -> MessageResponse:
    client_ip = request.client.host if request.client else "local"
    res = auth_service.resend_verification_email(db, payload.email, client_ip=client_ip)
    return MessageResponse(
        message="If an unverified account exists for that email, a verification link has been sent.",
        detail=res,
    )


@router.post("/password-reset/request", response_model=MessageResponse)
def request_password_reset(
    payload: PasswordResetRequest,
    request: Request,
    db: Session = Depends(get_db),
) -> MessageResponse:
    client_ip = request.client.host if request.client else "local"
    res = auth_service.request_password_reset(db, payload.email, client_ip=client_ip)
    return MessageResponse(
        message="If an active account matches that email, password reset instructions have been issued.",
        detail=res,
    )


@router.post("/password-reset/confirm", response_model=MessageResponse)
def confirm_password_reset(
    payload: PasswordResetConfirm,
    request: Request,
    db: Session = Depends(get_db),
) -> MessageResponse:
    client_ip = request.client.host if request.client else "local"
    auth_service.confirm_password_reset(
        db, token=payload.token, new_password=payload.new_password, client_ip=client_ip
    )
    return MessageResponse(message="Password updated and all prior sessions revoked.")


@router.post("/change-password", response_model=MessageResponse)
def change_password(
    payload: ChangePasswordRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MessageResponse:
    client_ip = request.client.host if request.client else "local"
    sid = getattr(request.state, "session_id", None)
    revoked = auth_service.change_password(
        db,
        user=current_user,
        current_password=payload.current_password,
        new_password=payload.new_password,
        current_session_id=sid,
        client_ip=client_ip,
    )
    return MessageResponse(
        message=f"Password updated cleanly; revoked {revoked} other active session(s).",
        detail={"revoked_sessions": revoked},
    )


@router.get("/me", response_model=UserOut)
def get_me(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> UserOut:
    return _serialize_user(db, current_user)


@router.delete("/me", response_model=MessageResponse)
def delete_my_account(
    payload: DeleteAccountRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MessageResponse:
    client_ip = request.client.host if request.client else "local"
    auth_service.delete_own_account(
        db, user=current_user, password=payload.password, client_ip=client_ip
    )
    return MessageResponse(message="Account and active sessions permanently deleted.")


@router.get("/users", response_model=List[UserOut])
def list_users(
    admin: User = Depends(require_roles(["admin"])),
    db: Session = Depends(get_db),
) -> List[UserOut]:
    q = db.query(User)
    if admin.organization_id is not None:
        q = q.filter(User.organization_id == admin.organization_id)
    users = q.order_by(User.id.asc()).all()
    return [_serialize_user(db, u) for u in users]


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
    return _serialize_user(db, updated)


# ---- Multi-Tenant Organization & Workspace Management ----

@router.get("/organizations", response_model=List[OrganizationOut])
def list_my_organizations(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> List[OrganizationOut]:
    if current_user.organization_id is None:
        return []
    orgs = db.query(Organization).filter(Organization.id == current_user.organization_id).all()
    return [OrganizationOut.model_validate(o) for o in orgs]


@router.post("/organizations", response_model=OrganizationOut, status_code=status.HTTP_201_CREATED)
def create_organization(
    payload: OrganizationCreateRequest,
    admin: User = Depends(require_roles(["admin"])),
    db: Session = Depends(get_db),
) -> OrganizationOut:
    org, _ws = auth_service.create_organization_with_workspace(
        db, name=payload.name, plan_tier=payload.plan_tier, actor=admin
    )
    return OrganizationOut.model_validate(org)


@router.delete("/organizations/{org_id}", response_model=MessageResponse)
def delete_organization(
    org_id: int,
    request: Request,
    admin: User = Depends(require_roles(["admin"])),
    db: Session = Depends(get_db),
) -> MessageResponse:
    client_ip = request.client.host if request.client else "local"
    summary = auth_service.delete_organization_and_data(
        db, org_id=org_id, actor=admin, client_ip=client_ip
    )
    return MessageResponse(message="Organization and all tenant workspace data purged.", detail=summary)


@router.get("/workspaces", response_model=List[WorkspaceOut])
def list_my_workspaces(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> List[WorkspaceOut]:
    if current_user.organization_id is None:
        return []
    rows = (
        db.query(Workspace)
        .filter(Workspace.organization_id == current_user.organization_id)
        .order_by(Workspace.id.asc())
        .all()
    )
    return [WorkspaceOut.model_validate(w) for w in rows]


@router.post("/workspaces", response_model=WorkspaceOut, status_code=status.HTTP_201_CREATED)
def create_my_workspace(
    payload: WorkspaceCreateRequest,
    admin: User = Depends(require_roles(["admin"])),
    db: Session = Depends(get_db),
) -> WorkspaceOut:
    if admin.organization_id is None:
        raise ForbiddenError("User must belong to an organization to create workspaces.")
    ws = auth_service.create_workspace(
        db,
        organization_id=admin.organization_id,
        name=payload.name,
        description=payload.description,
        actor=admin,
    )
    return WorkspaceOut.model_validate(ws)


# ---- Scoped Least-Privilege API Keys ----

@router.get("/api-keys", response_model=List[ApiKeyOut])
def list_api_keys(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> List[ApiKeyOut]:
    if current_user.email == "demo@predictiq.ai":
        return []
    q = db.query(ApiKey).filter(ApiKey.organization_id == current_user.organization_id)
    if current_user.role != "admin":
        q = q.filter(ApiKey.user_id == current_user.id)
    return [ApiKeyOut.model_validate(k) for k in q.order_by(ApiKey.created_at.desc()).all()]


@router.post("/api-keys", response_model=ApiKeyOut, status_code=status.HTTP_201_CREATED)
def mint_api_key(
    payload: ApiKeyCreateRequest,
    response: Response,
    current_user: User = Depends(require_roles(["admin", "analyst"])),
    db: Session = Depends(get_db),
) -> ApiKeyOut:
    _set_no_store(response)
    row, raw_key = auth_service.create_api_key(
        db,
        user=current_user,
        name=payload.name,
        scopes=payload.scopes,
        expires_in_days=payload.expires_in_days,
    )
    out = ApiKeyOut.model_validate(row)
    out.raw_key = raw_key
    return out


@router.delete("/api-keys/{key_id}", response_model=MessageResponse)
def revoke_my_api_key(
    key_id: int,
    current_user: User = Depends(require_roles(["admin", "analyst"])),
    db: Session = Depends(get_db),
) -> MessageResponse:
    auth_service.revoke_api_key(db, key_id=key_id, actor=current_user)
    return MessageResponse(message=f"API key #{key_id} revoked.")
