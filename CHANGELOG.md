# Changelog

All notable changes to **PredictIQ – Enterprise Predictive Analytics & Cloud Intelligence Platform** are documented in this file.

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
- **Render Build Failure (`COPY ai_assistant ./ai_assistant`):** Removed non-existent top-level `ai_assistant` copy instruction from `Dockerfile` and `.github/workflows/deploy.yml` (AI assistant implementation lives inside `backend/app/api/routes/assistant.py` and `backend/app/services/assistant_service.py`), expanded Power BI + documentation inclusions, and added Linux heap tuning (`MALLOC_ARENA_MAX=2`, `OPENBLAS_NUM_THREADS=1`).
- **PostgreSQL Star-Schema SQL `ROUND` Compatibility:** Replaced un-cast `ROUND(double precision, integer)` calls across all 4 CTE/window queries in `analytics/sql_warehouse_queries.py` with `ROUND(CAST(... AS NUMERIC), 2)` + `Decimal` normalization, resolving live HTTP 500 errors on `/api/v1/analytics/sales` and `/api/v1/analytics/customers`.
- **Cross-OS & Ephemeral Storage Resilience:** Fixed Windows backslash basename extraction in `scripts/start_production.py` (`_reconcile_artifact_paths`) and `backend/app/services/training_service.py` (`_load_active_churn_model`), added deterministic `seed=42` CSV re-materialization on ephemeral filesystems in `backend/app/services/dataset_service.py`, and added Postgres-backed registered-model fallback in `backend/app/api/routes/models.py` (`get_model_registry`).

## [1.3.0] - 2026-12-05

### Added & Verified (Phase 8 Completion – Microsoft Power BI Desktop & Analytics Alignment)
- Saved genuine compiled **`powerbi/PredictIQ_Enterprise_Analytics.pbix`** (`543,703` bytes) directly from Microsoft Power BI Desktop (`2.160.1151.0`) with all `11` semantic model tables refreshed into VertiPaq and verified live against `msmdsrv` via `Microsoft.PowerBI.Tabular.dll` (`ContainsErrors=False`) and `Microsoft.PowerBI.AdomdClient.dll`.
- Captured `5` genuine Microsoft Power BI Desktop report screenshots (`powerbi/screenshots/01_executive_overview.png` .. `05_predictive_intelligence.png`) and embedded them in `README.md`.
- Added PBIR-Legacy top-level `"pods"` Drillthrough binding + `"howCreated": 5` (`Drillthrough`) in `scripts/build_powerbi_project.py` plus styled `← Back` action chrome (`pd_back_bg`/`pd_back_lbl`) and clean action-button icons across sidebar nav/reset controls; verified live Category Drill-Down, `CUST-0118 -> Customer Drill-Through -> ← Back`, Region slicer + Reset All Filters bookmark, and hover tooltips in Power BI Desktop.

### Fixed (Cross-Platform Analytics Consistency)
- **MoM & YoY Growth Alignment:** Standardized completed-calendar-month comparisons (`>= 15` active days) in `backend/app/services/analytics_service.py` (`+4.81%` MoM Nov 2026 `$702.65K` vs Oct 2026 `$670.40K`; `+44.96%` YoY vs Nov 2025 `$484.72K`), eliminating the misleading partial-month `-88.57%` comparison while displaying Dec 1–4 MTD (`$80.30K`) separately across FastAPI, React, and Power BI (`62` DAX measures).
- **Repeat Customer Rate Transparency:** Confirmed via SQL and DAX that `260 / 260` (`100.00%`) of transacting buyers placed `8`–`29` orders while `260 / 1,200` (`21.67%`) of registered accounts transacted; surfaced both denominators explicitly across backend payloads, frontend labels, and Power BI Page 3 KPI cards.
- **Predictive Metrics & Scope Guardrails:** Added `confidence_interval_method` to `training_service.py` (`95% normal-approximation residual interval: pred +/- 1.96 * test_RMSE * sqrt(1 + 0.02 * h)` floored at `0`), labeled `ModelRegistryPage.tsx` and Power BI MLOps tables with `[SYNTHETIC DEMO]` scope separation, and kept anomaly telemetry strictly labeled as statistical deviations rather than confirmed fraud.

## [1.2.0] - 2026-12-04

