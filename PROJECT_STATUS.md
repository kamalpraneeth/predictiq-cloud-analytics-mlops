# PredictIQ – Project Status Tracker

**Developer:** Batchu Kamal Praneeth  
**Last Updated:** 2026-12-04  
**Overall Status:** Verified Pre-Publishing Candidate (Zero Paid Services Provisioned)

## Phase Progress
| Phase | Scope | Status | Observed Verification Evidence |
| :--- | :--- | :--- | :--- |
| Phase 1 | Auth (`pwdlib` Argon2id + `PyJWT` HS256 + RBAC), Rate Limiter, Prod Guards & React Shell | **Done** | Alembic `2f51dff76676` applied; Argon2/JWT/expiration/RBAC/rate-limit/CORS/SSRF/upload/prod-secret tests pass in `tests/test_auth_and_security.py` |
| Phase 2 | Data Engineering, Pandera Quality, Idempotent ETL, Star Schema, Public Adapters & Power BI | **Done** | `fact_sales` (`4,364`), `dim_customer` (`1,200`), `dim_date` (`400`), `dim_product` (`10`), `dim_region` (`4`); 0 duplicates on rerun; IBM Telco (`7,043`) & UCI Online Retail (`15,000`) adapters; `9` CSVs + `predictiq_star_schema.xlsx`; `9` `vw_pbi_*` views verified live on PostgreSQL 16 |
| Phase 3 | ML Pipelines (Churn, 5-Model Forecasting, K-Means, Isolation Forest), External Benchmark & SHAP | **Done** | Synthetic Demo: LogReg Churn (`val=0.7550`, `test ROC-AUC=0.7627`), Ridge Forecast (`val=11019.58`, `test RMSE=9272.34`), KMeans `k=3` (`0.2993`), IsolationForest (`F1=0.9474`). Public/External: IBM Telco XGBoost (`val=0.8512`, `test=0.8391`), UCI Retail Ridge (`val=425.58`), UCI/WDBC Anomaly (`ROC-AUC=0.9318`) |
| Phase 4 | MLflow `3.18.0` Registry, Non-Auto-Promotion, Rollback & Evidently Monitoring | **Done** | All 4 models logged & registered cleanly (`data/mlflow.db`); rollback lineage (`rolled_back_from_id`), validation-based champion selection & Evidently shift checks verified in `test_ml_and_mlops.py` |
| Phase 5 | Grounded AI Assistant, Safety Guards, PDF/Office Exports, Health & Settings | **Done** | Factual SQL/ML queries, unsupported-domain boundary, prompt/SQL-injection blocking, ZIP/XLSX/PDF downloads verified in Pytest & Playwright |
| Phase 6 | Docker Compose 6-Container Stack, GitHub Actions CI, AWS Terraform, S3 (`moto`), K8s, Prometheus/Grafana | **Done** | All 6 containers (`postgres`, `backend`, `frontend`, `mlflow`, `prometheus`, `grafana`) verified live (`HTTP 200`, Prometheus target `up`, Postgres persistence across restart); Terraform `1.11.2` `fmt`/`init -backend=false`/`validate` passed; `7` K8s YAML docs validated; `moto` S3 tests pass |
| Phase 7 | Pytest (`87%`), Vitest, Ruff, Bandit, `pip-audit`/`npm audit`, Concurrency Optimization, Playwright E2E & Docs | **Done** | Pytest `23/23` passed (**`87%` coverage**, `3,744` stmts); Vitest `5/5`; `tsc` & `vite build` exit `0`; Ruff clean; Bandit `0` Med/High (`7,755` LOC); **`pip-audit` `0` CVEs**; **`npm audit --omit=dev` `0` prod vulns**; live HTTP concurrency (`c=20` exec `p95` `18353.6ms -> 86.24ms`, `RPS` `1.59 -> 299.79`); Playwright `16/16` routes + interactive flows + `13` screenshots |

## Local Environment Baseline & Honest Limitations
- **OS & Python:** Windows host (`Python 3.12.8` `.venv` with `0` CVEs in `backend/requirements.txt`; Docker runtime targets `python:3.11-slim`).
- **Node.js / npm:** `v24.18.0` / `11.16.0` (`npm audit --omit=dev`: `0` vulnerabilities with `react-router-dom@^7.18.7`; `3` devDependency advisories in `vitest`/`tinypool` excluded from production build; use `VITEST_SKIP_INSTALL_CHECKS=1` in restricted sandboxes).
- **Docker:** `28.3.3` (all 6 services built and verified live with `${POSTGRES_PORT:-5432}`, `${BACKEND_PORT:-8000}`, `${FRONTEND_PORT:-3000}` override support).
- **Terraform:** `1.11.2` portable binary verified `fmt -check`, `init -backend=false`, and `validate` (`hashicorp/aws v5.100.0`); zero billable AWS resources applied (`terraform apply` intentionally omitted).
- **kubectl:** `v1.32.2` installed locally without an active cluster (`7` Kubernetes resource definitions across `6` YAML files validated syntactically via PyYAML).
- **Ollama:** Not installed locally (`ollama.available = false`; UI badge displays `Rule-Based Fallback Active` and queries route cleanly through parameterized read-only SQL/ML engine).
- **Power BI Desktop:** Microsoft Store stub (`PBIDesktopStore.exe`) without CLI/COM automation on host; `.pbix` files are intentionally not fabricated. All SQL views (`9` views verified live on PostgreSQL 16), Power Query M scripts, DAX measures, CSVs/Excel (`predictiq_star_schema.xlsx`), and step-by-step build instructions live in `powerbi/`.
