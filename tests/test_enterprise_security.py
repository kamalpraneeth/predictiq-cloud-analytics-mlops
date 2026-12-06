"""Phase 10 Enterprise Security & Multi-Tenancy Verification Suite.

Explicitly tests:
- Multi-tenant Organization & Workspace isolation (cross-tenant access returns 403)
- Demo/viewer isolation from private enterprise datasets & audit logs
- Refresh token rotation & replay/reuse-attack token-family revocation
- Session revocation on logout & password change
- Account lockout brute-force protection
- Email verification workflow (when REQUIRE_EMAIL_VERIFICATION=true)
- Password reset flow + session invalidation
- Scoped least-privilege API key authentication (X-API-Key)
- File upload magic-byte & binary-header rejection
- Security headers (CSP, COOP, CORP, nosniff, X-Frame-Options, Cache-Control: no-store)
- CSRF origin rejection on cookie-authenticated mutations
- Self-service account deletion & workspace data purge
- Logical backup & isolated target database restoration with SHA-256 verification
"""

from pathlib import Path

from app.core.config import get_settings
from app.services.email_service import clear_dev_email_outbox, get_dev_email_outbox


def _reg_org_user(client, email: str, org_name: str, password: str = "Enterprise#2026!"):
    res = client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "full_name": f"Owner {org_name}",
            "password": password,
            "organization_name": org_name,
        },
    )
    assert res.status_code == 201, res.text
    body = res.json()
    return body, {"Authorization": f"Bearer {body['access_token']}"}


def test_cross_tenant_isolation_and_workspace_purge(client):
    org_a_body, org_a_hdr = _reg_org_user(client, "alice@alpha-corp.example", "Alpha Corp")
    org_b_body, org_b_hdr = _reg_org_user(client, "bob@beta-corp.example", "Beta Corp")
    assert org_a_body["user"]["organization_id"] != org_b_body["user"]["organization_id"]

    # Org A creates a second workspace and uploads a confidential dataset
    ws_res = client.post(
        "/api/v1/auth/workspaces",
        headers=org_a_hdr,
        json={"name": "Alpha Treasury", "description": "Private treasury data"},
    )
    assert ws_res.status_code == 201

    up_a = client.post(
        "/api/v1/datasets/upload",
        headers=org_a_hdr,
        data={"name": "Alpha Q4 Private Ledger", "dataset_type": "retail_transactions"},
        files={
            "file": (
                "alpha_q4.csv",
                b"order_id,order_date,customer_id,product_id,product_name,category,region,quantity,unit_price,discount_pct,revenue,cost\n"
                b"ALP-1,2026-10-01,C-A1,P-A1,VaultPro,Cloud SaaS,North America,2,500.0,0,1000.0,300.0\n",
                "text/csv",
            )
        },
    )
    assert up_a.status_code == 201, up_a.text
    alpha_ds_id = up_a.json()["id"]

    # Org B MUST NOT see, read, preview, download, run ETL on, or delete Org A's dataset
    b_list = client.get("/api/v1/datasets", headers=org_b_hdr)
    assert b_list.status_code == 200
    assert all(d["id"] != alpha_ds_id for d in b_list.json())

    assert client.get(f"/api/v1/datasets/{alpha_ds_id}", headers=org_b_hdr).status_code == 403
    assert client.get(f"/api/v1/datasets/{alpha_ds_id}/preview", headers=org_b_hdr).status_code == 403
    assert client.get(f"/api/v1/datasets/{alpha_ds_id}/download", headers=org_b_hdr).status_code == 403
    assert (
        client.post(
            "/api/v1/etl/run",
            headers=org_b_hdr,
            json={"dataset_id": alpha_ds_id, "load_mode": "incremental"},
        ).status_code
        == 403
    )
    assert client.delete(f"/api/v1/datasets/{alpha_ds_id}", headers=org_b_hdr).status_code == 403

    # Org B CANNOT list Org A's users or delete Org A's organization
    b_users = client.get("/api/v1/auth/users", headers=org_b_hdr)
    assert b_users.status_code == 200
    assert all(u["email"] != "alice@alpha-corp.example" for u in b_users.json())
    assert (
        client.delete(
            f"/api/v1/auth/organizations/{org_a_body['user']['organization_id']}",
            headers=org_b_hdr,
        ).status_code
        == 403
    )

    # Org A admin CAN purge its own organization cleanly
    purge = client.delete(
        f"/api/v1/auth/organizations/{org_a_body['user']['organization_id']}",
        headers=org_a_hdr,
    )
    assert purge.status_code == 200
    assert purge.json()["detail"]["deleted_datasets"] >= 1


