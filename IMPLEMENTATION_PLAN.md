# PredictIQ – Enterprise Predictive Analytics & Cloud Intelligence Platform
## Architecture & Completed Implementation Plan

**Developer:** Batchu Kamal Praneeth  
**Repository:** `predictiq-cloud-analytics-mlops`

### 1. System Architecture
```
Data Sources (CSV / Excel / JSON / REST / Synthetic Seeder / Optional Public)
   │
   ▼
Data Ingestion & Schema Validation (Pandera + SHA-256 + Weighted Quality Score)
   │
   ▼
Idempotent ETL & Feature Engineering (APScheduler + Versioning + Lineage)
   │
   ▼
Relational & Star-Schema Data Warehouse (SQLite Local WAL / PostgreSQL 16 RDS)
   │  ├── dim_date, dim_region, dim_product, dim_customer, fact_sales
   │  └── vw_pbi_* SQL Views + CSV/Excel Star Schema Bundles for Power BI
   ▼
Machine Learning & Explainable AI (Scikit-learn, XGBoost, SHAP)
   │  ├── Churn Prediction (LogisticRegression, RandomForest, XGBoost + ROC/PR/SHAP)
   │  ├── Sales Forecasting (SeasonalNaive, MovingAverage, Ridge, RF, XGBoost + Walk-Forward)
   │  ├── Customer Segmentation (RFM + log1p + K-Means + Silhouette/Elbow)
   │  └── Anomaly Detection (Isolation Forest + Z-score Deviation Explanations)
   ▼
MLOps & Monitoring (MLflow DB Registry + Champion Promotion/Rollback + Evidently PSI/KS/Wasserstein)
   │
   ▼
FastAPI Prediction & BI APIs (47 OpenAPI Endpoints) + Grounded AI Assistant + PDF/Office Exports
   │
   ▼
React 18 + TypeScript + Tailwind + Recharts + Plotly Enterprise UI (16 Responsive Dark/Light Pages)
   │
   ▼
Infrastructure & Observability (Docker Compose, GitHub Actions, AWS Terraform/S3/EC2/RDS, K8s, Prometheus/Grafana)
```

