# PredictIQ User-Owned Dataset Analysis Guide

This guide documents the supported upload formats, canonical schemas, column aliases, validation and ETL pipeline behavior, tenant isolation guarantees, supported machine learning workflows, report exports, and current limitations for user-owned datasets in **PredictIQ**.

---

## 1. Supported Upload Formats & Security Controls

| Format | Extensions | Parser & Notes |
| :--- | :--- | :--- |
| **CSV** | `.csv` | UTF-8 text; parsed via `pandas.read_csv`. Binary NUL bytes and non-UTF-8 encodings are rejected (`422`). |
| **Excel** | `.xlsx`, `.xls` | OOXML ZIP (`PK\x03\x04`) and OLE2 (`\xd0\xcf\x11\xe0`) magic-byte verified; parsed via `openpyxl`. Native Excel date cells (`datetime64`) are supported directly. |
| **JSON** | `.json` | UTF-8 JSON array of row objects (`[{...}, ...]`), or object wrapper containing a `"records"` or `"data"` list. |
| **REST Feed** | `POST /api/v1/datasets/ingest-rest` | Public HTTP/HTTPS JSON or CSV endpoint with DNS SSRF private-IP blocking. |

**Upload Safety & Versioning:**
- Maximum upload size: **25 MB** (configurable via `MAX_UPLOAD_MB`).
- Disallowed extensions and executable/script magic prefixes (`MZ`, `\x7fELF`, `#!`, `<?php`, `<script`) return **`422 Unprocessable Entity`**.
- Every uploaded file receives a **SHA-256 content hash**, tenant-prefixed storage path (`org_<id>/raw/...` and `org_<id>/processed/...`), and organization-scoped dataset versioning (`v1`, `v2`, ...) with `parent_dataset_id` lineage.
- Uploads require authenticated `admin` or `analyst` roles; the public read-only demo (`demo@predictiq.ai`) and `viewer` accounts receive **`403 Forbidden`** on all upload, ETL, training, and deletion mutations.

---

## 2. Supported Domain Schemas & Column Aliases

Headers are automatically normalized to lowercase `snake_case` and string values are whitespace-trimmed during validation and ETL.

### A. Retail Sales (`dataset_type="retail_transactions"`)
Feeds **Executive Dashboard**, **Sales Analytics**, **Customer Analytics**, **Star Schema SQL Reports**, **Sales Forecasting**, **RFM Customer Segmentation**, **AI Assistant / NL2SQL**, and **Power BI / Report Exports**.

| Column | Required | Aliases | Type / Constraint | Notes |
| :--- | :---: | :--- | :--- | :--- |
| `order_id` | Yes | `transaction_id` | Non-null string/int | Deduplicated per upload; namespaced internally per organization & dataset so organizations never collide on shared IDs (e.g., `ORD-1001`). |
| `order_date` | Yes | — | Parseable date or Excel date | Rows with unparseable dates are dropped during ETL. |
| `customer_id` | Yes | — | Non-null string/int | Namespaced internally per organization; stripped to original ID on read/export. |
| `product` | Yes | `product_name` | Non-null string | Populates `dim_product.product_name`. |
| `revenue` | Yes* | — | Numeric `>= 0` | *Auto-computed as `quantity * unit_price * (1 - discount_pct / 100)` when absent if `quantity` and `unit_price` are provided. |
| `quantity` | Recommended | — | Numeric `>= 0` (default `1`) | Used for unit counts and gross amount engineering. |
| `unit_price` | Recommended | — | Numeric `>= 0` (default `revenue`) | Used for standard unit price and gross amount. |
| `product_id` | Optional | — | String | Deterministic hash ID generated from `product` if omitted. |
| `category` | Optional | — | String (default `"General"`) | Category breakdowns and margin charts. |
| `region` | Optional | — | String (default `"Global"`) | Regional breakdowns and filter dropdowns. |
| `discount_pct` | Optional | `discount` | Numeric `>= 0` (default `0.0`) | Percentage (`0–100`). |
| `cost` | Optional | — | Numeric `>= 0` | Never fabricated if omitted. |
| `profit` | Optional | — | Numeric | Auto-computed as `revenue - cost` **only** when both `revenue` and `cost` exist; left `null` ("Unavailable") when `cost` is absent. |
| `payment_method` | Optional | — | String (default `"Invoice"`) | Payment method mix chart. |

### B. Customer Churn (`dataset_type="customer_churn"`)
Feeds **Executive & Customer Churn KPIs**, **Statistical EDA (Mann-Whitney U / Pearson)**, **Churn Prediction Training (LogReg / RandomForest / XGBoost + SHAP)**, **Single/Batch Inference**, **Evidently Drift Monitoring**, and **Churn Risk Exports**.

