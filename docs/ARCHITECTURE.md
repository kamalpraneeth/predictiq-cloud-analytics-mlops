# PredictIQ System Architecture & Data Engineering Design

## 1. High-Level Platform Architecture

```mermaid
flowchart TB
    User["Enterprise User / Analyst / Admin"] --> UI["React + TypeScript + Vite SPA (Tailwind, Recharts, Plotly)"]
    User --> PBI["Microsoft Power BI Desktop Free (DAX, Power Query, CSV/XLSX / PostgreSQL Views)"]
    UI -->|REST JSON + JWT Bearer| API["FastAPI Backend (Pydantic v2, RBAC, Rate Limiter, Structured Logging)"]
    API --> DE["Data Engineering Layer (Pandera Validation, Idempotent ETL, Synthetic Generator)"]
    API --> BI["Analytics & SQL Warehouse Engine (Star Schema CTEs, SciPy Hypothesis Tests)"]
    API --> ML["ML & XAI Pipelines (Churn, Forecasting, RFM K-Means, Isolation Forest, SHAP)"]
    API --> MLOps["MLOps Governance (MLflow Registry & Evidently AI Drift + PSI/KS/Wasserstein)"]
    API --> AI["Grounded AI Assistant (Read-Only SQL/ML Tools + Optional Local Ollama)"]
    DE --> DB[("SQLite Dev / PostgreSQL 16 Prod (Star Schema + Metadata)")]
    BI --> DB
    MLOps --> MLDB[("MLflow SQLite/PostgreSQL Registry + Local/S3 Artifacts")]
    API --> Metrics["Prometheus /api/v1/metrics -> Grafana"]
    PBI --> DB
```

---

## 2. Dimensional Star Schema ER Model (`backend/app/models/warehouse.py`)

```mermaid
erDiagram
    dim_date ||--o{ fact_sales : "date_key (1:N)"
    dim_region ||--o{ fact_sales : "region_key (1:N)"
    dim_product ||--o{ fact_sales : "product_key (1:N)"
    dim_customer ||--o{ fact_sales : "customer_key (1:N)"
    dim_region ||--o{ dim_customer : "region_key (1:N)"

    dim_date {
        int date_key PK
        date full_date
        int year
        int quarter
        int month
        string month_name
        int week_of_year
        int day_of_week
        boolean is_weekend
        boolean is_month_end
    }
    dim_region {
        int region_key PK
        string region_name
        string market_tier
    }
    dim_product {
        int product_key PK
        string product_id
        string product_name
        string category
        float standard_unit_price
        float standard_unit_cost
    }
    dim_customer {
        int customer_key PK
        string customer_id
        int region_key FK
        string plan_tier
        string contract_type
        string rfm_segment
        string churn_risk_tier
        boolean is_synthetic
    }
    fact_sales {
        int sales_key PK
        int dataset_id FK
        string order_id
        int date_key FK
        int customer_key FK
        int product_key FK
        int region_key FK
        int quantity
        float unit_price
        float discount_pct
        float revenue
        float cost
        float profit
        string payment_method
    }
```

---

## 3. Data Engineering, Training & MLOps Lifecycle

```mermaid
flowchart LR
    Ingest["CSV / Excel / JSON Upload or Synthetic Seeder"] --> Raw["Local / S3 Raw Storage + SHA-256 Hash + Versioned Metadata"]
    Raw --> Pandera["Pandera Schema & Statistical Outlier Check"]
    Pandera --> QScore["Weighted Quality Score (Completeness 35%, Schema 25%, Uniqueness 20%, Outliers 20%)"]
    QScore --> Clean["Deduplicate + Standardize + Median Imputation + Derived Metrics"]
    Clean --> Warehouse["Idempotent Star-Schema Fact/Dimension Load"]
    Warehouse --> Train["Train / Val / Test Split + 3-Fold CV + Walk-Forward Baseline Comparison"]
    Train --> SHAP["Global & Local SHAP Explainability"]
    Train --> Registry["MLflow Tracking + Model Registry + Manual Champion Promotion / Rollback"]
    Registry --> Infer["Real-Time & Batch Inference Endpoints"]
    Infer --> Drift["Evidently AI DataDriftPreset + PSI + KS + Wasserstein + F1 Degradation"]
```

---

## 4. Security & RBAC Boundaries

- **Password Security**: `pwdlib` with Argon2id hashing (`backend/app/core/security.py`).
- **Session Tokens**: HS256 JWT tokens with explicit expiration (`ACCESS_TOKEN_EXPIRE_MINUTES`).
- **Role-Based Access Control**:
  - `admin`: Full access including user listing, system settings, manual Champion promotion, and Champion rollback.
  - `analyst`: Dataset upload/generation, ETL execution, ML training, prediction inference, and drift checks.
  - `viewer`: Read-only access to dashboards, SQL analytics, AI assistant queries, and report/Power BI downloads.
- **Data Protection**: Centralized `SensitiveDataFilter` redacts passwords, tokens, and AWS keys from structured logs (`backend/app/core/logging.py`), and `LocalStorageAdapter` enforces path-traversal containment.

---

## 5. Production Zero-Cost Cloud Deployment Topology (`Phase 9`)

```mermaid
flowchart LR
    Visitor["Enterprise User / Product Evaluator"] -->|HTTPS TLS 1.3| Render["Render Free Web Service (Single-Container Docker, 512 MB RAM, :10000)"]
    Render -->|Static SPA + API Proxy| FastAPI["FastAPI + Uvicorn (1 worker, MALLOC_ARENA_MAX=2)"]
    FastAPI -->|Pre-baked seed=42 .joblib| Disk["Ephemeral /app/pretrained_models & Deterministic CSV Cache"]
    FastAPI -->|psycopg2 + SSL Pooled| Neon[("Neon Free PostgreSQL 16 (us-east-2)")]
    PBI["Power BI Desktop (.pbix / vw_pbi_*)"] -->|Optional Direct SQL / Download| Neon
```

- **Hosting Selection & Honest Platform Trade-offs:** Hugging Face Spaces returned `402 Payment Required` when provisioning free `cpu-basic` Docker Spaces (`PRO` subscription required). Render Free (`render.yaml`, `plan: free`, `region: ohio`) provides zero-card Docker hosting (`512 MB RAM`, auto-sleeps after `15 min` idle with `~1 min` cold wake), paired with **Neon Free PostgreSQL 16** (`green-flower-48987676`, `aws-us-east-2`) so database schema, `fact_sales` warehouse rows, ML runs, and audit logs persist across container rebuilds and sleep/wake cycles.
- **Ephemeral Container Recovery & Memory Budget (`< 300 MB` Sustained):** `scripts/start_production.py` restores baked `.joblib` models on startup, reconciles Windows/Linux `artifact_path` strings cross-platform, regenerates deterministic `seed=42` CSV previews on demand (`dataset_service.py`), and synthesizes MLflow Registry summaries from persisted PostgreSQL `ml_model_runs` when ephemeral `mlflow.db` resets. Heavy libraries (`scipy`, `sklearn`, `xgboost`, `pandera`, `reportlab`) load lazily on demand, linear SHAP drivers use exact NumPy Shapley calculation without `numba`/`llvmlite`, Power BI Excel exports stream via column-projected queries + `openpyxl(write_only=True)`, and `/api/v1/system/health` exposes Linux cgroup memory telemetry (`174.5 MB` idle -> `271.9 MB` sustained / `297.6 MB` peak against `512.0 MB` container cap).
