# Changelog

All notable changes to **PredictIQ – Enterprise Predictive Analytics & Cloud Intelligence Platform** are documented in this file.

## [2.0.0] - 2026-12-06

### Phase 17 — Final Technical Gap Closure, Live Groq GenAI, Live Neon S3/MLflow, Calico+HPA & Credential Security Remediation
- **Live Cloud Generative AI (`Groq Free Tier` + Native Neon `pgvector 0.8.7`):**
  - Enabled live cloud LLM inference on Render via `OpenAICompatibleProvider` with automatic authenticated `/models` discovery (resolving Groq's Aug 16, 2026 deprecation of `llama-3.3-70b-versatile` cleanly to live **`openai/gpt-oss-120b`**), `<think>` tag & Unicode citation bracket normalization, real `token_usage` & `latency_ms` response telemetry, domain-scoped minimal context transmission (~65% prompt token reduction), deterministic-first NL2SQL, outbound PII/secret redaction (`_sanitize_outbound_llm_text`), and strict public demo rate limiting (`8/min` per IP + `40/hr` global cap -> verified live `HTTP 429`).
  - Verified live across all 5 business domains (`docs/live_groq_production_eval.json`): `5/5` `is_real_llm=true`, `14/14` exact live Neon DB matches, `0.9778` avg grounded score (all `low` risk), `p50=2,923.3 ms`, `1,517` avg tokens/query, `180.6 MB` RSS / `143.8 MB` cgroup RAM, `3/3` prompt-injection/SQLi/secret-exfil probes blocked before Groq, plus verified graceful `429`/timeout/`503` fallback.
- **Live Persistent Neon Object Storage (`predictiq-storage`) & Neon PostgreSQL `mlflow`:**
  - Configured Render onto private Neon Object Storage bucket `predictiq-storage` and dedicated Neon PostgreSQL 16 database `mlflow` (`71` tables initialized by live Render); verified tenant-scoped dataset & model upload, `403` cross-tenant S3 prefix authorization, cold-cache wipe + 100% byte-for-byte SHA-256 reload, live MLflow run `d98a9afdde9344d8a1bdc157eed5c4be` + S3 artifacts in `predictiq-storage`, and live Render `/api/v1/models/registry` readback.
- **Credential Security Remediation & Least-Privilege Database Architecture:**
  - Revoked exposed Neon S3 key `predictiq-render-storage-v2` and replaced with scoped `predictiq-render-storage-v3`; created separate non-superuser PostgreSQL roles `predictiq_app` (`predictiq` DB only) and `predictiq_mlflow` (`mlflow` DB only) with verified bidirectional `SQLSTATE 42501` cross-database denial; removed `DIRECT_URL` from Render production runtime and hardened `scripts/start_production.py` for least-privilege startup; rotated `predictiq_owner` password with zero downtime and verified old-password rejection + out-of-band ACL-locked Alembic migration tooling.
- **Trivy `0 CRITICAL, 0 HIGH` Production Image & Hardened Kubernetes (`Calico` + `metrics-server` + Real HPA):**
  - Migrated Docker runtime images to `python:3.12-slim` and stripped runtime `pip`/`setuptools`/`wheel`/dev tools to eliminate `CVE-2025-47273` (`pip/_vendor/bom.cdx.json`) with zero `.trivyignore` suppression -> verified **`CLEAN: 0 CRITICAL, 0 HIGH`** in CI (`47663692878`).
  - Hardened Terraform `security_groups.tf` egress (`0 CRITICAL` Trivy IaC) and Helm `app-deployment.yaml` / `postgres.yaml` (`runAsNonRoot: true`, `readOnlyRootFilesystem: true`, `0 CRITICAL / 0 HIGH` Trivy IaC).
  - Upgraded `kind` CI verification to install **Calico CNI `v3.29.1`** + Kubernetes **`metrics-server`** (`47663692870`): verified packet-level `NETPOL_DENY_ENFORCED`, live `kubectl top`, and real HPA scale-out (`2 -> 4`, `745%/30%` CPU) + scale-in (`4 -> 2`, `4%/30%` CPU).
- **Synchronized Kernel Memory Telemetry & Full API Cross-Tenant Hardening:**
  - Added atomic `/proc/self/status` + `smaps_rollup` + cgroup v2 sampling in `backend/app/api/routes/health.py` proving `process_rss_anon_mb == cgroup_anon_mb` (`docs/render_stability_v3.json`: `24/24` post-cutover requests, `351.8 MB` RSS / `269.8 MB` cgroup peak `270.3 MB` / `512 MB`), closed remaining cross-tenant gaps across `etl`/`models`/`monitoring`/`predictions`/`training`, and verified `49/49` Pytest, `5/5` Vitest, and `16/16` live Playwright E2E routes (`0` errors).

### Added & Verified (Phases 10–16 – Enterprise Security, Multi-Tenancy, Advanced MLOps, Real GenAI RAG, AWS Emulation, Kubernetes Helm & DevOps Observability)
- **Phase 10 — Enterprise Security, Multi-Tenancy & Production Stability:**
  - Added `Organization`, `Workspace`, `UserSession`, and `ApiKey` models (`backend/app/models/organization.py`) plus reversible Alembic migration `a91c4e7f2b10_enterprise_tenancy_mlops_rag.py` with PostgreSQL savepoint-safe `pgvector` `vector(384)` column support.
  - Implemented strict cross-tenant isolation (`assert_tenant_resource_access`), refresh token rotation with full token-family revocation on replay (`SECURITY_REFRESH_TOKEN_REUSE`), immediate session revocation, 5-attempt brute-force lockout, email verification & anti-enumeration password reset (`backend/app/services/email_service.py`), least-privilege scoped `X-API-Key` authentication, self-service account deletion, and organization data purge.
  - Added magic-byte file upload validation (PE/ELF/UTF-8/OOXML checks), XSS text sanitizer, CSRF origin checks on cookie-bearing mutations, full security headers (CSP, HSTS, COOP, CORP, Permissions-Policy, `X-Request-ID`, W3C `traceparent`), optional OpenTelemetry instrumentation, `/api/v1/health/{live,ready,startup}` probes, bounded heavy-route concurrency semaphore (`MAX_CONCURRENT_HEAVY_REQUESTS=4`), Neon cold-start retry, graceful `engine.dispose()` shutdown, and `scripts/backup_restore_db.py` (verified `20` tables / `8,336` rows SHA-256 restore).
  - Optimized React SPA with route-level `React.lazy()` code splitting & `manualChunks` (`44.52 kB` / `12.19 kB` gzip entry), added skip-to-content accessibility link, automatic 401 refresh rotation in `frontend/src/api/client.ts`, and enterprise tenancy/session/API-key settings in `SettingsPage.tsx`.
  - Reduced live Render `v2.0.0` sustained memory footprint to **`305.8 MB` RSS / `232.7 MB` container cgroup RAM (`237.1 MB` peak / `512 MB`)** across 24/24 mixed concurrent requests (`-37.1%` vs historical `485.9 MB`).
- **Phase 11 — Complete Advanced MLOps:**
  - Implemented `mlops/governance.py` and `backend/app/models/mlops_governance.py` (`FeatureSetVersion`, `ModelAlert`, `InferenceLog`): immutable job-scoped model artifact directories (`data/models/<task>/<job_id>/`), SHA-256 tamper verification (`409 Conflict` block on corruption), automated promotion gates (`val_rmse <= SeasonalNaive`, min ROC-AUC) with admin `force_override` audit, Model Cards (`v1.0`), experiment comparison (`/models/compare`), model lineage (`/models/{id}/lineage`), explainability endpoints, prediction uncertainty/confidence intervals, serving-consistency skew checks, and ground-truth Concept Drift (`POST /monitoring/concept-drift`) + alert lifecycle (`GET/PATCH /monitoring/alerts`).
  - Upgraded `ml_pipelines/forecasting.py` with stationary calendar features + leakage-free `TimeSeriesSplit` HPO evaluating `raw` vs causal `residual_ema7` target modes (improving UCI Online Retail `RandomForest` `val_rmse=457.87` `+17.1%` vs `SeasonalNaive`, `Ridge` `test_rmse` `-45.0%`, and synthetic `Ridge` `test_rmse=8,829.70` `+32.9%`).
  - Added DVC 3-stage pipeline (`dvc.yaml`, `params.yaml`, `.dvcignore`, `scripts/dvc_pipeline.py`), weekly scheduled CI training workflow (`.github/workflows/ml-training.yml`), path-style `S3StorageAdapter` (`force_path_style=True`), and provisioned private Neon Object Storage bucket `predictiq-storage`.
- **Phase 12 — Genuine Generative AI & Native `pgvector` RAG:**
  - Built `backend/app/services/llm_provider.py` (`OllamaProvider`, `OpenAICompatibleProvider`, `LocalSemanticEmbedder`), `backend/app/services/rag_service.py`, and `backend/app/models/rag.py` (`KnowledgeDocument`, `DocumentChunk`, `AssistantConversation`, `AssistantMessage`) with native PostgreSQL 16 `pgvector 0.8.7` (`<=>` cosine retrieval), read-only NL-to-SQL firewall (`SET TRANSACTION READ ONLY`), prompt-injection guard, numerical grounding/hallucination evaluation, conversation history, `/assistant/summarize`, `/assistant/forecast-explain`, and upgraded `AssistantPage.tsx`.
  - Verified real open-source LLM execution (`Ollama qwen2.5:0.5b` + `all-minilm` + `pgvector/pgvector:pg16`, `--require-real-llm`) in CI (`47636782819` / `146041701282`) and enabled live `pgvector 0.8.7` on Neon production (`5` populated `vector(384)` chunks) while honestly serving `safe_fallback` on Render's `512 MB` container.
- **Phase 13 — AWS IaC Hardening & LocalStack Emulation:**
  - Hardened `infrastructure/terraform/` (`ssm.tf`, `budgets.tf`, `backend.tf.example`, `enable_ssh=false`, `127.0.0.1/32` default CIDR, S3 lifecycle rules, CloudWatch alarms), verified via Terraform `1.11.2` + LocalStack `3.8` (`scripts/verify_aws_localstack.py`, CI `146041701287`), and documented 2026 AWS pricing & zero-spend guardrails in `CLOUD_COST_REPORT.md` & `AWS_VERIFICATION.md`.
- **Phase 14 — Real Kubernetes (`kind`) & Helm Deployment:**
  - Created full Helm chart (`infrastructure/helm/predictiq/`) and `infrastructure/kubernetes/enterprise-policies.yaml` (RBAC, PVCs, Ingress, HPA v2, PDB, NetworkPolicy, non-root `securityContext`, 3 probes) plus PostgreSQL advisory-lock multi-replica bootstrap in `scripts/start_production.py`.
  - Executed real `kind` cluster deployment, inference, pod deletion self-healing, `helm upgrade` rolling update, and `helm rollback` in CI (`47636782819` / `146041701015`).
- **Phase 15 & 16 — DevOps Observability, Supply Chain Security & Full Enterprise Audit:**
  - Added `VERSION` (`2.0.0`), `monitoring/alert_rules.yml` (6 SLO/MLOps rules), `monitoring/alertmanager.yml`, expanded 10-panel Grafana dashboard, and upgraded CI/CD workflows with Gitleaks, Trivy `v0.36.0` IaC & image scans, Anchore `v0.24.4` SPDX SBOM, and live Prometheus/Alertmanager/Grafana CI verification (`146041701266`).
  - Verified `46/46` Pytest (**`86%` coverage**), `5/5` Vitest, `0` Bandit Med/High, `0` `pip-audit`/`npm audit` CVEs, `8/8` CI jobs green (`47636782973`, `47636782819`), `16/16` live Render Playwright E2E routes (`0` errors, `14` fresh `v2.0.0` captures), and authored all 14 enterprise deliverables.

## [1.4.1] - 2026-12-06

### Optimized & Hardened (Memory Stability < 300 MB, Registration Security & Enterprise Branding)
- **Memory Optimization (`485.9 MB -> 180.1 MB idle / 271.9 MB cgroup sustained`):** Replaced runtime linear-model `shap.LinearExplainer` import overhead (`shap`/`numba`/`llvmlite`) in `ml_pipelines/explainability.py` with exact interventional NumPy Shapley calculation (verified to match `shap.LinearExplainer` in `test_linear_shap_matches_shap_linear_explainer`); deferred heavy `scipy`, `sklearn`, `xgboost`, `pandera`, and `reportlab` imports to function scope; bounded `_ANALYTICS_CACHE_MAX_ENTRIES=24`, `_EXPLAINER_CACHE_MAX=8`, and `_PIPELINE_CACHE_MAX=4`; converted Power BI Excel generation in `backend/app/services/report_service.py` to column-projected ORM queries paired with `openpyxl.Workbook(write_only=True)` + explicit DataFrame release + `gc.collect()`.
- **Container Memory Telemetry:** Added Linux cgroup v2/v1 monitoring (`container_memory_mb`, `container_memory_peak_mb`, `container_memory_limit_mb`) to `/api/v1/system/health` (`backend/app/api/routes/health.py`) and [frontend/src/pages/SystemHealthPage.tsx](frontend/src/pages/SystemHealthPage.tsx), enforced `--max-rss-mb 400 --sustained-loops 3` in CI `docker-compose-validate`.
- **Registration & Demo Isolation Security:** Added `ALLOW_PUBLIC_REGISTRATION=false` production default (`backend/app/core/config.py`, `backend/app/services/auth_service.py`, `render.yaml`), added `extra="forbid"` on `UserRegister`, gated the UI registration tab behind `/api/v1/auth/public-config`, and restricted `demo@predictiq.ai` / `viewer` dataset listing, preview, and downloads strictly to `is_synthetic=true`.
- **Enterprise Branding Cleanup:** Replaced legacy sandbox/placeholder strings with **Interactive Product Demo**, **Interactive Demo Session (Read-Only)**, and **`Enter your work email`** across UI, API, tests, Playwright assertions, screenshots, and documentation.

## [1.4.0] - 2026-12-05

### Added & Deployed (Phase 9 – Zero-Cost Live Cloud Production Deployment & Verification)
- Deployed PredictIQ publicly at **`https://predictiq-cloud-analytics.onrender.com`** using a single-container **Render Free Web Service** ([render.yaml](render.yaml), [Dockerfile](Dockerfile), `plan: free`, `region: ohio`, `512 MB RAM`, zero credit card required) connected to persistent **Neon Free PostgreSQL 16** (`predictiq`, `aws-us-east-2`).
- Added idempotent production bootstrapper [scripts/start_production.py](scripts/start_production.py), `scripts/verify_container_smoke.py` (`17` SPA routes, `401`/`403` isolation, SQL dialect reports, SHAP, AI assistant, Power BI downloads, concurrency burst + RSS check), and `.github/workflows/ci.yml` `--no-cache` `--memory=512m` production container CI gate.
- Implemented **Interactive Product Demo (`Explore Demo`)** (`POST /api/v1/auth/demo` -> `demo@predictiq.ai` read-only `viewer`) with `ENABLE_DEMO_ACCOUNTS=false`, `ALLOW_PUBLIC_REGISTRATION=false` by default in production, explicit `REPORTING_CUTOFF_DATE=2026-12-04`, empirical holdout interval coverage audit + `Approximate 95% CI` labeling, and automatic `RENDER_EXTERNAL_URL` CORS origin inclusion.

### Fixed (Cloud Build, PostgreSQL Dialect & Ephemeral Container Resilience)
- **Render Build Failure (`COPY ai_assistant ./ai_assistant`):** Removed non-existent top-level `ai_assistant` copy instruction from `Dockerfile` and `.github/workflows/deploy.yml`, expanded Power BI + documentation inclusions, and added Linux heap tuning (`MALLOC_ARENA_MAX=2`, `OPENBLAS_NUM_THREADS=1`).
- **PostgreSQL Star-Schema SQL `ROUND` Compatibility:** Replaced un-cast `ROUND(double precision, integer)` calls across all 4 CTE/window queries in `analytics/sql_warehouse_queries.py` with `ROUND(CAST(... AS NUMERIC), 2)` + `Decimal` normalization, resolving live HTTP 500 errors on `/api/v1/analytics/sales` and `/api/v1/analytics/customers`.
- **Cross-OS & Ephemeral Storage Resilience:** Fixed Windows backslash basename extraction in `scripts/start_production.py` and `backend/app/services/training_service.py`, added deterministic `seed=42` CSV re-materialization on ephemeral filesystems in `backend/app/services/dataset_service.py`, and added Postgres-backed registered-model fallback in `backend/app/api/routes/models.py`.

## [1.3.0] - 2026-12-05

### Added & Verified (Phase 8 Completion – Microsoft Power BI Desktop & Analytics Alignment)
- Saved genuine compiled **`powerbi/PredictIQ_Enterprise_Analytics.pbix`** (`543,703` bytes) directly from Microsoft Power BI Desktop (`2.160.1151.0`) with all `11` semantic model tables refreshed into VertiPaq and verified live against `msmdsrv` via `Microsoft.PowerBI.Tabular.dll` (`ContainsErrors=False`) and `Microsoft.PowerBI.AdomdClient.dll`.
- Captured `5` genuine Microsoft Power BI Desktop report screenshots (`powerbi/screenshots/01_executive_overview.png` .. `05_predictive_intelligence.png`) and embedded them in `README.md`.
- Added PBIR-Legacy top-level `"pods"` Drillthrough binding + `"howCreated": 5` (`Drillthrough`) in `scripts/build_powerbi_project.py` plus styled `← Back` action chrome; verified live Category Drill-Down, `CUST-0118 -> Customer Drill-Through -> ← Back`, Region slicer + Reset All Filters bookmark, and hover tooltips in Power BI Desktop.

### Fixed (Cross-Platform Analytics Consistency)
- Standardized completed-calendar-month MoM/YoY comparisons (`+4.81%` MoM / `+44.96%` YoY) and Dec 1–4 MTD (`$80.30K`), active (`100.00%`) vs registered (`21.67%`) repeat buyer denominators, and explicit `95%` residual CI method labeling across FastAPI, React, and Power BI (`62` DAX measures).

## [1.2.0] - 2026-12-04

### Added (Phase 8 – Power BI Project & Enterprise Reporting)
- Added `scripts/build_powerbi_project.py` generating `powerbi/PredictIQ_Enterprise_Analytics.pbip`, TMDL Semantic Model (`11` tables, `8` relationships, `dim_date`, `59` DAX measures), `5`-page PBIR report, `PredictIQ_Enterprise_Theme.json`, and `tests/test_powerbi_project.py`.

## [1.1.0] - 2026-12-04

### Security, Performance & Verification
- Replaced `python-jose` with `pyjwt[crypto]==2.15.1` and upgraded dependencies to eliminate all 57 `pip-audit` CVEs (`0` remaining) and reduce `npm audit --omit=dev` to `0` vulnerabilities.
- Added analytics TTL cache, SQL-level churn aggregations, pipeline caching, public IBM Telco & UCI Online Retail adapters, independent WDBC benchmark (`ROC-AUC=0.9318`), live 6-service Docker Compose verification, and Playwright Chromium E2E testing.

## [1.0.0] - 2026-12-04

### Added
- Initial complete build of PredictIQ platform across Auth/RBAC, Star Schema ETL, Statistical EDA, ML/XAI pipelines, MLflow + Evidently MLOps, Grounded AI Assistant, Power BI module, Docker/Terraform/K8s/Monitoring IaC, and 16-page React + TypeScript UI.
