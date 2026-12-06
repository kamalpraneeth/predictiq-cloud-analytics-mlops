# PredictIQ Enterprise Security Audit Report

**Release Version:** `2.0.0` (Phase 17 Hardening & Credential Remediation)  
**Audit Date:** `2026-12-06`  
**Live Production Target:** `https://predictiq-cloud-analytics.onrender.com`  
**Verified Production Image & CI Runs:** Commit `818b9f8` (`PredictIQ CI/CD` Run `47663692878`, `Enterprise Verification` Run `47663692870`) -> Groq Hardening Commit `eed1e62`

---

## 1. Executive Security Summary

PredictIQ `v2.0.0` implements defense-in-depth enterprise application, database, container, supply-chain, and AI security across multi-tenant RBAC, least-privilege database roles, secret rotation, container CVE elimination (`0 CRITICAL, 0 HIGH`), cross-tenant data isolation, and outbound LLM data minimization.

| Security Scan / Gate | Tool & Command | Result | Verification Scope |
| :--- | :--- | :--- | :--- |
| **Production Container CVE Scan** | `aquasecurity/trivy-action@v0.36.0` (`image`, `CRITICAL,HIGH`, `ignore-unfixed: true`) | **`CLEAN: 0 CRITICAL, 0 HIGH`** (migrated to `python:3.12-slim`, upgraded OS packages, stripped runtime `pip`/`setuptools`/`wheel`/dev tools; zero `.trivyignore` suppression) | Implemented and verified in CI (`47663692878`) & live Render (`Python 3.12.16`) |
| **IaC & Config Security Scan** | `aquasecurity/trivy-action@v0.36.0` (`config`, `CRITICAL,HIGH`) | **`0 CRITICAL`, `1 HIGH`** — solely intentional `AWS-0132` on `infrastructure/terraform/s3.tf` (free SSE-S3 `AES256` instead of billable `$1.00/mo` SSE-KMS CMK). All Dockerfiles, K8s manifests, Helm templates, and Terraform security groups have `0 CRITICAL, 0 HIGH` | Implemented and verified in CI (`47663692878`) |
| **Python SAST** | `bandit -r backend/app data_engineering analytics ml_pipelines mlops -ll` | **0 High, 0 Medium** (`0` `#nosec` skips) | Implemented and verified locally & in CI |
| **Python Dependency Audit** | `pip-audit -r backend/requirements.txt` | **0 known vulnerabilities** | Implemented and verified locally & in CI |
| **Frontend Production Audit** | `npm audit --omit=dev --audit-level=high` | **0 production vulnerabilities** | Implemented and verified locally & in CI |
| **Secret Scanning & History Audit** | `gitleaks/gitleaks-action@v2` (`fetch-depth: 0`) + full commit/tree/artifact audit | **0 leaked secrets across full git history, docs, `.neon`, CI artifacts & live health endpoints** | Implemented and verified locally, in CI & live |
| **Software Bill of Materials** | `anchore/sbom-action@v0.24.4` (`predictiq-source-sbom.spdx.json`) | Generated & archived (`70.8 KB` SPDX JSON) | Implemented and verified in CI (`47663692878`) |
| **Automated Security & GenAI Pytest** | `pytest tests/test_auth_and_security.py tests/test_enterprise_security.py tests/test_genai_rag.py` | **All passed** (`49 / 49` full suite passed) | Implemented and verified locally & in CI |
| **Live Production Probes & Playwright** | HTTPS probes, Groq security firewall eval & live Playwright E2E | **All live checks passed (`401`/`403`/`422`/`429`/headers/0 leaks)** | Implemented and verified live |

---

## 2. Phase 17 Credential Remediation & Least-Privilege Database Isolation (Verified Live)

Following accidental chat exposure of initial development S3/DB credentials during Phase 17 setup, complete zero-downtime credential remediation was executed and verified live on `2026-12-06`:

1. **Compromised Neon S3 Key Revoked & Replaced:** Revoked `predictiq-render-storage-v2` (`nak_li****c00f`, `revoked_at: 2026-12-06T13:53:16Z`) and issued scoped replacement `predictiq-render-storage-v3` (`storage:read`, `storage:write` only on branch `br-gentle-base-bdiq7gcg`).
2. **Separate Least-Privilege Non-Superuser PostgreSQL Roles Provisioned:**
   - `predictiq_app`: non-superuser (`rolsuper=false`, `neon_superuser=false`), `SELECT/INSERT/UPDATE/DELETE` on `27/27` tables, `SELECT` on `10/10` `vw_pbi_*` views, `USAGE/SELECT` on `25/25` sequences, `CREATE` on `public` = **`false`**. Connecting to `mlflow` DB fails live with **`SQLSTATE 42501` (`permission denied for database "mlflow"`)**.
   - `predictiq_mlflow`: non-superuser, `CONNECT/TEMP` + `USAGE/CREATE` on `mlflow.public` only. Connecting to `predictiq` DB fails live with **`SQLSTATE 42501` (`permission denied for database "predictiq"`)**.
   - `REVOKE CONNECT ON DATABASE predictiq FROM PUBLIC` and `REVOKE CONNECT ON DATABASE mlflow FROM PUBLIC` enforced.
