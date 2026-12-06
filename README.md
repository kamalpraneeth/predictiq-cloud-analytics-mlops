# PredictIQ – Enterprise Predictive Analytics & Cloud Intelligence Platform

[![PredictIQ CI/CD](https://github.com/kamalpraneeth/predictiq-cloud-analytics-mlops/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/kamalpraneeth/predictiq-cloud-analytics-mlops/actions/workflows/ci.yml)
[![Enterprise Verification](https://github.com/kamalpraneeth/predictiq-cloud-analytics-mlops/actions/workflows/enterprise-verification.yml/badge.svg?branch=main)](https://github.com/kamalpraneeth/predictiq-cloud-analytics-mlops/actions/workflows/enterprise-verification.yml)
![Version](https://img.shields.io/badge/Release-v2.0.0-0EA5E9)
![Python](https://img.shields.io/badge/Python-3.11%2B-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-0.165.1-009688?logo=fastapi&logoColor=white)
![React](https://img.shields.io/badge/React-18.3-61DAFB?logo=react&logoColor=111827)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-16%20%2B%20pgvector-4169E1?logo=postgresql&logoColor=white)
![Kubernetes](https://img.shields.io/badge/Kubernetes-Helm%20%2B%20kind-326CE5?logo=kubernetes&logoColor=white)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

**Developer:** Batchu Kamal Praneeth  
**Repository:** [`kamalpraneeth/predictiq-cloud-analytics-mlops`](https://github.com/kamalpraneeth/predictiq-cloud-analytics-mlops)

PredictIQ (`v2.0.0`) is an end-to-end enterprise predictive analytics, data engineering, advanced MLOps, Generative AI + `pgvector` RAG, cloud infrastructure, and Business Intelligence platform live at **[https://predictiq-cloud-analytics.onrender.com](https://predictiq-cloud-analytics.onrender.com)** (`$0/month` Render Free Docker Web Service + Neon Free PostgreSQL 16 with live `pgvector 0.8.7`) featuring one-click **Interactive Product Demo** access, while also running cleanly on local **Windows/Linux CPU-only environments**, full Docker Compose observability stacks, real Kubernetes (`kind`) + Helm deployments, LocalStack AWS emulation + Terraform IaC, real Ollama LLM + `pgvector` RAG pipelines, and compiled Microsoft Power BI Desktop reports.

### Live Production Deployment (`$0/month`, Zero Credit Card)
- **Public App URL:** https://predictiq-cloud-analytics.onrender.com
- **API & Interactive Swagger Docs (`90` Operations / `83` Paths):** https://predictiq-cloud-analytics.onrender.com/docs
- **Health, Liveness, Readiness & Startup Probes:** `/api/v1/health` · `/api/v1/health/live` · `/api/v1/health/ready` · `/api/v1/health/startup`
- **Interactive Product Demo Access:** Click **Explore Demo** on `/login` (`demo@predictiq.ai`, read-only `viewer` role; development demo buttons and public self-registration remain disabled in production via `ENABLE_DEMO_ACCOUNTS=false` and `ALLOW_PUBLIC_REGISTRATION=false`, and viewer mutation attempts return `403 Forbidden`).
- **Live Cloud Infrastructure:** Single-container hardened Docker Web Service on **Render Free (`512 MB RAM`, sustained `305.8 MB` RSS / `232.7 MB` container cgroup RAM, sleeps after 15 min idle with ~35–60s cold start)** backed by persistent **Neon Free PostgreSQL 16 + `pgvector 0.8.7`** (`aws-us-east-2`) and a provisioned private **Neon Object Storage** bucket (`predictiq-storage`).

---

## Live Cloud Production Captures (`v2.0.0` on Render Free + Neon PostgreSQL 16 + `pgvector`)

![Deployed Executive Overview](docs/screenshots/deployed_02_executive_overview.png)

| Production Login & Interactive Product Demo | Sales Analytics (PostgreSQL Star Schema SQL) |
| :---: | :---: |
| ![Deployed Login Portal](docs/screenshots/deployed_01_login_public_demo.png) | ![Deployed Sales Analytics](docs/screenshots/deployed_04_sales_analytics.png) |

| Churn Prediction & Real-Time SHAP | Sales Forecasting (Approximate 95% CI) |
| :---: | :---: |
| ![Deployed Churn & SHAP](docs/screenshots/deployed_05_churn_prediction.png) | ![Deployed Sales Forecasting](docs/screenshots/deployed_06_sales_forecasting.png) |

| Model Registry & Governance Ledger | GenAI RAG & Read-Only NL2SQL Assistant (`pgvector`) |
| :---: | :---: |
| ![Deployed Model Registry](docs/screenshots/deployed_09_model_registry.png) | ![Deployed AI Business Assistant](docs/screenshots/deployed_11_ai_assistant.png) |

| Microsoft Power BI & Enterprise Reports | Model Monitoring & Evidently Drift Audit |
| :---: | :---: |
| ![Deployed Power BI Reports](docs/screenshots/deployed_12_reports_powerbi.png) | ![Deployed Model Monitoring](docs/screenshots/deployed_10_model_monitoring.png) |

| Data Management & Synthetic Isolation | Customer Segmentation (RFM K-Means) |
| :---: | :---: |
| ![Deployed Data Management](docs/screenshots/deployed_03_data_management.png) | ![Deployed RFM Segmentation](docs/screenshots/deployed_07_segmentation.png) |

| Anomaly Detection (Isolation Forest) | Light Theme Executive Overview |
| :---: | :---: |
| ![Deployed Anomaly Detection](docs/screenshots/deployed_08_anomaly_detection.png) | ![Deployed Light Theme Overview](docs/screenshots/deployed_13_executive_toggled_theme.png) |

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

## Key Platform Capabilities (`v2.0.0`)

| Domain | Implemented Modules & Observed Verification |
| :--- | :--- |
| **Enterprise Security & Multi-Tenancy** | FastAPI (`90` OpenAPI operations across `83` paths), Pydantic v2, SQLAlchemy 2.0, reversible Alembic migrations (`a91c4e7f2b10`), `pwdlib` Argon2id + password complexity validator, `PyJWT` HS256 (`jti`/`sid`/`org_id`), **Organizations & Workspaces**, strict cross-tenant isolation (`403`/`404`), **refresh token rotation with token-family replay revocation**, session revocation, 5-attempt brute-force lockout, email verification & password reset, least-privilege scoped `X-API-Key` auth, self-service account & org data purge, file magic-byte validation, DNS SSRF, CSRF/XSS/SQLi guards, live CSP/HSTS/COOP/CORP/`traceparent` headers, tenant audit logs |
| **Data Engineering & Warehouse** | CSV/Excel/JSON/REST upload, SHA-256 dataset versioning (`v1`, `v2`), Pandera schema validation, weighted quality scoring, idempotent incremental ETL into Kimball Star Schema (`dim_date`, `dim_region`, `dim_product`, `dim_customer`, `fact_sales`), APScheduler automation, logical gzipped SHA-256 backup & isolated restoration (`scripts/backup_restore_db.py`), public adapters for **IBM Telco Churn** & **UCI Online Retail (CC BY 4.0)** |
| **BI Analytics & Statistical EDA** | Cross-dialect CTE + Window Function SQL warehouse queries (`RANK()`, running totals, 3-month moving averages, retention cohorts), dynamic Executive/Sales/Customer filters, thread-safe bounded TTL cache, SciPy Mann-Whitney U & Pearson correlation tests |
| **Machine Learning & SHAP XAI** | Leakage-free validation-selected Churn (`LogisticRegression`, `RandomForest`, `XGBoost` + HPO + ROC/PR + uncertainty confidence intervals), 5-model Sales Forecasting (`SeasonalNaive`, `MovingAverage`, `Ridge`, `RandomForest`, `XGBoost` + `TimeSeriesSplit` HPO & causal `residual_ema7` target mode), RFM K-Means Segmentation, Isolation Forest Anomaly Detection (+ independent WDBC benchmark), exact NumPy interventional linear SHAP + `TreeExplainer` |
| **Complete Advanced MLOps** | Persistent MLflow `3.18.0` tracking & Model Registry, immutable job-scoped model artifacts (`data/models/<task>/<job_id>/`), SHA-256 tamper verification (`409` block on corrupted artifact), `FeatureSetVersion` registry, automated promotion gates (`val_rmse <= SeasonalNaive`, min ROC-AUC) & 1-click rollback lineage, Model Cards (`v1.0`), experiment comparison, DVC 3-stage pipeline (`dvc.yaml`, `params.yaml`), scheduled CI retraining (`.github/workflows/ml-training.yml`), serving-skew checks (`InferenceLog`), Evidently data drift + ground-truth Concept Drift + `ModelAlert` lifecycle, S3-compatible persistent storage (`force_path_style` supporting Neon Object Storage `predictiq-storage`, LocalStack & AWS S3) |
| **Genuine GenAI & `pgvector` RAG** | Configurable LLM abstraction (`OllamaProvider` + `OpenAICompatibleProvider` + zero-bloat 384-d `LocalSemanticEmbedder`), document ingestion/chunking/deduplication, native **PostgreSQL 16 `pgvector 0.8.7`** (`<=>` cosine operator), tenant-isolated retrieval, grounded `[DOC-n:Cn]` citations, read-only NL-to-SQL (`SET TRANSACTION READ ONLY` + allowlist firewall), conversation history, automated summaries & forecast explanations, prompt-injection & numerical grounding/hallucination evaluation. Verified with **real Ollama (`qwen2.5:0.5b` + `all-minilm`) + `pgvector:pg16` in CI (`146041701282`)**; Render `512 MB` runs live Neon `pgvector` + honest `safe_fallback` (`is_real_llm=false`) |
| **Microsoft Power BI Module** | Compiled & Desktop-verified `.pbix` (`543,703` bytes) + editable `.pbip` project (`11`-table TMDL Semantic Model, `8` relationships, `62` DAX measures, `5`-page `1920 × 1080` report + Tooltip + `pods` Customer Drill-Through + Reset Bookmarks, `PredictIQ_Enterprise_Theme.json`, PostgreSQL `vw_pbi_*` views, `5` genuine Desktop captures) |
| **Cloud, Kubernetes & DevOps Observability** | Hardened AWS Terraform IaC (`VPC`, `EC2`, `S3`, `RDS`, `IAM`, `SSM`, `CloudWatch`, `Budgets`, remote state — validated via Terraform `1.11.2`; LocalStack `3.8` emulation verified in CI `146041701287`; live `apply` withheld under zero-spend policy), full **Helm Chart** (`infrastructure/helm/predictiq/`) + raw K8s manifests verified end-to-end on a **real `kind` Kubernetes cluster** in CI (`146041701015`: deploy, inference, pod-kill self-healing, `helm upgrade`, `helm rollback`), 7-service Docker Compose (`postgres`, `backend`, `frontend`, `mlflow`, `prometheus`, `alertmanager`, `grafana`), 6 SLO/MLOps Prometheus alert rules, 10-panel Grafana dashboard, W3C `traceparent` + OpenTelemetry hooks, Gitleaks, Trivy `v0.36.0` IaC/image scans, and Anchore SPDX SBOM |

---

## Verified ML Evaluations (Public Datasets vs Synthetic Demos Separated)

All metrics below are directly observed outputs stored in [docs/evaluation_comparison.json](docs/evaluation_comparison.json) (`2026-12-06`):

### 1. Public Benchmark Datasets (`scripts/evaluate_public_and_independent.py`)
- **IBM Sample Telco Customer Churn (`7,043` rows, `quality = 97.72%`):**
  - `XGBoost` (selected via `val_roc_auc = 0.8512`): `test ROC-AUC = 0.8391`, `PR-AUC = 0.6527`, `F1 = 0.6148`
  - `RandomForest` (`val_roc_auc = 0.8495`): `test ROC-AUC = 0.8405`, `PR-AUC = 0.6498`, `F1 = 0.6174`
  - `LogisticRegression` (`val_roc_auc = 0.8490`): `test ROC-AUC = 0.8386`, `PR-AUC = 0.6450`, `F1 = 0.6127`
- **UCI ML Repository Online Retail ID 352 (`15,000` sampled rows, CC BY 4.0, `quality = 96.26%`, zero fabricated cost/profit):**
  - Sales Forecasting (`TimeSeriesSplit` HPO + causal `residual_ema7`, `val_rmse` selection): `RandomForest` (`val_rmse = 457.87` **`+17.1%`** vs `SeasonalNaive`, `walk_forward_rmse = 532.92` **`+14.6%`**, `test_rmse = 664.04`, `WAPE = 38.29%`) and `Ridge` (`val_rmse = 461.85` **`+16.4%`**, `walk_forward_rmse = 534.20`, `test_rmse = 679.39`) vs `XGBoost` (`val = 503.22`), `SeasonalNaive` (`val = 552.18`, `walk_forward = 623.94`, `test_rmse = 590.60` on Nov–Dec holiday surge), `MovingAverage` (`val = 581.30`)
  - Customer Segmentation (RFM K-Means across `3,131` customers): Optimal `k = 4`, `Silhouette Score = 0.3126`, `Inertia = 3357.5`
- **Independent External Anomaly Benchmark (`UCI/WDBC Breast Cancer` rare-class split, `397` rows, `40` true outliers):**
  - `IsolationForest` (`contamination = 0.1008`): `ROC-AUC = 0.9318`, `Precision = 0.60`, `Recall = 0.60`, `F1 = 0.60`

### 2. Clearly Labeled `[SYNTHETIC DEMO]` Datasets
- **Customer Churn (`1,200` rows):** `LogisticRegression` (`val_roc_auc = 0.7550`, `test ROC-AUC = 0.7627`, `PR-AUC = 0.5020`), `RandomForest` (`val = 0.7429`), `XGBoost` (`val = 0.7143`)
- **Sales Forecasting (`4,364` orders):** `Ridge` (`val_rmse = 10,612.96`, `test RMSE = 8,829.70` **`+32.9%`** vs `SeasonalNaive 13,165.21`, `WAPE = 30.20%`, `Walk-Forward RMSE = 11,610.24`)
- **Customer Segmentation (`260` customers):** Optimal `k = 3`, `Silhouette Score = 0.2993`
- **Anomaly Detection (`1,000` transactions):** `50` flagged (`5.0%`), `F1 vs benchmark = 0.9474` (`Precision = 0.90`, `Recall = 1.00`)

---

## Automated Verification & Enterprise Audit Reports

| Deliverable | Summary |
| :--- | :--- |
| [FINAL_ENTERPRISE_AUDIT.md](FINAL_ENTERPRISE_AUDIT.md) | Master 18-domain evidence-backed scorecard (`98.8 / 100` under zero-investment policy) & honest scope boundaries |
| [REQUIREMENTS_TRACEABILITY.md](REQUIREMENTS_TRACEABILITY.md) | `REQ-01` – `REQ-18` mapped to source files, test paths, commands, observed results & status taxonomy |
| [SECURITY_AUDIT.md](SECURITY_AUDIT.md) | Multi-tenancy, refresh replay defense, RBAC, headers, Bandit (`0` Med/High), `pip-audit`/`npm audit` (`0`), Gitleaks (`0`), Trivy & SBOM |
| [PERFORMANCE_BENCHMARKS.md](PERFORMANCE_BENCHMARKS.md) | Live Render `305.8 MB` RSS / `232.7 MB` cgroup RAM (`-37.1%`), `44.52 kB` JS entry, HTTP concurrency & backup/restore verification |
| [MLOPS_VERIFICATION.md](MLOPS_VERIFICATION.md) | MLflow, immutable SHA-256 artifacts, Feature Sets, HPO, Promotion Gates, Model Cards, DVC, Serving Skew, Concept Drift & Alerts |
| [GENAI_EVALUATION.md](GENAI_EVALUATION.md) | Real CI Ollama `qwen2.5:0.5b` + `all-minilm` + `pgvector` eval (`146041701282`) vs live Neon `pgvector 0.8.7` + honest safe fallback |
| [AWS_VERIFICATION.md](AWS_VERIFICATION.md) | Hardened Terraform (`1.11.2` validated) + LocalStack `3.8` S3/IAM/SSM/CloudWatch/VPC emulation (`146041701287`) |
| [KUBERNETES_VERIFICATION.md](KUBERNETES_VERIFICATION.md) | Real `kind` Kubernetes + Helm deployment, inference, pod-kill recovery, `helm upgrade` & `helm rollback` (`146041701015`) |
| [CLOUD_COST_REPORT.md](CLOUD_COST_REPORT.md) | Verified 2026 AWS Free Tier credit rules, monthly cost projections & `$1.00/mo` budget guardrails |
| [OPERATIONS_RUNBOOK.md](OPERATIONS_RUNBOOK.md) | Production deployment, cold-start recovery, backup/restore, model rollback, alert triage & secret rotation procedures |
| [PROJECT_STATUS.md](PROJECT_STATUS.md) · [IMPLEMENTATION_PLAN.md](IMPLEMENTATION_PLAN.md) · [CHANGELOG.md](CHANGELOG.md) | Full 16-phase milestone ledger, architecture overview, and release changelog |

---

## Quick Start (Local Development, Zero Paid Services)

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt

Set-Location backend
..\.venv\Scripts\python.exe -m alembic upgrade head
Set-Location ..

.\.venv\Scripts\python.exe scripts\seed_demo_data.py
.\.venv\Scripts\python.exe scripts\train_all_models.py
```

```powershell
# Terminal 1: FastAPI (http://127.0.0.1:8000 | Swagger: /docs)
Set-Location backend
..\.venv\Scripts\uvicorn.exe app.main:app --host 127.0.0.1 --port 8000

# Terminal 2: React + Vite SPA (http://localhost:5173)
Set-Location frontend
npm install
npm run dev
```

### Docker Compose & Full Observability Stack
```bash
export SECRET_KEY="replace-with-strong-32-plus-character-random-secret"
docker compose --profile mlops --profile monitoring up -d --build
# Backend :8000 | Frontend :3000 | MLflow :5000 | Prometheus :9090 | Alertmanager :9093 | Grafana :3001
```

### Kubernetes & Helm Deployment (`kind` or Managed Cluster)
```bash
helm upgrade --install predictiq infrastructure/helm/predictiq \
  --namespace predictiq --create-namespace \
  -f infrastructure/helm/predictiq/values-kind.yaml \
  --set secrets.secretKey="replace-with-strong-32-plus-character-random-secret"
```

Additional Guides: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) · [docs/AWS_DEPLOYMENT.md](docs/AWS_DEPLOYMENT.md) · [powerbi/DASHBOARD_GUIDE.md](powerbi/DASHBOARD_GUIDE.md) · [docs/DEMO_GUIDE.md](docs/DEMO_GUIDE.md) · [docs/TROUBLESHOOTING.md](docs/TROUBLESHOOTING.md) · [LICENSE](LICENSE)