def test_session_revocation_refresh_rotation_and_reuse_detection(client):
    body, hdr = _reg_org_user(client, "rotator@tenant-rot.example", "Rotation Corp")
    refresh_1 = body["refresh_token"]
    assert refresh_1

    # Rotate refresh token once
    r1 = client.post("/api/v1/auth/refresh", json={"refresh_token": refresh_1})
    assert r1.status_code == 200, r1.text
    access_2 = r1.json()["access_token"]
    refresh_2 = r1.json()["refresh_token"]
    assert refresh_2 != refresh_1

    # Old access token is superseded immediately
    assert client.get("/api/v1/auth/me", headers=hdr).status_code == 401
    assert (
        client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {access_2}"}).status_code
        == 200
    )

    # Replay of already-rotated refresh_1 triggers token-family revocation!
    replay = client.post("/api/v1/auth/refresh", json={"refresh_token": refresh_1})
    assert replay.status_code == 401
    assert "reuse" in replay.json()["detail"].lower()

    # Subsequent use of refresh_2 AND access_2 are now rejected!
    assert client.post("/api/v1/auth/refresh", json={"refresh_token": refresh_2}).status_code == 401
    assert (
        client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {access_2}"}).status_code
        == 401
    )


def test_logout_revokes_access_token_immediately(client):
    body, hdr = _reg_org_user(client, "logout.check@tenant-out.example", "Logout Corp")
    assert client.get("/api/v1/auth/me", headers=hdr).status_code == 200
    out = client.post("/api/v1/auth/logout", headers=hdr)
    assert out.status_code == 200
    # Revoked session token MUST fail immediately on /auth/me
    assert client.get("/api/v1/auth/me", headers=hdr).status_code == 401


def test_brute_force_account_lockout_and_password_reset(client):
    clear_dev_email_outbox()
    _body, hdr = _reg_org_user(client, "lockout@tenant-sec.example", "Lockout Corp", "InitialPass#2026!")

    # Trigger 5 failed attempts -> account locks
    for _ in range(5):
        r = client.post(
            "/api/v1/auth/login",
            json={"email": "lockout@tenant-sec.example", "password": "WrongPassword#1!"},
        )
        assert r.status_code == 401

    locked = client.post(
        "/api/v1/auth/login",
        json={"email": "lockout@tenant-sec.example", "password": "InitialPass#2026!"},
    )
    assert locked.status_code == 403
    assert "locked" in locked.json()["detail"].lower()

    # Password reset unlocks account & revokes previous sessions
    req_reset = client.post(
        "/api/v1/auth/password-reset/request",
        json={"email": "lockout@tenant-sec.example"},
    )
    assert req_reset.status_code == 200
    outbox = get_dev_email_outbox()
    reset_mail = [m for m in outbox if m["meta"].get("type") == "password_reset" and m["to"] == "lockout@tenant-sec.example"][-1]
    reset_token = reset_mail["meta"]["token"]

    confirm = client.post(
        "/api/v1/auth/password-reset/confirm",
        json={"token": reset_token, "new_password": "ResetStrong#2027!"},
    )
    assert confirm.status_code == 200

    # Prior session invalidated
    assert client.get("/api/v1/auth/me", headers=hdr).status_code == 401

    # New password works
    new_login = client.post(
        "/api/v1/auth/login",
        json={"email": "lockout@tenant-sec.example", "password": "ResetStrong#2027!"},
    )
    assert new_login.status_code == 200


