# PredictIQ – Enterprise Predictive Analytics & Cloud Intelligence Platform

[![PredictIQ CI/CD](https://github.com/kamalpraneeth/predictiq-cloud-analytics-mlops/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/kamalpraneeth/predictiq-cloud-analytics-mlops/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/Python-3.11%2B-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-0.165.1-009688?logo=fastapi&logoColor=white)
![React](https://img.shields.io/badge/React-18.3-61DAFB?logo=react&logoColor=111827)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-16-4169E1?logo=postgresql&logoColor=white)
![Docker](https://img.shields.io/badge/Docker-Compose-2496ED?logo=docker&logoColor=white)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

**Developer:** Batchu Kamal Praneeth  
**Repository:** [`kamalpraneeth/predictiq-cloud-analytics-mlops`](https://github.com/kamalpraneeth/predictiq-cloud-analytics-mlops)

PredictIQ is an end-to-end enterprise analytics, machine learning, data engineering, MLOps, and Business Intelligence platform live at **[https://predictiq-cloud-analytics.onrender.com](https://predictiq-cloud-analytics.onrender.com)** (`$0/month` Render Free Docker Web Service + Neon Free PostgreSQL 16) with one-click **Explore Demo (Read-Only Sandbox)** for instant evaluation, while also running cleanly on local **Windows CPU-only environments** and supporting full 6-service Docker Compose, AWS/Terraform IaC, Kubernetes manifests, Prometheus/Grafana observability, and Microsoft Power BI Desktop assets.

### Live Production Deployment (`$0/month`, Zero Credit Card)
- **Public App URL:** https://predictiq-cloud-analytics.onrender.com
- **API & Interactive Swagger Docs:** https://predictiq-cloud-analytics.onrender.com/docs
- **Health & Readiness Endpoints:** `/api/v1/health` · `/api/v1/health/ready`
- **Interactive Product Demo Access:** Click **Explore Demo** on `/login` (`demo@predictiq.ai`, read-only `viewer` role; development quick-login buttons and public self-registration remain disabled in production with `ENABLE_DEMO_ACCOUNTS=false` and `ALLOW_PUBLIC_REGISTRATION=false`, and viewer mutation attempts return `403 Forbidden`).
- **Free Cloud Architecture Note:** Hugging Face's Space API returned `402 Payment Required` on Docker Spaces (`cpu-basic` gated behind paid PRO), so PredictIQ runs as a hardened single-container Docker deployment on **Render Free (`512 MB RAM`, no credit card required, sleeps after 15 min idle with ~1 min cold start)** backed by a non-expiring **Neon Free PostgreSQL 16** star-schema warehouse (`us-east-2`).

---

## Live Cloud Production Captures (Render Free + Neon PostgreSQL 16)

![Deployed Executive Overview](docs/screenshots/deployed_02_executive_overview.png)

| Production Login & Read-Only Sandbox | Sales Analytics (PostgreSQL Star Schema SQL) |
| :---: | :---: |
| ![Deployed Login Portal](docs/screenshots/deployed_01_login_public_demo.png) | ![Deployed Sales Analytics](docs/screenshots/deployed_04_sales_analytics.png) |

| Churn Prediction & Real-Time SHAP | Sales Forecasting (Approximate 95% CI) |
| :---: | :---: |
| ![Deployed Churn & SHAP](docs/screenshots/deployed_05_churn_prediction.png) | ![Deployed Sales Forecasting](docs/screenshots/deployed_06_sales_forecasting.png) |

| Model Registry & Governance Ledger | Grounded AI Assistant & Reports / Power BI |
| :---: | :---: |
| ![Deployed Model Registry](docs/screenshots/deployed_09_model_registry.png) | ![Deployed Power BI Reports](docs/screenshots/deployed_12_reports_powerbi.png) |

---

## Visual Overview (Playwright Chromium Captures)

![Executive Overview](docs/screenshots/02_executive_overview.png)

| Churn Prediction & SHAP Explainability | Sales Analytics & Star Schema Metrics |
| :---: | :---: |
| ![Churn Prediction & Real-Time SHAP Scoring](docs/screenshots/05_churn_prediction.png) | ![Sales Analytics & Dimensional Breakdown](docs/screenshots/04_sales_analytics.png) |

| Sales Forecasting & Confidence Intervals | Model Monitoring & Evidently Drift Audit |
| :---: | :---: |
| ![Sales Forecasting & Confidence Intervals](docs/screenshots/06_sales_forecasting.png) | ![Model Monitoring & Evidently Drift Audit](docs/screenshots/10_model_monitoring.png) |

| Grounded AI Business Assistant | Microsoft Power BI & Enterprise Reports |
| :---: | :---: |
| ![Grounded AI Business Assistant](docs/screenshots/11_ai_assistant.png) | ![Microsoft Power BI & Enterprise Reports](docs/screenshots/12_reports_powerbi.png) |

| Data Management & Ingestion | Customer Segmentation (RFM K-Means) |
| :---: | :---: |
| ![Data Management & Upload](docs/screenshots/03_data_management.png) | ![RFM Customer Segmentation](docs/screenshots/07_segmentation.png) |

| Anomaly Detection (Isolation Forest) | MLflow Model Registry & Governance |
| :---: | :---: |
| ![Anomaly Detection Dashboard](docs/screenshots/08_anomaly_detection.png) | ![MLflow Model Registry](docs/screenshots/09_model_registry.png) |

| Authentication Portal | Light Mode Executive Theme |
| :---: | :---: |
| ![Login & Registration Portal](docs/screenshots/01_login.png) | ![Light Theme Executive Overview](docs/screenshots/13_executive_toggled_theme.png) |

---

## Microsoft Power BI Desktop Dashboards (Genuine Desktop Captures)

Rendered live in **Microsoft Power BI Desktop Free (`2.160.1151.0`)** from [`powerbi/PredictIQ_Enterprise_Analytics.pbip`](powerbi/PredictIQ_Enterprise_Analytics.pbip) and compiled into [`powerbi/PredictIQ_Enterprise_Analytics.pbix`](powerbi/PredictIQ_Enterprise_Analytics.pbix) (`543,703` bytes / `0.52 MB`) across `11` refreshed VertiPaq tables (`8` star-schema relationships, `62` DAX measures, `[SYNTHETIC DEMO]` scope labels, completed-period MoM/YoY alignment, and `pods`-bound Customer Drill-Through):

![Power BI Desktop Executive Overview](powerbi/screenshots/01_executive_overview.png)

| Sales Analytics (Completed-Month + MTD Split & Category Drill-Down) | Customer Analytics (Active vs All-Registered Repeat Denominators & Churn Roster) |
| :---: | :---: |
| ![Power BI Desktop Sales Analytics](powerbi/screenshots/02_sales_analytics.png) | ![Power BI Desktop Customer Analytics](powerbi/screenshots/03_customer_analytics.png) |

| Regional & Product Performance (Treemap, Margin Rankings & Scope Note) | Predictive Intelligence & MLOps (95% Residual CI & Statistical Anomalies) |
| :---: | :---: |
| ![Power BI Desktop Regional and Product Performance](powerbi/screenshots/04_regional_product.png) | ![Power BI Desktop Predictive Intelligence](powerbi/screenshots/05_predictive_intelligence.png) |

---

## Key Platform Capabilities

| Domain | Implemented Modules & Evidence |
| :--- | :--- |
| **Security & Backend API** | FastAPI + Pydantic v2 + SQLAlchemy 2.0 + Alembic migrations; `pwdlib` Argon2id hashing, `PyJWT` (`pyjwt[crypto]`) HS256 JWT auth, RBAC (`admin`, `analyst`, `viewer`), auth rate limiting, production `SECRET_KEY` validator, disabled-by-default production demo accounts (`ENABLE_DEMO_ACCOUNTS=false`), DNS-resolved SSRF guard, upload path-traversal protection, `SensitiveDataFilter` JSON logging (`47` OpenAPI endpoints) |
| **Data Engineering & Warehouse** | CSV/Excel/JSON/REST upload, SHA-256 dataset versioning (`v1`, `v2`), Pandera schema validation, weighted quality scoring, idempotent incremental ETL into Kimball Star Schema (`dim_date`, `dim_region`, `dim_product`, `dim_customer`, `fact_sales`), APScheduler automation, adapters for **IBM Telco Churn** & **UCI Online Retail (CC BY 4.0)** |
| **BI Analytics & Statistical EDA** | Cross-dialect CTE + Window Function SQL warehouse queries (`RANK()`, running totals, 3-month moving averages, retention cohorts), dynamic Executive/Sales/Customer filters, thread-safe TTL cache + SQL aggregate churn stats, SciPy Mann-Whitney U & Pearson correlation tests |
| **Machine Learning & SHAP XAI** | Leakage-free validation-selected Churn (`LogisticRegression`, `RandomForest`, `XGBoost` + ROC/PR curves), 5-model Sales Forecasting (`SeasonalNaive`, `MovingAverage`, `Ridge`, `RandomForest`, `XGBoost` + walk-forward RMSE & causal Fourier seasonality), RFM K-Means Segmentation, Isolation Forest Anomaly Detection (+ independent WDBC benchmark), cached SHAP `LinearExplainer` / `TreeExplainer` |
| **MLOps & Monitoring** | DB-backed MLflow `3.18.0` tracking (`data/mlflow.db`) & Model Registry, evaluation-guarded promotion & 1-click Champion Rollback ledger, Evidently AI `DataDriftPreset` + PSI + KS + Wasserstein drift & F1 degradation checks, covariate shift simulation |
| **Grounded AI Assistant & Exports** | Parameterized read-only SQL/ML analyst with prompt/SQL-injection guardrails, unsupported-domain boundaries, optional local Ollama (`llama3.2:1b`) & deterministic fallback; ReportLab PDF, Excel, CSV, JSON exports |
| **Microsoft Power BI Module** | Compiled & Desktop-verified `.pbix` (`powerbi/PredictIQ_Enterprise_Analytics.pbix`, `543,703` bytes) + editable `.pbip` project (`powerbi/PredictIQ_Enterprise_Analytics.pbip`): `11`-table TMDL Semantic Model (`dim_date` Time table, `1:*` single-direction star schema, `62` DAX measures), `5`-page `1920 × 1080` report + Report Tooltip + `pods` Customer Drill-Through + Reset Bookmarks, `PredictIQ_Enterprise_Theme.json`, PostgreSQL `vw_pbi_*` views, Power Query M, `10` CSVs + Excel workbook, and `5` genuine Desktop captures (`powerbi/screenshots/`) |
| **DevOps, Cloud & Observability** | 6-service Docker Compose (`postgres`, `backend`, `frontend`, `mlflow`, `prometheus`, `grafana`), GitHub Actions CI/CD, Terraform AWS IaC (validated via `terraform validate`), Kubernetes YAML (`7` resource specs), Prometheus `/api/v1/metrics` |

---

## Verified ML Evaluations (Public Datasets vs Synthetic Demos Separated)

All metrics below are directly observed outputs stored in [docs/evaluation_comparison.json](docs/evaluation_comparison.json) and `scripts/train_all_models.py`:

### 1. Public Benchmark Datasets (`scripts/evaluate_public_and_independent.py`)
- **IBM Sample Telco Customer Churn (`7,043` rows, `quality = 97.72%`):**
  - `XGBoost` (selected by validation `val_roc_auc = 0.8512`): `test ROC-AUC = 0.8391`, `PR-AUC = 0.6527`, `F1 = 0.6148`
  - `RandomForest` (`val_roc_auc = 0.8495`): `test ROC-AUC = 0.8405`, `PR-AUC = 0.6498`, `F1 = 0.6174`
  - `LogisticRegression` (`val_roc_auc = 0.8490`): `test ROC-AUC = 0.8386`, `PR-AUC = 0.6450`, `F1 = 0.6127`
- **UCI ML Repository Online Retail ID 352 (`15,000` sampled rows, CC BY 4.0, `quality = 96.26%`, zero fabricated cost/profit):**
  - Sales Forecasting (`val_rmse` selection): `Ridge` (`val_rmse = 425.58`, `test_rmse = 658.11`, `WAPE = 38.74%`, `Walk-Forward RMSE = 485.82`) vs `RandomForest` (`val = 453.51`), `XGBoost` (`val = 477.83`), `SeasonalNaive` (`val = 558.50`), `MovingAverage` (`val = 576.29`)
  - Customer Segmentation (RFM K-Means across `3,131` customers): Optimal `k = 4`, `Silhouette Score = 0.3126`, `Inertia = 3357.5`
- **Independent External Anomaly Benchmark (`UCI/WDBC Breast Cancer` rare-class split, `397` rows, `40` true outliers):**
  - `IsolationForest` (`contamination = 0.1008`): `ROC-AUC = 0.9318`, `Precision = 0.60`, `Recall = 0.60`, `F1 = 0.60`

### 2. Clearly Labeled `[SYNTHETIC DEMO]` Datasets (`data/predictiq.db` + `data/mlflow.db`)
- **Customer Churn (`1,200` rows; `780` train / `180` val / `240` test):**
  - `LogisticRegression` (`val_roc_auc = 0.7550`, Champion): `test ROC-AUC = 0.7627`, `PR-AUC = 0.5020`, `Recall = 0.7500`, `F1 = 0.4828`
  - `RandomForest` (`val_roc_auc = 0.7429`): `test ROC-AUC = 0.7348`, `PR-AUC = 0.4657`, `F1 = 0.4848`
  - `XGBoost` (`val_roc_auc = 0.7143`): `test ROC-AUC = 0.7146`, `PR-AUC = 0.4823`, `F1 = 0.4756`
- **Sales Forecasting (`270` train / `58` val / `58` test days):**
  - `Ridge` (`val_rmse = 11019.58`, Champion): `test RMSE = 9272.34`, `MAE = 7131.71`, `WAPE = 31.19%`, `Walk-Forward RMSE = 12309.96`
  - `RandomForest` (`val_rmse = 11261.66`): `test RMSE = 9000.59`, `WAPE = 31.25%`, `Walk-Forward RMSE = 12325.55`
  - `XGBoost` (`val_rmse = 11713.31`): `test RMSE = 9223.96`, `WAPE = 32.36%`, `Walk-Forward RMSE = 12937.40`
  - Baselines: `MovingAverage` (`val_rmse = 12089.53`, `test RMSE = 10537.74`), `SeasonalNaive` (`val_rmse = 15101.96`, `test RMSE = 13602.04`)
- **Customer Segmentation (K-Means RFM, `260` customers):** Optimal `k = 3`, `Silhouette Score = 0.2993`, `Inertia = 376.46`
- **Anomaly Detection (Isolation Forest, `1,000` transactions):** `50` flagged (`5.0%`), `F1 vs benchmark = 0.9474` (`Precision = 0.90`, `Recall = 1.00`)
- **Evidently Drift Baseline (`customer_churn`):** `drift_share = 0.00%`, `avg_psi = 0.0228`, `retraining_recommended = False`

---

## Live HTTP Concurrency Benchmarks & Optimization (`uvicorn`)

Measured live against single-worker `uvicorn app.main:app` across concurrency levels `1, 5, 10, 20` ([docs/perf_baseline.json](docs/perf_baseline.json) vs [docs/perf_optimized.json](docs/perf_optimized.json)) after adding thread-safe analytics TTL caching, tuple-based DataFrame loading, SQL-level churn aggregations, mtime-keyed pipeline caching, and cached zero-baseline SHAP explainers:

| Endpoint | Concurrency | Baseline `p50 / p95 (ms)` | Optimized `p50 / p95 (ms)` | Throughput (`RPS`) | Errors |
| :--- | :---: | :---: | :---: | :---: | :---: |
| `GET /api/v1/health` | `1` / `20` | `2.99 / 3.85` · `23.07 / 87.83` | `3.48 / 4.55` · `29.50 / 63.38` | `283.63` · `523.04` | `0.0%` |
| `GET /api/v1/analytics/executive` | `1` / `20` | `113.90 / 190.55` · `9952.71 / 18353.60` | **`4.05 / 5.94` · `61.65 / 86.24`** | `7.58 -> 237.20` · **`1.59 -> 299.79`** | `0.0%` |
| `GET /api/v1/analytics/sales` | `1` / `20` | `106.26 / 188.11` · `9105.94 / 14725.46` | **`4.28 / 5.22` · `81.16 / 168.98`** | `8.77 -> 228.38` · **`1.87 -> 200.47`** | `0.0%` |
| `GET /api/v1/predictions/latest/churn_prediction` | `1` / `20` | `6.65 / 7.72` · `129.19 / 179.33` | `7.13 / 7.91` · `121.38 / 171.01` | `140.56` · `147.06` | `0.0%` |
| `POST /api/v1/predictions/churn/single` | `1` / `10` | `19.48 / 21.13` · `183.50 / 299.44` | `17.30 / 23.58` · `155.60 / 185.81` | `54.63` · `62.37` | `0.0%` |

---

## Automated QA, Security & Infrastructure Verification

- **Backend + ML + Power BI Pytest Suite:** `31 / 31` tests passed covering auth/RBAC, ETL/SQL, PostgreSQL `ROUND(CAST(... AS NUMERIC), 2)` star-schema compatibility, completed-period/MTD growth & repeat-rate regressions, ML/MLOps, ephemeral dataset & cross-OS artifact recovery, assistant/reports, and `.pbip` TMDL/PBIR/theme/`pods` validation (`tests/test_powerbi_project.py`); live Power BI Desktop (`2.160.1151.0`) saved genuine `powerbi/PredictIQ_Enterprise_Analytics.pbix` (`543,703` bytes), refreshed all `11` tables cleanly, verified live DAX via `AdomdClient.dll`, and passed `21 / 21` FastAPI/SQL reconciliation checks + clean-clone `ExportFolderPath` verification
- **Frontend Tests & Build:** `tsc --noEmit` (`0` errors), Vitest `5 / 5` passed, Vite production bundle compiled cleanly
- **Playwright Chromium E2E (`tests/e2e/verify_ui_e2e.py`):** Verified both locally and live against **`https://predictiq-cloud-analytics.onrender.com`** (`--mode demo`, `16 / 16` routes verified, interactive region filter, single-customer churn SHAP form, forecast calibration notice, `.pbix`/ZIP/XLSX/PDF downloads, factual/unsupported/injection AI assistant checks, dark/light theme toggle, `390x844` mobile viewport, unauthenticated `401` & demo `403` isolation, `14` deployed screenshots captured, `0` page errors, `0` 4xx/5xx responses)
- **Live Render Production & CI Linux Docker Checks:** GitHub Actions CI (`ubuntu-latest`) verified `docker build --no-cache -f Dockerfile` + `--memory=512m` OOM-capped container smoke testing across all `17` SPA routes & concurrent bursts; live Render Free (`process_rss_mb=474.0`–`485.9 MB <= 512 MB`, `24/24` concurrent burst at `c=8`, HTTP `301 -> HTTPS`, HSTS/nosniff/`SAMEORIGIN` headers, Neon PostgreSQL persistence across container restarts, warm HTTPS `p50`: `/health` `437.1 ms`, `/analytics/executive` `411.8 ms`, `/predictions/churn/single` SHAP `590.1 ms`, `/assistant/query` `931.5 ms`, `/reports/powerbi-pbix` `1103.5 ms`)
- **Static & Security Scans:** Ruff `All checks passed!`; Bandit `0` High / `0` Medium severity issues across `backend/app`, `data_engineering`, `analytics`, `ml_pipelines`, and `mlops`; **`pip-audit --vulnerability-service osv` `No known vulnerabilities found`** (`0` CVEs); **`npm audit --omit=dev` `0` production vulnerabilities**; `0` hardcoded secrets in repository scan
- **Docker Compose & Power BI Live Stack:** All `6` services (`postgres`, `backend`, `frontend`, `mlflow`, `prometheus`, `grafana`) booted & probed (`HTTP 200`, Prometheus backend target `up`), demo login rejected in production (`401`), PostgreSQL user registration & star schema persisted across container restarts, and all `9` Power BI views (`vw_pbi_*`) executed cleanly on live PostgreSQL 16
- **IaC & Manifests:** Terraform `1.11.2` (`fmt -check`, `init -backend=false`, `validate`) passed with zero billable resources applied; `7` Kubernetes resource manifests validated cleanly via PyYAML

---

## Quick Start (Windows Local Development, Zero Paid Services)

### 1. Backend & Seeded Warehouse Setup
```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt

Set-Location backend
..\.venv\Scripts\python.exe -m alembic upgrade head
Set-Location ..

.\.venv\Scripts\python.exe scripts\seed_demo_data.py
.\.venv\Scripts\python.exe scripts\train_all_models.py
```

### 2. Run API & Frontend Locally
```powershell
# Terminal 1: FastAPI (http://127.0.0.1:8000 | Swagger: /docs)
Set-Location backend
..\.venv\Scripts\uvicorn.exe app.main:app --host 127.0.0.1 --port 8000

# Terminal 2: React + Vite SPA (http://localhost:5173)
Set-Location frontend
npm install
npm run dev
```
Or launch cleanly using `.\scripts\start_local.ps1`.

### 3. Local Development Demonstration Credentials (Disabled in Production)
| Role | Email | Password | Permissions |
| :--- | :--- | :--- | :--- |
| **Admin** | `admin@predictiq.ai` | `PredictIQ#Admin2026` | Full RBAC, Model Promotion/Rollback, Users & Settings |
| **Analyst** | `analyst@predictiq.ai` | `PredictIQ#Analyst2026` | Uploads, ETL, ML Training, Predictions, Drift Monitoring |
| **Viewer** | `viewer@predictiq.ai` | `PredictIQ#Viewer2026` | Read-Only BI Dashboards, AI Assistant & Exports |

> [!IMPORTANT]
> When running Docker Compose (`APP_ENV=production`), set a strong non-default `SECRET_KEY` (32+ chars) in `.env` or your environment; demo seeding stays disabled unless `ENABLE_DEMO_ACCOUNTS=true` and public registration stays disabled unless `ALLOW_PUBLIC_REGISTRATION=true`. Override `POSTGRES_PORT`, `BACKEND_PORT`, or `FRONTEND_PORT` if local ports are occupied.

---

## Docker Compose & Optional Cloud Deployment

```bash
# Set strong non-default SECRET_KEY first (e.g. export SECRET_KEY="...")
docker compose up -d --build

# Full MLOps & Observability profiles (MLflow UI :5000, Prometheus :9090, Grafana :3001)
docker compose --profile mlops --profile monitoring up -d --build
```

- Architecture & Mermaid Diagrams: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md)
- Requirements Traceability Matrix: [REQUIREMENTS_TRACEABILITY.md](REQUIREMENTS_TRACEABILITY.md)
- Project Status Tracker: [PROJECT_STATUS.md](PROJECT_STATUS.md)
- Changelog: [CHANGELOG.md](CHANGELOG.md)
- License: [LICENSE](LICENSE)
- Optional AWS Terraform & EC2 Deployment: [docs/AWS_DEPLOYMENT.md](docs/AWS_DEPLOYMENT.md)
- Power BI Free Data Model & Dashboard Setup: [powerbi/DASHBOARD_GUIDE.md](powerbi/DASHBOARD_GUIDE.md)
- 5-Minute Product Walkthrough Script: [docs/DEMO_GUIDE.md](docs/DEMO_GUIDE.md)
- Troubleshooting Guide: [docs/TROUBLESHOOTING.md](docs/TROUBLESHOOTING.md)