3. **Owner Credentials Removed from Production Runtime Plane:** Removed `DIRECT_URL` completely from Render environment variables; hardened `scripts/start_production.py` so production boots cleanly on `predictiq_app` without DDL privileges when schema matches Alembic `head` (`a91c4e7f2b10`). Verified via Neon `pg_stat_activity`: `predictiq` serves strictly `predictiq_app` and `mlflow` serves strictly `predictiq_mlflow` (zero Render connections on `predictiq_owner`).
4. **Zero-Downtime `predictiq_owner` Password Rotation:** Rotated via `Neon:reset_postgres_role_password` at `2026-12-06T15:47:29Z`; verified non-rotated credentials rejected (`FATAL: password authentication failed`) while Render remained `200 OK` via `pool_pre_ping=True`. Authorized out-of-band Alembic tooling updated strictly outside Git in NTFS user-only ACL storage.

---

## 3. Security Control Verification Matrix

| Control Area | Implementation Files | Verification Method & Observed Result | Status |
| :--- | :--- | :--- | :--- |
| **Password Hashing & Complexity** | `backend/app/core/security.py` (`pwdlib` Argon2id) | Rejects weak/short/common passwords (`422`); Argon2id verified | **Implemented and verified locally & in CI** |
| **Multi-Tenancy & Cross-Tenant Isolation** | `backend/app/api/deps.py`, `routes/{datasets,etl,models,monitoring,predictions,training,assistant}.py`, `core/storage.py` | Org A vs Org B tested across datasets, ETL runs (`ETLRun.organization_id`), ML runs/cards/lineage/integrity, monitoring reports/alerts, predictions, S3 prefixes (`tenants/org_<id>/`), and RAG chunks -> all unauthorized cross-tenant accesses return **`403`/`404`** | **Implemented and verified locally, in CI & live S3** |
| **Refresh Token Rotation & Replay Defense** | `backend/app/models/organization.py`, `auth_service.py` | Replaying a rotated refresh token triggers `SECURITY_REFRESH_TOKEN_REUSE` and revokes the entire `token_family_id` (`401`) | **Implemented and verified locally & in CI** |
| **Session Revocation, Lockout & Rate Limiting** | `backend/app/core/rate_limiter.py`, `assistant.py`, `auth_service.py` | 5-attempt lockout (`423`/`429`), immediate session revocation, live Render public demo AI rate limiting (`8/min` per IP + `40/hr` global cap -> verified **`429`** live) | **Implemented and verified locally, in CI & live** |
| **Email Verification & Password Reset** | `backend/app/services/email_service.py`, `auth_service.py` | SHA-256 hashed expiring tokens, anti-enumeration reset flow, Resend Free API + SMTP + test outbox (`email.configured=false` in live Render until optional `RESEND_API_KEY` is added) | **Implemented and verified locally & in CI** |
| **Scoped Least-Privilege API Keys** | `backend/app/models/organization.py` (`ApiKey`), `deps.py` | Prefix-indexed SHA-256 verification with explicit scopes; live demo creation blocked (`403`) | **Implemented and verified locally, in CI & live** |
| **Closed Prod Registration & Demo Isolation** | `config.py`, `schemas/auth.py`, `routes/*.py` | Live Render probes: unauth -> `401`, forged JWT -> `401`, prod register -> `403`, mass-assign -> `422`, demo mutations (`/datasets/synthetic`, `/monitoring/run`, `/auth/api-keys`) -> `403` | **Implemented and verified live** |
| **Upload Validation, SSRF, XSS, CSRF & SQLi** | `dataset_service.py`, `rag_service.py`, `main.py` | Magic-byte PE/ELF/UTF-8/OOXML validation, DNS-resolved SSRF block, CSRF origin check, read-only NL2SQL firewall (`SET TRANSACTION READ ONLY`, live `422` block on `DELETE` / `users`) | **Implemented and verified locally, in CI & live** |
| **AI Firewall & Outbound Cloud LLM Redaction** | `rag_service.py`, `assistant_service.py` | Live Render verified `3/3` prompt-injection/SQLi/secret-exfil probes blocked before Groq (`0` tokens, `0` leaks); `_sanitize_outbound_llm_text()` strips emails/API keys/JWTs/DB URIs prior to cloud LLM calls | **Implemented and verified locally & live** |
| **Secure HTTP Response Headers** | `backend/app/main.py` | Live Render verified `CSP`, `HSTS (31536000; includeSubDomains)`, `COOP`, `CORP`, `X-Frame-Options: SAMEORIGIN`, `X-Content-Type-Options: nosniff`, `Referrer-Policy`, `Permissions-Policy`, `traceparent` | **Implemented and verified live** |

---

## 4. Documented Residual Risks & Intentional Zero-Investment Trade-Offs

1. **Trivy IaC `AWS-0132 (HIGH)` (`infrastructure/terraform/s3.tf`):** Uses free SSE-S3 (`AES256`) rather than a billable SSE-KMS Customer Managed Key (`$1.00/mo` + API fees) to uphold the `$0.00` zero-investment policy.
2. **CSP `'unsafe-inline'` / `'unsafe-eval'`:** Required by Plotly.js runtime rendering in the React SPA; migrate to strict nonces if strict PCI/FedRAMP CSP is required.
3. **Production Transactional Email Delivery:** `email_service.py` is fully verified in automated tests; live Render currently reports `email.configured = false` until a free `RESEND_API_KEY` or SMTP relay is added when enabling public self-registration.