| Column | Required | Type / Constraint | Notes |
| :--- | :---: | :--- | :--- |
| `customer_id` | Yes | Non-null string/int | Deduplicated per upload; isolated per organization. |
| `tenure_months` | Yes | Numeric `>= 0` | Customer tenure in months. |
| `monthly_charges` | Yes | Numeric `>= 0` | Monthly recurring charge (MRR). |
| `churned` | Yes | Binary `0`/`1` (also accepts `Yes`/`No`, `True`/`False`) | Target label for supervised training (both classes `0` and `1` must be present to train). |
| `region` | Optional | String (default `"Global"`) | Regional churn breakdowns. |
| `plan_tier` | Optional | String (default `"Growth"`) | Subscription tier churn breakdown. |
| `contract_type` | Optional | String (default `"Month-to-Month"`) | Contract risk segmentation. |
| `payment_method` | Optional | String (default `"Electronic Check"`) | Categorical feature. |
| `total_charges` | Optional | Numeric (default `monthly_charges * tenure_months`) | Used for `avg_monthly_spend`. |
| `support_tickets` | Optional | Integer (default `0`) | Used for `tickets_per_year`. |
| `login_frequency_30d` | Optional | Integer (default `10`) | Used for `engagement_health_index`. |
| `payment_delay_days` | Optional | Integer (default `0`) | Used for `engagement_health_index`. |
| `auto_pay` | Optional | Boolean (`True`/`False`, `Yes`/`No`, `1`/`0`, default `True`) | Parsed explicitly from strings so `"False"` is never coerced to `True`. |

### C. Transaction Anomaly Telemetry (`dataset_type="anomaly_transactions"`)
Feeds **Isolation Forest Anomaly Detection**, **Anomaly Transactions Feed**, **Evidently Drift Monitoring**, **AI Assistant**, and **Anomaly Exports**.

| Column | Required | Type / Constraint | Notes |
| :--- | :---: | :--- | :--- |
| `transaction_id` | Yes | Non-null string/int | Deduplicated per upload; isolated per organization & dataset. |
| `amount` | Yes | Numeric `>= 0` | Primary transaction magnitude. |
| `quantity` | Yes | Integer `>= 0` | Units per transaction. |
| `timestamp` | Optional | ISO-8601 timestamp (default UTC now) | Used to derive `hour_of_day` if omitted. |
| `customer_id` | Optional | String (default `"CUST-0000"`) | Associated customer reference. |
| `category` | Optional | String (default `"General"`) | Transaction category. |
| `region` | Optional | String (default `"Global"`) | Transaction geography. |
| `hour_of_day` | Optional | Integer `0–23` | Used for `is_night_transaction`. |
| `velocity_24h` | Optional | Integer (default `1`) | 24-hour transaction velocity. |
| `distance_from_home_km` | Optional | Float (default `0.0`) | Geographic deviation distance. |
| `ground_truth_anomaly` | Optional | Binary `0`/`1` | Optional benchmark label (not required for unsupervised training). |

### D. Custom Tabular (`dataset_type="custom"`)
- Supports upload, SHA-256 hashing, Pandera completeness/uniqueness/outlier profiling, preview, ETL cleaning (deduplication, median/mode imputation, IQR outlier flagging), and cleaned CSV/XLSX/JSON download.
- Does **not** populate the Kimball Star Schema (`fact_sales`) or domain-specific ML pipelines unless mapped to one of the three domain schemas above.

---

## 3. Data Validation, ETL & Multi-Tenant Workspace Isolation

1. **Quantitative Quality Score (0–100):**
   `0.35 * Completeness + 0.20 * Uniqueness + 0.30 * Validity + 0.15 * Consistency` (IQR outlier rate reported separately).
2. **Idempotent ETL (`POST /api/v1/etl/run`):**
   - `load_mode="incremental"` skips already-loaded records for the same dataset (`rows_inserted=0` on repeat runs).
   - `load_mode="full"` atomically replaces warehouse/operational rows for that specific `dataset_id`.
   - Engineered features are persisted in the cleaned artifact (`gross_amount`, `profit_margin_pct`, `order_year/month`, `avg_monthly_spend`, `tickets_per_year`, `engagement_health_index`, `amount_per_unit`, `is_night_transaction`, `log_amount`).