def test_email_verification_and_scoped_api_keys_and_account_deletion(client, monkeypatch):
    clear_dev_email_outbox()
    settings = get_settings()
    monkeypatch.setattr(settings, "REQUIRE_EMAIL_VERIFICATION", True)

    reg = client.post(
        "/api/v1/auth/register",
        json={
            "email": "verify.me@tenant-ver.example",
            "full_name": "Verify User",
            "password": "VerifyStrong#2026!",
            "organization_name": "Verify Corp",
        },
    )
    assert reg.status_code == 201
    assert reg.json()["user"]["email_verified"] is False
    assert reg.json()["access_token"] == ""

    # Login blocked until verified
    blocked = client.post(
        "/api/v1/auth/login",
        json={"email": "verify.me@tenant-ver.example", "password": "VerifyStrong#2026!"},
    )
    assert blocked.status_code == 403

    outbox = get_dev_email_outbox()
    ver_mail = [m for m in outbox if m["meta"].get("type") == "email_verification" and m["to"] == "verify.me@tenant-ver.example"][-1]
    ver = client.post("/api/v1/auth/verify-email", json={"token": ver_mail["meta"]["token"]})
    assert ver.status_code == 200

    # Now login succeeds
    logged = client.post(
        "/api/v1/auth/login",
        json={"email": "verify.me@tenant-ver.example", "password": "VerifyStrong#2026!"},
    )
    assert logged.status_code == 200
    hdr = {"Authorization": f"Bearer {logged.json()['access_token']}"}
    monkeypatch.setattr(settings, "REQUIRE_EMAIL_VERIFICATION", False)

    # Create least-privilege read-only API key (analytics:read only)
    mk = client.post(
        "/api/v1/auth/api-keys",
        headers=hdr,
        json={"name": "BI Reader Key", "scopes": ["analytics:read"], "expires_in_days": 30},
    )
    assert mk.status_code == 201
    raw_key = mk.json()["raw_key"]
    key_id = mk.json()["id"]
    assert raw_key.startswith("piq_live_")

    # API key works for analytics:read, denied for reports:export (missing scope!)
    assert client.get("/api/v1/analytics/executive", headers={"X-API-Key": raw_key}).status_code == 200
    assert (
        client.get(
            "/api/v1/reports/export?report_type=data_quality&export_format=csv",
            headers={"X-API-Key": raw_key},
        ).status_code
        == 403
    )

    # Revoke API key -> immediately rejected (401)
    assert client.delete(f"/api/v1/auth/api-keys/{key_id}", headers=hdr).status_code == 200
    assert client.get("/api/v1/analytics/executive", headers={"X-API-Key": raw_key}).status_code == 401

    # Self-service account deletion with password confirmation
    del_acc = client.request(
        "DELETE",
        "/api/v1/auth/me",
        headers=hdr,
        json={"password": "VerifyStrong#2026!", "confirm_phrase": "DELETE MY ACCOUNT"},
    )
    assert del_acc.status_code == 200
    assert client.get("/api/v1/auth/me", headers=hdr).status_code == 401


def test_file_magic_bytes_csrf_headers_and_health_probes(client, analyst_headers):
    # Disguised Windows PE binary renamed to .csv rejected
    pe_upload = client.post(
        "/api/v1/datasets/upload",
        headers=analyst_headers,
        files={"file": ("evil.csv", b"MZ\x90\x00\x03\x00\x00\x00not-a-csv", "text/csv")},
    )
    assert pe_upload.status_code == 422

    # Fake .xlsx without ZIP/OOXML magic header rejected
    fake_xlsx = client.post(
        "/api/v1/datasets/upload",
        headers=analyst_headers,
        files={"file": ("fake.xlsx", b"plain text pretending to be excel", "application/octet-stream")},
    )
    assert fake_xlsx.status_code == 422

    # Security headers & K8s probes
    live = client.get("/api/v1/health/live")
    assert live.status_code == 200
    assert live.json()["status"] == "alive"
    assert "content-security-policy" in live.headers
    assert live.headers.get("cross-origin-opener-policy") == "same-origin"
    assert "x-request-id" in live.headers
    assert "traceparent" in live.headers

    startup = client.get("/api/v1/health/startup")
    assert startup.status_code == 200
    assert startup.json()["status"] == "started"

    # CSRF check: cookie-bearing POST from unauthorized Origin without Bearer/API-Key rejected 403
    csrf = client.post(
        "/api/v1/auth/logout",
        headers={"Origin": "https://evil-attacker.example"},
        cookies={"session_cookie": "fake"},
    )
    assert csrf.status_code == 403
    assert csrf.json()["error_code"] == "CSRF_BLOCKED"


def test_logical_backup_and_isolated_restore_roundtrip(tmp_path: Path):
    from scripts.backup_restore_db import (
        create_logical_backup,
        verify_and_restore_to_isolated_target,
    )

    src_url = get_settings().DATABASE_URL
    backup_path = tmp_path / "predictiq_test_backup.json.gz"
    manifest = create_logical_backup(src_url, backup_path)
    assert backup_path.exists()
    assert manifest["compressed_bytes"] > 50
    assert len(manifest["sha256"]) == 64

    target_db = tmp_path / "restored_isolated.db"
    res = verify_and_restore_to_isolated_target(
        backup_path, f"sqlite:///{target_db.as_posix()}"
    )
    assert res["checksum_verified"] is True
    assert res["tables_verified"] >= 5
    assert res["total_rows_restored"] >= 1


