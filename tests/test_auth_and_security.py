"""Authentication, Argon2 hashing, JWT validation, RBAC, rate limiting, and log safety tests."""

import logging

from app.core.config import get_settings
from app.core.logging import SensitiveDataFilter
from app.core.security import create_access_token, hash_password, verify_password


def test_argon2_password_hashing():
    hashed = hash_password("StrongPass#2026")
    assert hashed.startswith("$argon2")
    assert verify_password("StrongPass#2026", hashed) is True
    assert verify_password("WrongPass", hashed) is False


def test_register_login_me_and_logout(client):
    reg = client.post(
        "/api/v1/auth/register",
        json={
            "email": "new.scientist@predictiq.ai",
            "full_name": "Test Scientist",
            "password": "SecurePassword#123",
        },
    )
    assert reg.status_code == 201
    token = reg.json()["access_token"]
    assert reg.json()["user"]["role"] == "analyst"

    me = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me.status_code == 200
    assert me.json()["email"] == "new.scientist@predictiq.ai"

    out = client.post("/api/v1/auth/logout", headers={"Authorization": f"Bearer {token}"})
    assert out.status_code == 200


def test_invalid_login_and_missing_token(client):
    bad = client.post(
        "/api/v1/auth/login",
        json={"email": "admin@predictiq.ai", "password": "wrong-password"},
    )
    assert bad.status_code == 401
    assert bad.json()["error_code"] == "UNAUTHORIZED"

    no_tok = client.get("/api/v1/auth/me")
    assert no_tok.status_code == 401


def test_tampered_jwt_rejected(client):
    token = create_access_token("admin@predictiq.ai", "admin")
    tampered = token[:-4] + "abcd"
    res = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {tampered}"})
    assert res.status_code == 401


def test_rbac_enforcement(client, admin_headers, analyst_headers, viewer_headers):
    # Viewer cannot generate synthetic data or modify settings
    v_res = client.post(
        "/api/v1/datasets/synthetic",
        headers=viewer_headers,
        json={"dataset_type": "retail_transactions"},
    )
    assert v_res.status_code == 403

    # Analyst cannot list users or update settings
    a_users = client.get("/api/v1/auth/users", headers=analyst_headers)
    assert a_users.status_code == 403

    # Admin can list users
    adm_users = client.get("/api/v1/auth/users", headers=admin_headers)
    assert adm_users.status_code == 200
    assert len(adm_users.json()) >= 3


def test_auth_rate_limiting(client, monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "AUTH_RATE_LIMIT_MAX_ATTEMPTS", 3)
    for _ in range(3):
        client.post(
            "/api/v1/auth/login",
            json={"email": "rate@predictiq.ai", "password": "bad"},
        )
    blocked = client.post(
        "/api/v1/auth/login",
        json={"email": "rate@predictiq.ai", "password": "bad"},
    )
    assert blocked.status_code == 429
    assert blocked.json()["error_code"] == "RATE_LIMITED"


def test_sensitive_data_filter():
    flt = SensitiveDataFilter()
    rec = logging.LogRecord("test", logging.INFO, "", 0, "msg", (), None)
    rec.password = "secret123"
    rec.access_token = "tok_abc"
    rec.safe_field = "ok"
    assert flt.filter(rec)
    assert rec.password == "***REDACTED***"
    assert rec.access_token == "***REDACTED***"
    assert rec.safe_field == "ok"


def test_expired_token_and_production_secret_guard(client, monkeypatch):
    from datetime import timedelta
    import pytest
    from app.core.config import Settings

    expired = create_access_token("admin@predictiq.ai", "admin", expires_delta=timedelta(seconds=-10))
    res = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {expired}"})
    assert res.status_code == 401

    with pytest.raises(ValueError, match="Production APP_ENV"):
        Settings(APP_ENV="production")


def test_demo_accounts_disabled_in_production(monkeypatch):
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker
    from app.core.database import Base
    from app.core.config import Settings
    from app.models.user import User
    from app.services import auth_service

    prod_settings = Settings(
        APP_ENV="production",
        SECRET_KEY="A" * 48,
        ENABLE_DEMO_ACCOUNTS=True,
    )
    assert prod_settings.demo_accounts_enabled is False
    monkeypatch.setattr(auth_service, "get_settings", lambda: prod_settings)

    mem_engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(bind=mem_engine)
    Sess = sessionmaker(bind=mem_engine)
    with Sess() as db:
        auth_service.ensure_demo_users(db)
        assert db.query(User).count() == 0


def test_cors_and_ssrf_and_filename_safety(client, analyst_headers):
    # Allowed CORS origin
    ok_cors = client.get("/api/v1/health", headers={"Origin": "http://localhost:5173"})
    assert ok_cors.headers.get("access-control-allow-origin") == "http://localhost:5173"

    # Disallowed CORS origin omitted
    bad_cors = client.get("/api/v1/health", headers={"Origin": "https://evil.example.com"})
    assert "access-control-allow-origin" not in bad_cors.headers

    # SSRF private/loopback/metadata blocked
    for ssrf_url in (
        "http://127.0.0.1:8000/api/v1/health",
        "http://169.254.169.254/latest/meta-data/",
        "http://10.0.0.1/internal.json",
        "http://localhost:11434/api/tags",
    ):
        r = client.post(
            "/api/v1/datasets/ingest-rest",
            headers=analyst_headers,
            json={"name": "SSRF Test", "url": ssrf_url, "dataset_type": "custom", "run_etl": False},
        )
        assert r.status_code == 422

    # Traversal / disallowed extension / empty upload blocked
    bad_ext = client.post(
        "/api/v1/datasets/upload",
        headers=analyst_headers,
        files={"file": ("../../payload.sh", b"echo pwn", "application/x-sh")},
    )
    assert bad_ext.status_code == 422
    empty_file = client.post(
        "/api/v1/datasets/upload",
        headers=analyst_headers,
        files={"file": ("empty.csv", b"", "text/csv")},
    )
    assert empty_file.status_code == 422
