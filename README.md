# PredictIQ – Enterprise Predictive Analytics & Cloud Intelligence Platform

[![PredictIQ CI/CD](https://github.com/kamalpraneeth/predictiq-cloud-analytics-mlops/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/kamalpraneeth/predictiq-cloud-analytics-mlops/actions/workflows/ci.yml)
[![Enterprise Verification](https://github.com/kamalpraneeth/predictiq-cloud-analytics-mlops/actions/workflows/enterprise-verification.yml/badge.svg?branch=main)](https://github.com/kamalpraneeth/predictiq-cloud-analytics-mlops/actions/workflows/enterprise-verification.yml)
![Version](https://img.shields.io/badge/Release-v2.0.0-0EA5E9)
![Python](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-0.165.1-009688?logo=fastapi&logoColor=white)
![React](https://img.shields.io/badge/React-18.3-61DAFB?logo=react&logoColor=111827)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-16%20%2B%20pgvector-4169E1?logo=postgresql&logoColor=white)
![Kubernetes](https://img.shields.io/badge/Kubernetes-Helm%20%2B%20kind-326CE5?logo=kubernetes&logoColor=white)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

**Product:** PredictIQ – Enterprise Predictive Analytics & Cloud Intelligence Platform  
**Description:** Transform business data into actionable intelligence through predictive analytics, machine learning, business intelligence and AI-powered insights.  
**Repository:** [`kamalpraneeth/predictiq-cloud-analytics-mlops`](https://github.com/kamalpraneeth/predictiq-cloud-analytics-mlops)

PredictIQ (`v2.0.0`) is an end-to-end enterprise predictive analytics, data engineering, advanced MLOps, **live Generative AI (`Groq` `openai/gpt-oss-120b` + `pgvector 0.8.7`)**, **live-verified AWS cloud architecture (`39` Terraform resources across `10` real AWS services)**, and Business Intelligence platform permanently live at **[https://predictiq-cloud-analytics.onrender.com](https://predictiq-cloud-analytics.onrender.com)** (`$0/month` Render Free `Python 3.12` hardened Docker Web Service + Neon Free PostgreSQL 16 with least-privilege `predictiq_app` / `predictiq_mlflow` roles + private Neon Object Storage `predictiq-storage` + Groq Free Tier LLM) featuring one-click **Interactive Product Demo** access, while also verified live on **real AWS (`EC2`, `RDS PG 16.11` + `pgvector 0.8.0`, `S3`, `ECR`, `Lambda`, `VPC`, `IAM`, `SSM`, `CloudWatch`, `Budgets`)** *(ephemeral verification stack destroyed cleanly post-verification)*, real Kubernetes (`kind` + Calico CNI + `metrics-server` + live HPA) + Helm deployments, LocalStack CI emulation, real Ollama LLM + `pgvector` RAG pipelines, and compiled Microsoft Power BI Desktop reports.

### Live Production Deployment (`$0/month`, Zero Credit Card)
- **Public App URL:** https://predictiq-cloud-analytics.onrender.com
- **API & Interactive Swagger Docs (`90` Operations / `83` Paths):** https://predictiq-cloud-analytics.onrender.com/docs
- **Health, Liveness, Readiness & Startup Probes:** `/api/v1/health` · `/api/v1/health/live` · `/api/v1/health/ready` · `/api/v1/health/startup`
- **Interactive Product Demo Access:** Click **Explore Demo** on `/login` (`demo@predictiq.ai`, read-only `viewer` role; development demo buttons and public self-registration remain disabled in production via `ENABLE_DEMO_ACCOUNTS=false` and `ALLOW_PUBLIC_REGISTRATION=false`, mutations return `403 Forbidden`, and public demo AI requests are rate-limited to `8/min` per IP + `40/hr` global cap to protect Groq free-tier quotas).
- **Live Cloud Infrastructure:** Single-container Trivy **`0 CRITICAL / 0 HIGH`** Docker Web Service on **Render Free (`512 MB RAM`, post-cutover sustained `351.8 MB` RSS / `269.8 MB` cgroup RAM; live Groq workload `180.6 MB` RSS / `143.8 MB` cgroup, sleeps after 15m idle)** backed by persistent **Neon Free PostgreSQL 16** (least-privilege `predictiq_app` + isolated `predictiq_mlflow` with `SQLSTATE 42501` cross-DB isolation, `pgvector 0.8.7`), private **Neon Object Storage** (`predictiq-storage`), and **Groq Free Tier** (`openai/gpt-oss-120b`, `is_real_llm=true`).

---

## Live Cloud Production Captures (`v2.0.0` on Render Free + Neon PostgreSQL 16 + `pgvector`)

![Deployed Executive Overview](docs/screenshots/deployed_02_executive_overview.png)

| Production Login & Interactive Product Demo | Sales Analytics (PostgreSQL Star Schema SQL) |
| :---: | :---: |
| ![Deployed Login Portal](docs/screenshots/deployed_01_login_public_demo.png) | ![Deployed Sales Analytics](docs/screenshots/deployed_04_sales_analytics.png) |

| Customer Analytics & Statistical EDA (Mann-Whitney U & Cohorts) | Churn Prediction & Real-Time SHAP |
| :---: | :---: |
| ![Deployed Customer Analytics](docs/screenshots/deployed_04b_customer_analytics.png) | ![Deployed Churn & SHAP](docs/screenshots/deployed_05_churn_prediction.png) |

| Sales Forecasting (Approximate 95% CI) | Model Registry (4 Live MLflow `@champion` Models) |
| :---: | :---: |
| ![Deployed Sales Forecasting](docs/screenshots/deployed_06_sales_forecasting.png) | ![Deployed Model Registry](docs/screenshots/deployed_09_model_registry.png) |

| GenAI RAG & Read-Only NL2SQL Assistant (`Groq` + `pgvector`) | Microsoft Power BI & Enterprise Reports |
| :---: | :---: |
| ![Deployed AI Business Assistant](docs/screenshots/deployed_11_ai_assistant.png) | ![Deployed Power BI Reports](docs/screenshots/deployed_12_reports_powerbi.png) |

| Model Monitoring & Evidently Drift Audit | Data Management & Synthetic Isolation |
| :---: | :---: |
| ![Deployed Model Monitoring](docs/screenshots/deployed_10_model_monitoring.png) | ![Deployed Data Management](docs/screenshots/deployed_03_data_management.png) |

| Customer Segmentation (RFM K-Means) | Anomaly Detection (Isolation Forest) |
| :---: | :---: |
| ![Deployed RFM Segmentation](docs/screenshots/deployed_07_segmentation.png) | ![Deployed Anomaly Detection](docs/screenshots/deployed_08_anomaly_detection.png) |

| Light Theme Executive Overview | Mobile Responsive Executive View |
| :---: | :---: |
| ![Deployed Light Theme Overview](docs/screenshots/deployed_13_executive_toggled_theme.png) | ![Deployed Mobile Executive](docs/screenshots/deployed_14_mobile_executive.png) |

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
| **Complete Advanced MLOps** | **Live persistent Neon PostgreSQL 16 `mlflow` (`71` tables) + Neon Object Storage (`s3://predictiq-storage/mlartifacts`)** verified end-to-end with live Render `/models/registry` readback, cold-cache SHA-256 reload, tenant `403` S3 prefix authorization, tamper block (`409`), `FeatureSetVersion` registry, automated promotion gates (`422`) & 1-click rollback lineage, Model Cards (`v1.0`), DVC 3-stage pipeline, weekly CI training, serving-skew checks (`InferenceLog`), Evidently data drift + ground-truth Concept Drift + `ModelAlert` lifecycle |
| **Genuine GenAI & `pgvector` RAG** | Configurable LLM abstraction (`OllamaProvider` + `OpenAICompatibleProvider` with live `/models` discovery + 384-d `LocalSemanticEmbedder`), native **Neon PostgreSQL 16 `pgvector 0.8.7`** (`<=>`), tenant-isolated retrieval, `[DOC-n:Cn]` citations, read-only NL-to-SQL (`SET TRANSACTION READ ONLY`), outbound PII/secret redaction, prompt-injection firewall, numerical grounding eval, token/latency telemetry, and strict public demo `429` rate limiting. **Verified LIVE on Render with Groq `openai/gpt-oss-120b` (`is_real_llm=true`, `5/5` business domains, `14/14` exact DB matches, `0.9778` grounded score, graceful `429`/timeout/`503` fallback)** AND in CI with real Ollama + `pgvector` |
| **Microsoft Power BI Module** | Compiled & Desktop-verified `.pbix` (`543,970` bytes, `284` entries) + editable `.pbip` project (`11`-table TMDL Semantic Model, `8` relationships, `62` DAX measures, `5`-page `1920 × 1080` report + Tooltip + `pods` Customer Drill-Through + Reset Bookmarks, `PredictIQ_Enterprise_Theme.json`, PostgreSQL `vw_pbi_*` views, `5` genuine Desktop captures) |
| **Cloud, Kubernetes & DevOps Observability** | **Real AWS Free Plan Deployment Verified Live (Phase 18, `₹0` spend):** `39` Terraform `1.11.2` resources (`0 CRITICAL` Trivy IaC) provisioned & verified across **10 real AWS services** (`EC2 t3.micro` IMDSv2, private `RDS PG 16.11` + `pgvector 0.8.0`, `S3` TLS-only AES256 `63` objects / `45` MLflow artifacts via IMDSv2, `ECR` immutable `v2.0.0-p18` push+pull, `Lambda` Python 3.12 SHA-256 dataset audit, `VPC` 0 NAT GW / SSH closed, least-privilege `IAM` + Paid-Plan Deny guardrails, zero-SSH `SSM`, `CloudWatch` logs/metrics/3 alarms, `Budgets $10/mo`), verified live (`11/11` AWS checks, `32/32` load, `16/16` Playwright E2E `0` errors), and cleanly destroyed (`39 destroyed`, `0` orphans) with LocalStack `3.8` retained for CI; hardened **Helm Chart** (`0 CRIT/0 HIGH`) verified on real **`kind` + Calico `v3.29.1` (`NETPOL_DENY_ENFORCED`) + `metrics-server` + real HPA `2->4->2`** + `helm upgrade`/`rollback`; 7-service Docker Compose, Prometheus/Alertmanager/Grafana, W3C `traceparent`, Gitleaks (`0`), Trivy production image **`0 CRITICAL, 0 HIGH`**, and Anchore SPDX SBOM |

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
| [FINAL_ENTERPRISE_AUDIT.md](FINAL_ENTERPRISE_AUDIT.md) | Master 18-domain evidence-backed scorecard (**`99.7 / 100`** under strict `₹0` policy — `16/18` domains at `100/100`) & honest scope boundaries |
| [REQUIREMENTS_TRACEABILITY.md](REQUIREMENTS_TRACEABILITY.md) | `REQ-01` – `REQ-18` mapped to source files, test paths, commands, observed Phase 18 live results & status taxonomy |
| [SECURITY_AUDIT.md](SECURITY_AUDIT.md) | Real AWS least-privilege IAM + Paid-Plan Deny guardrails, zero-root-key `aws login`, IMDSv2, least-privilege Neon DB roles, Trivy image **`0 CRIT / 0 HIGH`**, Trivy IaC `0 CRIT`, Bandit/audits/Gitleaks (`0`) & SBOM |
| [PERFORMANCE_BENCHMARKS.md](PERFORMANCE_BENCHMARKS.md) | Synchronized `/proc`+cgroup v2 accounting, live Render `351.8 MB` RSS / `269.8 MB` cgroup (`180.6 MB` Groq), live AWS EC2 `32/32` load `313.4 MB` RSS, HTTP concurrency & backup/restore |
| [MLOPS_VERIFICATION.md](MLOPS_VERIFICATION.md) | Live Neon Postgres `mlflow` + Neon S3 `predictiq-storage` & Real AWS RDS `mlflow` + S3 (`45` MLflow artifacts via IMDSv2), SHA-256 integrity, HPO, Promotion Gates, Model Cards, DVC, Concept Drift & Alerts |
| [GENAI_EVALUATION.md](GENAI_EVALUATION.md) | **Live Render Groq `openai/gpt-oss-120b` (`is_real_llm=true`, `5/5` domains, `14/14` DB matches, `0.9778` grounded)** + Neon `pgvector 0.8.7` + Real AWS RDS `pgvector 0.8.0` + CI Ollama eval |
| [AWS_VERIFICATION.md](AWS_VERIFICATION.md) | **Phase 18 Real AWS Live Verification (`11/11` checks, `39` Terraform resources across `10` services, `16/16` Playwright E2E, `39 destroyed` / `0` orphans)** + LocalStack `3.8` CI emulation |
| [KUBERNETES_VERIFICATION.md](KUBERNETES_VERIFICATION.md) | Real `kind` + **Calico `v3.29.1` (`NETPOL_DENY_ENFORCED`) + `metrics-server` + real HPA `2->4->2`** + non-root `readOnlyRootFilesystem: true` + `helm upgrade`/`rollback` |
| [CLOUD_COST_REPORT.md](CLOUD_COST_REPORT.md) | Observed AWS Free Plan credit audit (`$99.999975 -> $179.999975`, `₹0` spent, est. `~$0.05–$0.08` delayed settlement), resource-level cost model & `$10.00/mo` Budgets guardrail |
| [OPERATIONS_RUNBOOK.md](OPERATIONS_RUNBOOK.md) · [docs/AWS_DEPLOYMENT.md](docs/AWS_DEPLOYMENT.md) | Production deployment, real AWS `aws login`/Terraform/`destroy` cleanup runbook, cold-start recovery, backup/restore, model rollback & secret rotation |
| [PROJECT_STATUS.md](PROJECT_STATUS.md) · [IMPLEMENTATION_PLAN.md](IMPLEMENTATION_PLAN.md) · [CHANGELOG.md](CHANGELOG.md) | Full 18-phase milestone ledger, architecture overview, and release changelog |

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
