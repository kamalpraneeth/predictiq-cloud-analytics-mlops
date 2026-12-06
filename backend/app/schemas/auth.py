"""Authentication, session rotation, multi-tenancy, password reset, and API key schemas."""

from datetime import datetime
from typing import List, Literal, Optional

from pydantic import BaseModel, ConfigDict, EmailStr, Field

RoleType = Literal["admin", "analyst", "viewer"]


class UserRegister(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: EmailStr
    full_name: str = Field(..., min_length=2, max_length=120)
    password: str = Field(..., min_length=8, max_length=128)
    organization_name: Optional[str] = Field(default=None, min_length=2, max_length=160)


class UserLogin(BaseModel):
    email: EmailStr
    password: str = Field(..., min_length=1, max_length=128)


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    email: EmailStr
    full_name: str
    role: str
    organization_id: Optional[int] = None
    workspace_id: Optional[int] = None
    organization_name: Optional[str] = None
    workspace_name: Optional[str] = None
    is_active: bool
    email_verified: bool = True
    is_demo: bool = False
    created_at: datetime
    last_login_at: Optional[datetime] = None


class TokenResponse(BaseModel):
    access_token: str
    refresh_token: Optional[str] = None
    session_id: Optional[str] = None
    token_type: str = "bearer"
    expires_in_minutes: int
    user: UserOut


class RefreshTokenRequest(BaseModel):
    refresh_token: str = Field(..., min_length=16, max_length=512)


class UserRoleUpdate(BaseModel):
    role: RoleType
    is_active: Optional[bool] = None


class PasswordResetRequest(BaseModel):
    email: EmailStr


class PasswordResetConfirm(BaseModel):
    token: str = Field(..., min_length=16, max_length=256)
    new_password: str = Field(..., min_length=8, max_length=128)


class ChangePasswordRequest(BaseModel):
    current_password: str = Field(..., min_length=1, max_length=128)
    new_password: str = Field(..., min_length=8, max_length=128)


class VerifyEmailRequest(BaseModel):
    token: str = Field(..., min_length=16, max_length=256)


class DeleteAccountRequest(BaseModel):
    password: str = Field(..., min_length=1, max_length=128)
    confirm_phrase: Literal["DELETE MY ACCOUNT"] = "DELETE MY ACCOUNT"


class SessionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    session_id: str
    ip_address: Optional[str] = None
    user_agent: Optional[str] = None
    expires_at: datetime
    revoked_at: Optional[datetime] = None
    revoked_reason: Optional[str] = None
    created_at: datetime
    last_used_at: Optional[datetime] = None
    is_current: bool = False


class OrganizationCreateRequest(BaseModel):
    name: str = Field(..., min_length=2, max_length=160)
    plan_tier: Literal["enterprise", "team", "starter"] = "enterprise"


class OrganizationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    slug: str
    plan_tier: str
    is_demo: bool
    is_active: bool
    created_at: datetime


class WorkspaceCreateRequest(BaseModel):
    name: str = Field(..., min_length=2, max_length=160)
    description: Optional[str] = Field(default=None, max_length=400)


class WorkspaceOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    organization_id: int
    name: str
    slug: str
    description: Optional[str] = None
    is_default: bool
    created_at: datetime


class ApiKeyCreateRequest(BaseModel):
    name: str = Field(..., min_length=2, max_length=120)
    scopes: List[str] = Field(default_factory=lambda: ["analytics:read", "predictions:read"])
    expires_in_days: int = Field(default=90, ge=1, le=365)


class ApiKeyOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    key_prefix: str
    scopes_json: List[str]
    expires_at: Optional[datetime] = None
    revoked_at: Optional[datetime] = None
    last_used_at: Optional[datetime] = None
    created_at: datetime
    raw_key: Optional[str] = None
