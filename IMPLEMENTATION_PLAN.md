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

### 2. Seven-Phase Verification Summary
1. **Phase 1 – Foundation:** FastAPI, Pydantic v2, SQLAlchemy 2.0, Alembic (`2f51dff76676`), `pwdlib` Argon2id, HS256 JWT, RBAC (`admin`, `analyst`, `viewer`), auth rate limiting, `SensitiveDataFilter` logging, React/Vite/Tailwind TypeScript shell.
2. **Phase 2 – Data Engineering, BI & Power BI:** Reproducible synthetic datasets + CSV/XLSX/JSON/REST ingestion, Pandera validation, idempotent incremental ETL (`fact_sales`, dimensions), SQL CTE/window warehouse analytics, SciPy EDA, Power BI SQL views / M / DAX / CSV & Excel exports (`powerbi/`).
3. **Phase 3 – Machine Learning & XAI:** Leakage-free Churn (Public IBM Telco `val=0.8512`, `test=0.8391`; Synth `val=0.7550`, `test=0.7627`), 5-model Sales Forecasting (Public UCI Retail `val=425.58`; Synth `val=11019.58`), RFM K-Means (UCI `0.3126` / Synth `0.2993`), Isolation Forest + WDBC external benchmark (`ROC-AUC=0.9318`), and cached SHAP explainers.
4. **Phase 4 – MLOps & Monitoring:** Database-backed MLflow `3.18.0` Model Registry, validation-based non-auto-promotion policy + Admin rollback lineage, Evidently `DataDriftPreset` + PSI + KS + Wasserstein + F1 drop checks.
5. **Phase 5 – Grounded AI Assistant & Reporting:** Parameterized read-only SQL/ML assistant supporting optional Ollama + deterministic fallback with unsupported-domain/injection guards, ReportLab PDF / Excel / CSV / JSON exports, System Health & Settings UI.
6. **Phase 6 – Cloud, DevOps & Observability:** Dockerfiles, 6-service Docker Compose (`postgres`, `backend`, `frontend`, `mlflow`, `prometheus`, `grafana`) verified live with restart persistence & PostgreSQL Power BI views, GitHub Actions CI, Terraform AWS IaC (`validate` passed), Boto3 S3 adapter (`moto`-tested), Kubernetes YAML manifests, Prometheus telemetry & Grafana dashboard JSON.
7. **Phase 7 – Verification & Documentation:** `pytest-cov` (`23/23` passed, `87%` coverage), API concurrency optimization & live `uvicorn` before/after benchmarks (`c=20` `/analytics/executive` `RPS 1.59 -> 299.79`, `p95 18.35s -> 86.24ms`), Vitest (`5/5` passed), Playwright Chromium E2E across all `16` pages + forms/downloads/assistant checks (`13` screenshots captured, `0` errors), Ruff/Bandit/`pip-audit` (`0` CVEs)/`npm audit --omit=dev` (`0` prod vulns), `README.md`, `REQUIREMENTS_TRACEABILITY.md`, `docs/*`, `CHANGELOG.md`, and `PROJECT_STATUS.md`.
8. **Phase 8 – Native Power BI Project (`.pbip`), TMDL & 5-Page Report:** Built `powerbi/PredictIQ_Enterprise_Analytics.pbip` (TMDL Semantic Model with `11` tables, `8` relationships, `dim_date` Time/Date Table, `59` DAX measures; `5`-page `1920 × 1080` PBIR-Legacy report matching the Navy/Blue/Teal design system + Report Page Tooltip + Customer Drill-Through + per-page Reset Bookmarks; reusable theme JSON `PredictIQ_Enterprise_Theme.json`; `fact_ml_models.csv`; `scripts/build_powerbi_project.py`), validated with `Microsoft.PowerBI.Tabular.dll` (`ContainsErrors=False`), `tests/test_powerbi_project.py`, and `20/20` FastAPI/SQL metric reconciliation checks, with exact manual Power BI Desktop steps for final `.pbix` save & screenshot capture in `powerbi/DASHBOARD_GUIDE.md`.
