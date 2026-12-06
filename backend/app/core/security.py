"""Argon2 password hashing, password policy, JWT + session claims, opaque tokens, and sanitization."""

import hashlib
import hmac
import re
import secrets
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, Optional

import jwt
from jwt import InvalidTokenError
from pwdlib import PasswordHash

from app.core.config import get_settings
from app.core.exceptions import UnauthorizedError, ValidationError

_password_hash = PasswordHash.recommended()
_SCRIPT_RE = re.compile(r"<\s*/?\s*script[^>]*>", re.IGNORECASE)
_EVENT_HANDLER_RE = re.compile(r"\bon[a-z]+\s*=", re.IGNORECASE)


def hash_password(password: str) -> str:
    """Hash a plaintext password using Argon2id."""
    return _password_hash.hash(password)


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """Verify a plaintext password against a stored Argon2 hash."""
    try:
        return _password_hash.verify(plain_password, hashed_password)
    except Exception:
        return False


def validate_password_strength(password: str) -> None:
    """Enforce enterprise password complexity (length >= 8, mixed case, digit, symbol)."""
    if len(password) < 8 or len(password) > 128:
        raise ValidationError("Password must be between 8 and 128 characters.")
    if not any(c.isupper() for c in password):
        raise ValidationError("Password must contain at least one uppercase letter.")
    if not any(c.islower() for c in password):
        raise ValidationError("Password must contain at least one lowercase letter.")
    if not any(c.isdigit() for c in password):
        raise ValidationError("Password must contain at least one digit.")
    if not any(not c.isalnum() for c in password):
        raise ValidationError("Password must contain at least one special character.")


def generate_opaque_token(nbytes: int = 32) -> str:
    """Generate a URL-safe cryptographically secure opaque token."""
    return secrets.token_urlsafe(nbytes)


def hash_token(raw_token: str) -> str:
    """Return SHA-256 hex digest of an opaque refresh/reset/verification/API token."""
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def constant_time_equals(a: str, b: str) -> bool:
    return hmac.compare_digest(a.encode("utf-8"), b.encode("utf-8"))


def sanitize_text_input(text: str, max_length: int = 2000) -> str:
    """Strip dangerous script tags, inline JS handlers, and NUL control characters."""
    cleaned = text.replace("\x00", "")
    cleaned = _SCRIPT_RE.sub("", cleaned)
    cleaned = _EVENT_HANDLER_RE.sub("", cleaned)
    return cleaned.strip()[:max_length]


def create_access_token(
    subject: str,
    role: str,
    expires_delta: Optional[timedelta] = None,
    extra_claims: Optional[Dict[str, Any]] = None,
    jti: Optional[str] = None,
    session_id: Optional[str] = None,
    organization_id: Optional[int] = None,
) -> str:
    """Issue a signed HS256 JWT access token with expiration, jti, session_id, and tenant claim."""
    settings = get_settings()
    now = datetime.now(timezone.utc)
    expire = now + (
        expires_delta or timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
    )
    payload: Dict[str, Any] = {
        "sub": subject,
        "role": role,
        "type": "access",
        "jti": jti or uuid.uuid4().hex,
        "exp": expire,
        "iat": now,
    }
    if session_id:
        payload["sid"] = session_id
    if organization_id is not None:
        payload["org_id"] = organization_id
    if extra_claims:
        payload.update(extra_claims)
    return jwt.encode(payload, settings.SECRET_KEY, algorithm=settings.JWT_ALGORITHM)


def decode_access_token(token: str) -> Dict[str, Any]:
    """Decode and validate a JWT bearer token."""
    settings = get_settings()
    try:
        payload = jwt.decode(
            token, settings.SECRET_KEY, algorithms=[settings.JWT_ALGORITHM]
        )
        if not payload.get("sub"):
            raise UnauthorizedError("Invalid authentication token payload.")
        if payload.get("type") not in (None, "access"):
            raise UnauthorizedError("Invalid token type.")
        return payload
    except InvalidTokenError as exc:
        raise UnauthorizedError("Invalid or expired authentication token.") from exc


def redact_uri_credentials(uri: str) -> str:
    """Mask embedded username/password pairs inside database or tracking URIs."""
    if not uri:
        return uri
    return re.sub(r"://([^:/@]+):([^/@]+)@", r"://\1:***REDACTED***@", uri)