### 2. Nine-Phase Verification Summary
1. **Phase 1 – Foundation:** FastAPI, Pydantic v2, SQLAlchemy 2.0, Alembic (`2f51dff76676`), `pwdlib` Argon2id, HS256 JWT, RBAC (`admin`, `analyst`, `viewer`), auth rate limiting, `SensitiveDataFilter` logging, React/Vite/Tailwind TypeScript shell.
2. **Phase 2 – Data Engineering, BI & Power BI:** Reproducible synthetic datasets + CSV/XLSX/JSON/REST ingestion, Pandera validation, idempotent incremental ETL (`fact_sales`, dimensions), SQL CTE/window warehouse analytics, SciPy EDA, Power BI SQL views / M / DAX / CSV & Excel exports (`powerbi/`).
3. **Phase 3 – Machine Learning & XAI:** Leakage-free Churn (Public IBM Telco `val=0.8512`, `test=0.8391`; Synth `val=0.7550`, `test=0.7627`), 5-model Sales Forecasting (Public UCI Retail `val=425.58`; Synth `val=11019.58`), RFM K-Means (UCI `0.3126` / Synth `0.2993`), Isolation Forest + WDBC external benchmark (`ROC-AUC=0.9318`), and cached SHAP explainers.
4. **Phase 4 – MLOps & Monitoring:** Database-backed MLflow `3.18.0` Model Registry, validation-based non-auto-promotion policy + Admin rollback lineage, Evidently `DataDriftPreset` + PSI + KS + Wasserstein + F1 drop checks.
5. **Phase 5 – Grounded AI Assistant & Reporting:** Parameterized read-only SQL/ML assistant supporting optional Ollama + deterministic fallback with unsupported-domain/injection guards, ReportLab PDF / Excel / CSV / JSON exports, System Health & Settings UI.
6. **Phase 6 – Cloud, DevOps & Observability:** Dockerfiles, 6-service Docker Compose (`postgres`, `backend`, `frontend`, `mlflow`, `prometheus`, `grafana`) verified live with restart persistence & PostgreSQL Power BI views, GitHub Actions CI, Terraform AWS IaC (`validate` passed), Boto3 S3 adapter (`moto`-tested), Kubernetes YAML manifests, Prometheus telemetry & Grafana dashboard JSON.
7. **Phase 7 – Verification & Documentation:** `pytest-cov` (`23/23` passed, `87%` coverage), API concurrency optimization & live `uvicorn` before/after benchmarks (`c=20` `/analytics/executive` `RPS 1.59 -> 299.79`, `p95 18.35s -> 86.24ms`), Vitest (`5/5` passed), Playwright Chromium E2E across all `16` pages + forms/downloads/assistant checks (`13` screenshots captured, `0` errors), Ruff/Bandit/`pip-audit` (`0` CVEs)/`npm audit --omit=dev` (`0` prod vulns), `README.md`, `REQUIREMENTS_TRACEABILITY.md`, `docs/*`, `CHANGELOG.md`, and `PROJECT_STATUS.md`.
8. **Phase 8 – Microsoft Power BI Desktop Verification, `.pbix` & Analytics Alignment:** Built `powerbi/PredictIQ_Enterprise_Analytics.pbip` (TMDL Semantic Model with `11` tables, `8` relationships, `dim_date` Time/Date Table, `62` DAX measures; `5`-page `1920 × 1080` PBIR report + Report Tooltip + `pods`-bound `Customer Drill-Through` + Reset Bookmarks; reusable `PredictIQ_Enterprise_Theme.json`), aligned completed-calendar-month MoM/YoY (`+4.81%` / `+44.96%`) & MTD (`$80.30K`) growth plus active (`100.00%`) vs registered (`21.67%`) repeat buyer rates across FastAPI/SQL/Power BI, saved genuine `powerbi/PredictIQ_Enterprise_Analytics.pbix` from Microsoft Power BI Desktop (`2.160.1151.0`), refreshed all `11` tables live against `msmdsrv` ADOMD DAX, captured all `5` genuine screenshots (`powerbi/screenshots/01`..`05`), and verified fresh-clone `ExportFolderPath` reproducibility + `21/21` reconciliation checks.
9. **Phase 9 – Live Cloud Deployment, Memory Optimization & Production Hardening (`$0/month`):** Evaluated free cloud platforms (verifying Hugging Face's `402 PRO required` restriction on Docker Spaces and selecting zero-card **Render Free `512 MB` Docker** + **Neon Free PostgreSQL 16** in `aws-us-east-2`); added production single-container `Dockerfile` + `render.yaml` + `scripts/start_production.py` + `scripts/verify_container_smoke.py`; implemented `REPORTING_CUTOFF_DATE` growth boundaries, empirical 1-step holdout interval calibration + `Approximate 95% CI` labels, Read-Only **Interactive Product Demo (`Explore Demo`)**, PostgreSQL-safe `ROUND(CAST(... AS NUMERIC), 2)` star-schema SQL, cross-OS model artifact & ephemeral disk recovery, memory optimizations (deferring SciPy/Sklearn/Pandera/ReportLab imports, exact NumPy linear SHAP, bounded caches, and streaming `write_only=True` Power BI Excel generation with Linux cgroup telemetry) cutting live container RAM from `474.0–485.9 MB` RSS down to `180.1 MB` RSS (`174.5 MB` container cgroup) idle and plateauing at `292.7 MB` RSS (`271.9 MB` container RAM, `297.6 MB` peak / `512 MB` limit) across sustained mixed load, closed production public self-registration (`ALLOW_PUBLIC_REGISTRATION=false`), synthetic-only dataset isolation for demo/viewer sessions, GitHub Actions `--no-cache` `--memory=512m` `--max-rss-mb 400` verification (`47556358563`), `33/33` Pytest, and live HTTPS Playwright E2E (`16/16` routes, `14` captures) at **`https://predictiq-cloud-analytics.onrender.com`**.
