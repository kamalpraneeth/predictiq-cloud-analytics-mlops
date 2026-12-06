# PredictIQ Enterprise Security Audit Report

**Release Version:** `2.0.0` (Phase 18 Real AWS Security & IAM Least-Privilege Verification)  
**Audit Date:** `2026-12-06`  
**Live Production Target:** `https://predictiq-cloud-analytics.onrender.com` (Render Free + Neon Free + Groq Free — preserved untouched)  
**Real AWS Verification Target:** Ephemeral isolated `verify` stack on AWS Free Plan (`us-east-1`, `****1340` — verified live & cleanly destroyed with `0` orphans)

---

## 1. Executive Security Summary

PredictIQ `v2.0.0` implements defense-in-depth enterprise application, database, container, cloud IAM/VPC, supply-chain, and AI security across multi-tenant RBAC, least-privilege database and AWS IAM roles, zero-root-key browser authentication (`aws login`), container CVE elimination (`0 CRITICAL, 0 HIGH`), cross-tenant data isolation, and outbound LLM data minimization.

| Security Scan / Gate | Tool & Command | Result | Verification Scope |
| :--- | :--- | :--- | :--- |
| **Production Container CVE Scan** | `aquasecurity/trivy-action@v0.36.0` (`image`, `CRITICAL,HIGH`, `ignore-unfixed: true`) | **`CLEAN: 0 CRITICAL, 0 HIGH`** (migrated to `python:3.12-slim`, upgraded OS packages, stripped runtime `pip`/`setuptools`/`wheel`/dev tools; zero `.trivyignore` suppression) | Implemented and verified in CI & live Render |
| **IaC & Config Security Scan** | `aquasecurity/trivy-action@v0.36.0` (`config`, `CRITICAL,HIGH`) | **`0 CRITICAL`** across all Dockerfiles, K8s manifests, Helm templates, and Terraform modules (only intentional `HIGH` `AWS-0132` free SSE-S3 `AES256` instead of billable `$1.00/mo` SSE-KMS CMK) | Implemented and verified in CI & live AWS |
| **Python SAST** | `bandit -r backend/app data_engineering analytics ml_pipelines mlops infrastructure/terraform/lambda scripts/verify_aws_live.py scripts/verify_aws_cleanup.py -ll` | **0 High, 0 Medium** | Implemented and verified locally & in CI |
| **Python Dependency Audit** | `pip-audit -r backend/requirements.txt` | **0 known vulnerabilities** | Implemented and verified locally & in CI |
| **Frontend Production Audit** | `npm audit --omit=dev --audit-level=high` | **0 production vulnerabilities** | Implemented and verified locally & in CI |
| **Secret Scanning & State Hygiene** | `gitleaks/gitleaks-action@v2` (`fetch-depth: 0`) + `.gitignore` Terraform state/tfvars guard | **0 leaked secrets** across full git history, docs, CI artifacts, and live AWS verification JSONs; all `*.tfstate`/`*.tfvars`/`*.tfplan` stored strictly outside Git with NTFS user-only ACLs and deleted post-destroy | Implemented and verified locally, in CI & live |
| **Software Bill of Materials** | `anchore/sbom-action@v0.24.4` (`predictiq-source-sbom.spdx.json`) | Generated & archived (`70.8 KB` SPDX JSON) | Implemented and verified in CI |
| **Automated Security & Cloud Pytest** | `pytest` (`tests/test_auth_and_security.py`, `test_enterprise_security.py`, `test_genai_rag.py`, `test_aws_lambda_audit.py`, full suite) | **`51 / 51` passed** (`5/5` Vitest passed) | Implemented and verified locally & in CI |
| **Live Production & Real AWS Probes** | HTTPS probes, real AWS IAM/VPC/S3/EC2/RDS/ECR/Lambda verification & live Playwright E2E | **All live checks passed** (Render `16/16` routes + Real AWS EC2 `16/16` routes, `0` errors, `401`/`403`/`422`/`429` enforced) | Implemented and verified live |

---

## 2. Phase 18 Real AWS Cloud Security Controls (Verified Live)

1. **Zero Permanent Root Access Keys:** Authenticated via official Authenticode-signed AWS CLI `2.43.3` browser-based `aws login` (short-lived auto-refreshing `ASIA...` session credentials). Zero root access keys were ever created.
2. **Least-Privilege Deployment Role + Explicit Paid-Plan Deny Guardrails:** Terraform executed exclusively under `arn:aws:sts::****1340:assumed-role/predictiq-phase18-deployer-role/predictiq-phase18-tf` (`uses_root: false`) with live-verified explicit IAM `Deny` rules blocking `freetier:UpgradeAccountPlan`, `organizations:*` (`AccessDeniedException` verified live), `eks:*` (`AccessDeniedException` verified live), `controltower:*`, `aws-marketplace:*`, `ec2:CreateNatGateway`, `elasticloadbalancing:*`, and non-micro/small compute classes.
3. **Zero Static AWS Keys Inside EC2 or Docker Container:** The PredictIQ production container authenticated to Amazon S3 (`63` persisted objects including `45` MLflow artifacts) and Amazon ECR strictly via **EC2 IMDSv2 IAM Instance Profile** (`HttpTokens = required`, `http_put_response_hop_limit = 2`).
4. **Zero-SSH Network Isolation & Encryption in Transit/at Rest:**
   - **SSH Port 22 Closed:** All EC2 administration ran over TLS via AWS Systems Manager (`AmazonSSMManagedInstanceCore`, SSM Agent `3.3.4793.0`).
   - **Strict Ingress Lockdown:** `app_sg` permitted HTTP/HTTPS strictly from the operator's `/32` IP (`world_ingress_blocked: true`); `rds_sg` allowed TCP `5432` strictly from `app_sg` (`rds_ingress_restricted_to_app_sg: true`).
   - **Private Encrypted RDS PostgreSQL `16.11`:** `publicly_accessible = false`, `storage_encrypted = true`, `sslmode=require` enforced on all DB and MLflow connections.
   - **S3 TLS-Only Enforcement:** All 4 `PublicAccessBlock` flags `true`, `AES256` SSE, Versioning `Enabled`, and `aws:SecureTransport = false` Deny policy verified live (`HTTP 403` on plain HTTP probe).
   - **ECR Supply-Chain Hardening:** `image_tag_mutability = IMMUTABLE`, `scan_on_push = true`, `AES256` encryption.