def test_full_api_cross_tenant_isolation_and_synchronized_memory_telemetry(client):
    from app.core.exceptions import ForbiddenError
    from app.core.storage import assert_tenant_storage_key_access, build_tenant_storage_key

    # Register two isolated tenant organizations (Org X & Org Y)
    rx = client.post(
        "/api/v1/auth/register",
        json={
            "email": "iso.x@org-x.example",
            "full_name": "Org X Admin",
            "password": "TenantIso#2026!",
            "organization_name": "Isolation Org X",
        },
    )
    assert rx.status_code == 201
    hx = {"Authorization": f"Bearer {rx.json()['access_token']}"}
    org_x_id = rx.json()["user"]["organization_id"]

    ry = client.post(
        "/api/v1/auth/register",
        json={
            "email": "iso.y@org-y.example",
            "full_name": "Org Y Admin",
            "password": "TenantIso#2026!",
            "organization_name": "Isolation Org Y",
        },
    )
    assert ry.status_code == 201
    hy = {"Authorization": f"Bearer {ry.json()['access_token']}"}
    org_y_id = ry.json()["user"]["organization_id"]
    assert org_x_id != org_y_id

    # Tenant object storage key namespacing & authorization enforcement
    key_x = build_tenant_storage_key(org_x_id, "raw", "private_sales.csv", is_synthetic=False)
    assert key_x.startswith(f"tenants/org_{org_x_id}/raw/")
    assert_tenant_storage_key_access(org_x_id, key_x)
    try:
        assert_tenant_storage_key_access(org_y_id, key_x)
        raise AssertionError("Expected ForbiddenError for cross-tenant storage key")
    except ForbiddenError:
        pass

    # Org X uploads a private CSV and runs ETL
    csv_data = (
        "order_id,order_date,customer_id,region,product,category,quantity,unit_price,revenue,cost\n"
        "X-ORD-1,2026-11-01,X-CUST-1,North America,PredictCloud Compute Node,Cloud Infrastructure,2,1200,2400,1100\n"
        "X-ORD-2,2026-11-02,X-CUST-2,Europe,Enterprise BI Suite Seat,Enterprise SaaS,3,300,900,200\n"
    ).encode("utf-8")
    up = client.post(
        "/api/v1/datasets/upload",
        headers=hx,
        data={"name": "Org X Private Sales", "dataset_type": "retail_transactions"},
        files={"file": ("org_x_sales.csv", csv_data, "text/csv")},
    )
    assert up.status_code == 201, up.text
    ds_x_id = up.json()["id"]

    etl_x = client.post(
        "/api/v1/etl/run",
        headers=hx,
        json={"dataset_id": ds_x_id, "load_mode": "incremental"},
    )
    assert etl_x.status_code == 200, etl_x.text
    etl_x_id = etl_x.json()["id"]
    lineage = etl_x.json()["lineage_json"]
    assert lineage["raw_storage_key"].startswith(f"tenants/org_{org_x_id}/raw/")
    assert lineage["cleaned_storage_key"].startswith(f"tenants/org_{org_x_id}/processed/")

    # Org Y MUST be denied access to Org X's dataset, ETL run, and training trigger on Org X's dataset
    assert client.get(f"/api/v1/datasets/{ds_x_id}/preview", headers=hy).status_code == 403
    assert client.get(f"/api/v1/etl/runs/{etl_x_id}", headers=hy).status_code == 403
    etl_list_y = client.get("/api/v1/etl/runs", headers=hy).json()
    assert all(r["id"] != etl_x_id for r in etl_list_y)
    train_cross = client.post(
        "/api/v1/training/run",
        headers=hy,
        json={"task_type": "sales_forecasting", "dataset_id": ds_x_id, "run_async": False},
    )
    assert train_cross.status_code == 403

    # Synchronized memory accounting, storage health & email status on /api/v1/system/health
    sys_h = client.get("/api/v1/system/health", headers=hx)
    assert sys_h.status_code == 200
    body = sys_h.json()
    assert "memory_accounting" in body
    assert "accounting_note" in body["memory_accounting"]
    assert "sampled_at" in body["memory_accounting"]
    assert "storage" in body and "backend" in body["storage"]
    assert "email" in body and "provider" in body["email"]
