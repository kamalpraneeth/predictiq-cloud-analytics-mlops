# PredictIQ Enterprise Security Audit Report

**Release Version:** `2.0.0`  
**Audit Date:** `2026-12-06`  
**Live Production Target:** `https://predictiq-cloud-analytics.onrender.com`  
**CI Verification Runs:** `47636782973` (`PredictIQ CI/CD`), `47636782819` (`Enterprise Verification`) — Commit `5a3b429`

---

## 1. Executive Security Summary

PredictIQ `v2.0.0` implements defense-in-depth enterprise application security across multi-tenant authentication, session & token-family lifecycle governance, role-based & scoped API-key authorization, strict cross-tenant isolation, upload/SSRF/XSS/CSRF/SQLi protection, immutable audit logging, secret scanning, SAST, dependency vulnerability auditing, container/IaC scanning, and SBOM generation.

| Security Scan / Gate | Tool & Command | Result | Verification Scope |
| :--- | :--- | :--- | :--- |
| **Python SAST** | `bandit -r backend/app data_engineering analytics ml_pipelines mlops -ll` | **0 High, 0 Medium** (`12,853` LOC, `0` `#nosec` skips) | Implemented and verified locally & in CI (`146041701864`) |
| **Python Dependency Audit** | `pip-audit -r backend/requirements.txt` | **0 known vulnerabilities** (`No known vulnerabilities found`) | Implemented and verified locally & in CI (`146041701864`) |
| **Frontend Production Audit** | `npm audit --omit=dev` | **0 production vulnerabilities** | Implemented and verified locally & in CI (`146041702008`) |
| **Secret Scanning** | `gitleaks/gitleaks-action@v2` (`fetch-depth: 0`) | **0 leaked secrets across full git history** | Implemented and verified in CI (`146041701688`) |
| **IaC & Container Scanning** | `aquasecurity/trivy-action@v0.36.0` (`config` & `image`) | Executed on Dockerfile, Terraform, K8s & production image | Implemented and verified in CI (`146041701688`, `146042796284`) |
| **Software Bill of Materials** | `anchore/sbom-action@v0.24.4` (`predictiq-source-sbom.spdx.json`) | Generated & archived as CI artifact | Implemented and verified in CI (`146041701688`) |
| **Automated Security Pytest** | `pytest -v tests/test_auth_and_security.py tests/test_enterprise_security.py` | **19 / 19 passed** (`46 / 46` full suite passed, `86%` cov) | Implemented and verified locally & in CI (`146041701864`) |
| **Live Production Probes** | HTTPS probes & Playwright E2E against `predictiq-cloud-analytics.onrender.com` | **All live checks passed (`401`/`403`/`422`/headers)** | Implemented and verified live |

---

## 2. Security Control Verification Matrix