5. **Post-Verification Credential & Identity Hygiene:** Deleted the ephemeral non-root bootstrap IAM user (`predictiq-phase18-bootstrap`) + its temporary access key, deleted `predictiq-phase18-deployer-role`, deleted local `~/.aws/credentials`, and verified `predictiq_iam_users: []` and `predictiq_iam_roles: []` in `docs/aws_cleanup_verification.json`.

---

## 3. Phase 17 Production Credential Remediation & Least-Privilege Neon Roles (Preserved Live)

1. **Compromised Neon S3 Key Revoked & Replaced:** Revoked `predictiq-render-storage-v2` and issued scoped `predictiq-render-storage-v3`.
2. **Separate Non-Superuser PostgreSQL Roles:** `predictiq_app` (`predictiq` DB only) and `predictiq_mlflow` (`mlflow` DB only) enforce bidirectional `SQLSTATE 42501` cross-database isolation; `DIRECT_URL` removed from Render production runtime; `predictiq_owner` password rotated with zero downtime.

---

## 4. Security Control Verification Matrix

| Control Area | Implementation Files | Verification Method & Observed Result | Status |
| :--- | :--- | :--- | :--- |
| **Password Hashing & Complexity** | `backend/app/core/security.py` (`pwdlib` Argon2id) | Rejects weak/short/common passwords (`422`); Argon2id verified | **Implemented and verified locally & in CI** |
| **Multi-Tenancy & Cross-Tenant Isolation** | `backend/app/api/deps.py`, `routes/*`, `core/storage.py` | Org A vs Org B tested across datasets, ETL, ML runs/cards/lineage/integrity, monitoring, predictions, S3 prefixes (`tenants/org_<id>/`), and RAG -> **`403`/`404`** | **Implemented and verified locally, CI & live** |
| **Refresh Rotation, Lockout & Rate Limiting** | `backend/app/models/organization.py`, `rate_limiter.py`, `auth_service.py` | Refresh replay revokes `token_family_id` (`401`); 5-attempt lockout; live Render demo AI rate limiting (`8/min` + `40/hr` -> **`429`**) | **Implemented and verified locally, CI & live** |
| **Closed Prod Registration & Demo Isolation** | `config.py`, `schemas/auth.py`, `routes/*.py` | Verified live on BOTH Render AND Real AWS EC2: unauth -> `401`, prod register -> `403`, demo viewer mutations -> `403` | **Implemented and verified live (Render & AWS)** |
| **AI Firewall & Outbound LLM Redaction** | `rag_service.py`, `assistant_service.py` | Live Render `3/3` injection/SQLi/secret-exfil probes blocked before Groq (`0` tokens, `0` leaks) + live AWS EC2 injection test `0` leaks | **Implemented and verified live (Render & AWS)** |
| **Secure HTTP Response Headers** | `backend/app/main.py` | Verified live on BOTH Render AND Real AWS EC2 (`CSP`, `X-Frame-Options: SAMEORIGIN`, `X-Content-Type-Options: nosniff`, `traceparent`; plus `HSTS` over TLS on Render) | **Implemented and verified live (Render & AWS)** |
| **AWS IAM, VPC, S3, IMDSv2 & Zero-SSH SSM** | `infrastructure/terraform/*.tf`, `scripts/verify_aws_live.py` | Verified live across `11/11` checks (`docs/aws_live_verification.json`): non-root assumed role, explicit Paid-Plan/EKS Deny, IMDSv2, encrypted EBS/RDS/S3, HTTP `403` TLS-only S3, zero SSH port 22 | **Implemented and verified live on real AWS** |

---

## 5. Documented Residual Risks & Intentional Zero-Investment Trade-Offs

1. **Trivy IaC `AWS-0132 (HIGH)` (`infrastructure/terraform/s3.tf`):** Uses free SSE-S3 (`AES256`) rather than a billable SSE-KMS Customer Managed Key (`$1.00/mo` + API fees) to uphold strict `$0.00` out-of-pocket expenditure.
2. **CSP `'unsafe-inline'` / `'unsafe-eval'`:** Required by Plotly.js runtime rendering in the React SPA.
3. **Production Transactional Email Delivery:** `email_service.py` is verified in automated tests; live Render reports `email.configured = false` until an optional free `RESEND_API_KEY` or SMTP relay is configured.
