# Changelog

All notable changes to **PredictIQ – Enterprise Predictive Analytics & Cloud Intelligence Platform** are documented in this file.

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