### Added (Phase 8 – Power BI Project & Enterprise Reporting)
- Added `scripts/build_powerbi_project.py` generating the complete native Power BI Project (`powerbi/PredictIQ_Enterprise_Analytics.pbip`), TMDL Semantic Model (`11` tables, `8` relationships, `dim_date` Date Table keyed on `full_date`, `59` validated DAX measures), `5`-page `1920 × 1080` PBIR-Legacy report (`Executive Overview`, `Sales Analytics`, `Customer Analytics`, `Regional & Product`, `Predictive Intelligence`), `PredictIQ Tooltip`, `Customer Drill-Through`, `5` per-page Reset Filter bookmarks, reusable `powerbi/themes/PredictIQ_Enterprise_Theme.json`, and `powerbi/sample_data/fact_ml_models.csv`.
- Synced `powerbi/dax/measures_and_columns.dax`, `powerbi/power_query/transform_star_schema.pq`, `powerbi/DATA_MODEL_AND_RELATIONSHIPS.md`, and `powerbi/DASHBOARD_GUIDE.md` with exact Desktop `.pbix` save & screenshot export steps.
- Added `tests/test_powerbi_project.py` validating `.pbip` structure, theme tokens, TMDL star schema/date table, and zero-overlap/bounds-checked `report.json` visuals; verified TMDL via `Microsoft.PowerBI.Tabular.dll` (`ContainsErrors=False`) and `20 / 20` metric reconciliation checks against FastAPI & SQL warehouse outputs.

## [1.1.0] - 2026-12-04

### Security
- Replaced `python-jose` / `ecdsa` with `pyjwt[crypto]==2.15.1`; upgraded `fastapi==0.165.1`, `starlette==1.10.0`, `python-multipart==0.0.34`, `python-dotenv==1.2.4`, `mlflow==3.18.0`, `pyarrow==26.0.1`, `pyasn1==0.6.5`, `pytest==9.2.0`, `pytest-cov==7.1.0`, eliminating all **57** `pip-audit` CVEs (**`0` known vulnerabilities remaining**).
- Upgraded `react-router-dom` from `6.x` to `^7.18.7`, reducing `npm audit --omit=dev` production findings to **`0` vulnerabilities**.
- Enforced production `SECRET_KEY` rejection on default/weak secrets (`APP_ENV=production`), gated demo account creation & UI demo login buttons behind `ENABLE_DEMO_ACCOUNTS` / `import.meta.env.DEV`, added DNS-resolved SSRF URL validation, upload filename sanitization, and CORS origin constraints.

### Changed & Optimized
- Added thread-safe analytics TTL cache with explicit ETL/training/promotion invalidation, tuple-based DataFrame hydration, SQL-level churn aggregations (`func.avg`/`case`), `mtime`-keyed ML pipeline caching, and cached zero-baseline SHAP explainers (`analytics_service.py`, `training_service.py`, `explainability.py`).
- Live single-worker `uvicorn` benchmark speedups (`c=20`): `/api/v1/analytics/executive` `p95` improved `18,353.6 ms -> 86.24 ms` (`212.8x`) and throughput rose `1.59 -> 299.79 RPS` (`188.5x`); `/api/v1/analytics/sales` `p95` improved `14,725.46 ms -> 168.98 ms` (`87.1x`) and throughput rose `1.87 -> 200.47 RPS` (`107.2x`).
- Added adapters & strictly separated evaluations for public **IBM Telco Customer Churn** (`7,043` rows) and **UCI Online Retail ID 352** (`15,000` sampled rows, CC BY 4.0) plus an independent **UCI/WDBC Breast Cancer** anomaly benchmark (`ROC-AUC = 0.9318`).
- Parameterized host ports in `docker-compose.yml` (`POSTGRES_PORT`, `BACKEND_PORT`, `FRONTEND_PORT`, `MLFLOW_PORT`, `PROMETHEUS_PORT`, `GRAFANA_PORT`), verified all 6 containers live with Prometheus scrape target `up`, container restart persistence, and live PostgreSQL 16 execution of all 9 Power BI `vw_pbi_*` views.
- Expanded automated checks to `23 / 23` Pytest (`87%` coverage), `5 / 5` Vitest, and interactive Playwright verification (`16` routes, churn form + SHAP, Power BI ZIP/XLSX/PDF downloads, AI assistant factual/unsupported/injection checks).

## [1.0.0] - 2026-12-04

### Added
- Initial complete build of PredictIQ platform across Auth/RBAC, Star Schema ETL, Statistical EDA, ML/XAI pipelines, MLflow + Evidently MLOps, Grounded AI Assistant, Power BI module (`powerbi/`), Docker/Terraform/K8s/Monitoring IaC, and 16-page React + TypeScript UI.