3. **Strict Organization Isolation & Private Workspace Mode:**
   - Once an organization uploads and runs ETL on any non-synthetic dataset (`status="cleaned"`), PredictIQ automatically switches that organization into **Private Tenant Workspace Mode**:
     - **BI Dashboards** (`/analytics/executive`, `/analytics/sales`, `/analytics/customers`, `/analytics/warehouse-queries/{name}`) calculate strictly from that organization's uploaded data (optional `?dataset_id=<id>` narrows further to a single dataset). Synthetic demo data (`$8,408,516.00`) and other organizations' datasets are completely excluded.
     - **Dropdown Filter Options** (`categories`, `products`, `regions`, `customer_segments`, `subscription_types`) and **Recent Activity Logs** are scoped strictly to the organization's own data.
     - **ML Training & Predictions** train strictly on the organization's datasets, promote champions strictly within `(task_type, organization_id)`, register private MLflow model names (`PredictIQ-<Task>-Org-<id>`) so the public demo `@champion` alias is never overwritten, and serve tenant-scoped inference & prediction feeds.
     - **AI Assistant, RAG & NL2SQL** retrieve strictly from the organization's own metrics, scoped deterministic read-only SQL, and tenant-private RAG chunks (excluding global synthetic KPI snapshots and disabling unscoped custom raw SQL in private/demo sessions).
     - **Report Exports & Power BI Bundles** (`PDF`, `CSV`, `XLSX`, `JSON`, Star Schema ZIP/XLSX) export strictly the organization's own tables, metrics, models, and drift reports.
   - Cross-organization resource access (`GET`/`preview`/`download`/`ETL`/`training`/`models`/`monitoring`/`RAG`/`delete`) returns **`403 Forbidden`**.
4. **Persistence & Clean Deletion:**
   - Deleting a dataset (`DELETE /api/v1/datasets/{id}`, organization `admin`) deletes raw and cleaned storage objects, cascades removal of linked `fact_sales`, `customer_churn_records`, `anomaly_transactions`, `prediction_results`, `etl_runs`, `feature_set_versions`, and dataset-linked `ml_model_runs`, and invalidates the analytics TTL cache immediately.
   - Public demo (`demo@predictiq.ai`) remains strictly isolated on `[SYNTHETIC DEMO]` datasets at all times.

---

## 4. Minimum Data Requirements & Known Limitations

| Area | Minimum Requirement / Limitation |
| :--- | :--- |
| **Sales Forecasting** | Requires at least **~45–60 daily time-series points** (after daily aggregation) so 21-day lag features, `TimeSeriesSplit` validation, and holdout test splits have non-empty samples. Very short uploads (< 30 distinct days) still render full BI dashboards and reports, but forecasting training will raise a validation error rather than fabricating forecasts. |
| **Customer Churn Training** | Requires at least **~30–40 labeled rows** with both classes (`churned=0` and `churned=1`) represented so stratified train/validation/test splits can compute ROC-AUC and PR-AUC cleanly. |
| **RFM Customer Segmentation** | Requires at least **12 distinct customers** in `retail_transactions` to evaluate K-Means clusters with Silhouette scoring (returns `422` if fewer). |
| **Anomaly Detection** | Requires at least **10 rows** with numeric `amount` and `quantity`. |
| **Evidently Drift Monitoring** | Requires at least **20 records** in the selected domain so reference and current halves contain `>= 10` rows each. |
| **Custom Arbitrary Schemas** | `dataset_type="custom"` datasets support validation, profiling, ETL cleaning, preview, and download, but do not auto-map arbitrary domain columns onto the retail Star Schema or churn/anomaly ML models. |
| **Production Public Demo & Self-Registration** | On the public Render Free deployment (`https://predictiq-cloud-analytics.onrender.com`), `ALLOW_PUBLIC_REGISTRATION=false` and `ENABLE_DEMO_ACCOUNTS=false` remain intentionally enforced to prevent unauthenticated public abuse on the `$0/month` Free Tier. Authenticated multi-organization upload workflows operate in local, Docker Compose, Kubernetes, or private production deployments where organizations are provisioned or self-registration is enabled (`ALLOW_PUBLIC_REGISTRATION=true`). |
| **Compiled `.pbix` Report** | `GET /api/v1/reports/powerbi-pbix` serves the pre-compiled Power BI Desktop workbook built on the `[SYNTHETIC DEMO]` Star Schema. Organizations analyzing their own datasets should download their tenant-scoped Star Schema bundle via `GET /api/v1/reports/powerbi-bundle?export_format=zip` (or `xlsx`) and refresh the `.pbip` / `.pbix` data source locally in Power BI Desktop. |