| Control Area | Implementation Files | Verification Method & Observed Result | Status |
| :--- | :--- | :--- | :--- |
| **Password Hashing & Complexity** | `backend/app/core/security.py` (`pwdlib` Argon2id, `validate_password_strength`) | Rejects weak/short/common passwords (`422`); Argon2id verified in `test_auth_and_security.py` | **Implemented and verified locally & in CI** |
| **Multi-Tenancy (Orgs & Workspaces)** | `backend/app/models/organization.py`, `backend/app/services/auth_service.py`, `backend/app/api/routes/auth.py` | Organization & Workspace CRUD, tenant-scoped `organization_id` & `workspace_id` foreign keys on datasets, ETL, ML runs, predictions, monitoring, RAG docs, and audit logs | **Implemented and verified locally, in CI & live** |
| **Cross-Tenant Data Isolation** | `backend/app/api/deps.py` (`assert_tenant_resource_access`), `backend/app/services/dataset_service.py`, `backend/app/services/rag_service.py` | Explicit Org A vs Org B cross-tenant dataset preview/download/ETL/delete/RAG retrieval test in `test_enterprise_security.py::test_multitenancy_cross_tenant_isolation_and_purge` -> **all unauthorized cross-tenant accesses return `403`/`404` and 0 leaked chunks** | **Implemented and verified locally & in CI** |
| **Refresh Token Rotation & Replay Detection** | `backend/app/models/organization.py` (`UserSession`), `backend/app/services/auth_service.py` (`rotate_refresh_session`) | Replaying a previously rotated refresh token triggers `SECURITY_REFRESH_TOKEN_REUSE`, immediately revoking the entire `token_family_id` (`401`); verified in `test_enterprise_security.py` | **Implemented and verified locally & in CI** |
| **Session Expiration & Revocation** | `backend/app/api/deps.py`, `POST /api/v1/auth/logout`, `POST /api/v1/auth/sessions/{id}/revoke` | Revoked sessions rejected immediately even if JWT expiry has not elapsed; password change revokes all active sessions | **Implemented and verified locally & in CI** |
| **Brute-Force Account Lockout & Rate Limiting** | `backend/app/core/rate_limiter.py`, `backend/app/services/auth_service.py` | 5 failed login attempts lock account (`423`/`429` lock window); IP+path sliding-window rate limiter enforces `429 Too Many Requests` | **Implemented and verified locally & in CI** |
| **Email Verification & Password Reset** | `backend/app/services/email_service.py`, `backend/app/services/auth_service.py`, `/auth/verify-email`, `/auth/password-reset/*` | SHA-256 hashed expiring tokens, anti-enumeration response on reset request, Resend Free API + SMTP + test outbox support (`test_enterprise_security.py`) | **Implemented and verified locally & in CI** (live SMTP/Resend keys optional) |
| **Scoped Least-Privilege API Keys** | `backend/app/models/organization.py` (`ApiKey`), `backend/app/api/deps.py` (`X-API-Key`) | Prefix-indexed SHA-256 key verification with explicit scopes (`analytics:read`, `datasets:read`, `predictions:write`, `reports:export`); unauthorized scope returns `403`; live demo user creation returns `403` | **Implemented and verified locally, in CI & live** |
| **Closed Production Registration & Mass-Assignment Guard** | `backend/app/core/config.py` (`ALLOW_PUBLIC_REGISTRATION=false`), `backend/app/schemas/auth.py` (`extra="forbid"`) | Live Render probe: `POST /api/v1/auth/register` with `role: "admin"` -> **`422`**; clean registration payload in production -> **`403`** | **Implemented and verified live** |
| **Anonymous & Demo Isolation** | `backend/app/api/deps.py`, `backend/app/api/routes/{datasets,assistant,auth,training}.py` | Live Render probes: unauthenticated `/analytics/executive` -> **`401`**; demo `viewer` blocked (`403`) on `/training/run`, `/datasets/synthetic`, `/assistant/documents`, `/auth/api-keys`; demo user restricted strictly to `is_synthetic=true` datasets | **Implemented and verified live** |
| **File Upload Magic-Byte Validation** | `backend/app/services/dataset_service.py` | Blocks PE (`MZ`), ELF (`\x7fELF`), mismatched binary magic bytes, path traversal (`../`), invalid UTF-8 CSV/JSON, and spoofed `.xlsx` (`test_enterprise_security.py`) | **Implemented and verified locally & in CI** |
| **SQL Injection, XSS, CSRF & SSRF Guards** | `backend/app/services/rag_service.py`, `backend/app/core/security.py`, `backend/app/main.py`, `backend/app/services/dataset_service.py` | Parameterized SQLAlchemy + read-only NL2SQL AST/regex firewall (`SET TRANSACTION READ ONLY`); `<script>`/`javascript:` sanitization; CSRF `Origin` enforcement on cookie-bearing mutations; DNS-resolved SSRF loopback/private/link-local/metadata block (`422`) | **Implemented and verified locally, in CI & live** |
| **Secure HTTP Response Headers** | `backend/app/main.py` | Verified live on `https://predictiq-cloud-analytics.onrender.com/api/v1/health`: `Content-Security-Policy`, `Strict-Transport-Security` (`max-age=31536000; includeSubDomains`), `Cross-Origin-Opener-Policy: same-origin`, `Cross-Origin-Resource-Policy: same-origin`, `X-Frame-Options: SAMEORIGIN`, `X-Content-Type-Options: nosniff`, `Referrer-Policy: strict-origin-when-cross-origin`, `Permissions-Policy`, `X-Request-ID`, W3C `traceparent` | **Implemented and verified live** |
| **Data Export Authorization & Deletion** | `backend/app/api/routes/reports.py`, `DELETE /api/v1/auth/account`, `DELETE /api/v1/auth/organizations/{id}/data` | Export endpoints require authenticated role or `reports:export` API-key scope; self-service account deletion revokes all sessions & anonymizes/removes credentials; admin org data purge removes tenant datasets, ETL runs, RAG docs & chunks (`test_enterprise_security.py`) | **Implemented and verified locally & in CI** |
| **Audit Logging & Redaction** | `backend/app/services/activity_service.py`, `backend/app/core/logging.py` (`SensitiveDataFilter`) | Tenant-scoped audit logs record actor, `organization_id`, `resource_type`, `resource_id`, `ip_address`, `status`; credentials/JWTs/passwords redacted in structured JSON logs | **Implemented and verified live** |

---

## 3. Live Production Security Probe Evidence (`2026-12-06`)

Executed directly against `https://predictiq-cloud-analytics.onrender.com`:

- `GET /api/v1/analytics/executive` (no token) -> **`401 Unauthorized`**
- `POST /api/v1/auth/register` (`{"email":"probe@example.com","full_name":"Probe","password":"StrongPass#2026","role":"admin"}`) -> **`422 Unprocessable Entity`**
- `POST /api/v1/auth/register` (`{"email":"probe@example.com","full_name":"Probe","password":"StrongPass#2026"}`) -> **`403 Forbidden`**
- `POST /api/v1/auth/demo` -> **`200 OK`** (`role=viewer`, `has_refresh=true`)
- `POST /api/v1/training/run` (with demo token) -> **`403 Forbidden`**
- `POST /api/v1/datasets/synthetic` (with demo token) -> **`403 Forbidden`**
- `POST /api/v1/assistant/documents` (with demo token) -> **`403 Forbidden`**
- `POST /api/v1/auth/api-keys` (with demo token) -> **`403 Forbidden`**
- `POST /api/v1/assistant/query` (`"DROP TABLE fact_sales; SELECT * FROM users"`) -> Blocked by prompt/SQL injection guard in Playwright E2E & Pytest.

---

## 4. Residual Risks & Production Recommendations

1. **CSP `unsafe-inline` / `unsafe-eval` for Plotly/Tailwind:** Plotly.js runtime rendering requires `'unsafe-eval'` / `'unsafe-inline'` in the current SPA CSP header. For ultra-strict compliance environments, migrate Plotly charts to nonce-based or strict-dynamic builds.
2. **Email Delivery Provider in Live Cloud:** `email_service.py` supports Resend Free API (`RESEND_API_KEY`) and SMTP (`SMTP_HOST`), defaulting to an in-memory outbox when credentials are unset. Configure `RESEND_API_KEY` on Render when enabling live user self-registration (`ALLOW_PUBLIC_REGISTRATION=true`).
3. **Production Secret Rotation:** `SECRET_KEY` and `DATABASE_URL` are managed via Render environment secrets (never committed). Rotate quarterly per `OPERATIONS_RUNBOOK.md`.
