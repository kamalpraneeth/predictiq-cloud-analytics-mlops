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

## 5. Permanent Zero-Cost Production Cloud Topology (`Render + Neon + Groq`)

```mermaid
flowchart LR
    Visitor["Enterprise User / Evaluator"] -->|HTTPS TLS 1.3| Render["Render Free Web Service (Python 3.12.16 Docker, Trivy 0 CRIT/0 HIGH, 512 MB RAM)"]
    Render -->|SPA + FastAPI| FastAPI["FastAPI + Uvicorn (1 worker, MALLOC_ARENA_MAX=2)"]
    FastAPI -->|predictiq_app SSL Pooled| NeonDB[("Neon Free PostgreSQL 16 + pgvector 0.8.7 (predictiq)")]
    FastAPI -->|predictiq_mlflow SSL| NeonML[("Neon Free PostgreSQL 16 (mlflow)")]
    FastAPI -->|S3v4 TLS| NeonS3[("Private Neon Object Storage (predictiq-storage)")]
    FastAPI -->|Sanitized RAG Context| Groq["Groq Free Tier LLM (openai/gpt-oss-120b)"]
    PBI["Microsoft Power BI Desktop (.pbix / vw_pbi_*)"] -->|Direct SQL / Export| NeonDB
```

- **Permanent `$0.00/month` Live Production:** Hosted at `https://predictiq-cloud-analytics.onrender.com` (`render.yaml`, `plan: free`, `ohio`, `512 MB RAM`, Trivy `CLEAN: 0 CRITICAL, 0 HIGH`) backed by least-privilege **Neon Free PostgreSQL 16** roles (`predictiq_app` on `predictiq`, `predictiq_mlflow` on `mlflow`, bidirectional `SQLSTATE 42501` cross-database isolation, `DIRECT_URL` owner removed from runtime), private **Neon Object Storage** (`predictiq-storage`), and **Groq Free Tier** (`openai/gpt-oss-120b`, `is_real_llm=true`, domain-scoped context, outbound PII redaction, and `8/min` per-IP + `40/hr` global demo rate limiting).

---

## 6. Real AWS Cloud Deployment Architecture (Phase 18 — Terraform + AWS Free Plan)

```mermaid
flowchart TB
    Admin["Operator / Verification Host (/32 CIDR)"] -->|aws login + Least-Privilege AssumeRole| TF["Terraform 1.11.2 (39 AWS Resources, Explicit Paid-Plan Deny Guardrails)"]
    Admin -->|HTTP / HTTPS Restricted /32| IGW["Internet Gateway (Zero NAT Gateway)"]
    Admin -->|TLS Zero-SSH| SSM["AWS Systems Manager (Parameter Store + Run Command / Session Manager)"]

    subgraph VPC["Amazon VPC 10.42.0.0/16 (us-east-1)"]
        subgraph PubSub["Public Subnet 10.42.1.0/24 (map_public_ip_on_launch=false)"]
            EC2["Amazon EC2 t3.micro (Ubuntu 24.04 LTS, IMDSv2 Required, 20 GB Encrypted gp3, PredictIQ Container)"]
        end
        subgraph PrivSub["Private Subnets 10.42.10.0/24 & 10.42.11.0/24 (2 AZs)"]
            RDS[("Amazon RDS PostgreSQL 16.11 + pgvector (db.t3.micro Single-AZ, Encrypted gp3, publicly_accessible=false)")]
        end
    end

    IGW --> EC2
    SSM -.->|AmazonSSMManagedInstanceCore| EC2
    EC2 -->|TCP 5432 app_sg -> rds_sg ONLY| RDS
    EC2 -->|IMDSv2 IAM Role: Push & Pull| ECR["Amazon ECR (Immutable Tags, Scan-on-Push, AES256, Max-2 Lifecycle)"]
    EC2 -->|IMDSv2 IAM Role: Datasets & MLflow| S3[("Amazon S3 Private Bucket (AES256, Versioning, PublicAccessBlock, TLS-Only Policy)")]
    Lambda["AWS Lambda Python 3.12 (Dataset SHA-256 & Quality Audit, X-Ray Active)"] -->|Scoped datasets/* Read & audit-reports/* Write| S3
    EC2 -->|Structured App Logs & Custom Metrics| CW["Amazon CloudWatch (14d Log Groups, Custom Metrics, 3 Alarms)"]
    Lambda -->|Audit Logs & PredictIQ/Serverless Metrics| CW
    Budgets["AWS Budgets ($10.00/mo Guardrail — 80% Actual / 100% Forecasted)"] -.-> VPC
```

- **Zero-Cost Cloud Governance:** Provisioned via least-privilege IAM role `predictiq-phase18-deployer-role` (explicitly denying `freetier:UpgradeAccountPlan`, `organizations:*`, `controltower:*`, `aws-marketplace:*`, `ec2:CreateNatGateway`, `elasticloadbalancing:*`, `eks:*`, and oversized EC2/RDS classes), tagged uniformly with `Project`, `Owner`, `Purpose`, and `ExpirationDate = 2027-01-15`, verified live end-to-end, and destroyed cleanly via reproducible `terraform destroy` (`docs/AWS_DEPLOYMENT.md`).
