# PredictIQ Star Schema & Power BI Data Model Specification

## 1. Star Schema Architecture
The Power BI semantic model (`powerbi/PredictIQ_Enterprise_Analytics.SemanticModel`) follows Kimball dimensional modeling with **single-direction one-to-many (`1:*`)** relationships flowing from Dimension tables into Fact tables, plus disconnected horizon/governance tables (`fact_sales_forecasts`, `fact_ml_models`) and a dedicated `_Measures` table (`62` DAX measures).

```mermaid
erDiagram
    dim_date ||--o{ fact_sales : "date_key (1:*)"
    dim_customer ||--o{ fact_sales : "customer_key (1:*)"
    dim_product ||--o{ fact_sales : "product_key (1:*)"
    dim_region ||--o{ fact_sales : "region_key (1:*)"
    dim_region ||..o{ dim_customer : "region_key (inactive 1:*)"
    dim_customer ||--o{ fact_churn_predictions : "customer_id (1:*)"
    dim_customer ||--o{ fact_customer_segments : "customer_id (1:*)"
    dim_customer ||--o{ fact_anomalies : "customer_id (1:*)"
```

## 2. Table Inventory (`11` Semantic Model Tables)
| Table | Kind | Rows (Seeded Demo) | Key / Notes |
| :--- | :--- | :---: | :--- |
| `_Measures` | Measures Container | `1` row (`_MetricGroup`) | `62` validated DAX measures (incl. completed-period & MTD growth, active & registered repeat buyer denominators) |
| `dim_date` | Dimension (`Time`) | `400` (`2025-10-31`..`2026-12-04`) | Marked as Date Table (`full_date` key) |
| `dim_region` | Dimension | `4` | `North America`, `Europe`, `Asia Pacific`, `Latin America` |
| `dim_product` | Dimension | `10` | `5` product categories |
| `dim_customer` | Dimension | `1,200` | Enriched with `rfm_segment`, `plan_tier`, `churn_risk_tier` |
| `fact_sales` | Fact | `4,364` | Order transactions (`$8,408,516.00` rev, `$4,372,630.80` profit) |
| `fact_churn_predictions` | Predictive Fact | `1,200` | ML churn probabilities & risk tiers (`272` High risk) |
| `fact_customer_segments` | Predictive Fact | `200` | RFM K-Means cluster assignments & monetary values |
| `fact_anomalies` | Predictive Fact | `1,000` | Isolation Forest telemetry (`50` flagged anomalies) |
| `fact_sales_forecasts` | Forecast Table | `30` (`2026-12-05`..`2027-01-03`) | Recursive 30-day revenue forecast + 95% bounds |
| `fact_ml_models` | MLOps Governance | `10` | Completed `ml_model_runs` (`4` Champion models + timestamps) |

## 3. Relationship Definitions
| From Table (Many) | Column | To Table (One) | Column | Cardinality | Cross-Filter | Active |
| :--- | :--- | :--- | :--- | :--- | :--- | :---: |
| `fact_sales` | `date_key` | `dim_date` | `date_key` | Many-to-One (`*:1`) | Single | Active |
| `fact_sales` | `customer_key` | `dim_customer` | `customer_key` | Many-to-One (`*:1`) | Single | Active |
| `fact_sales` | `product_key` | `dim_product` | `product_key` | Many-to-One (`*:1`) | Single | Active |
| `fact_sales` | `region_key` | `dim_region` | `region_key` | Many-to-One (`*:1`) | Single | Active |
| `fact_churn_predictions` | `customer_id` | `dim_customer` | `customer_id` | Many-to-One (`*:1`) | Single | Active |
| `fact_customer_segments` | `customer_id` | `dim_customer` | `customer_id` | Many-to-One (`*:1`) | Single | Active |
| `fact_anomalies` | `customer_id` | `dim_customer` | `customer_id` | Many-to-One (`*:1`) | Single | Active |
| `dim_customer` | `region_key` | `dim_region` | `region_key` | Many-to-One (`*:1`) | Single | Inactive |

> [!NOTE]
> `dim_customer[region_key] -> dim_region[region_key]` is intentionally inactive to preserve an unambiguous single-direction star schema between `dim_region` and `fact_sales` while avoiding filter ambiguity with churn records whose customer-level region is modeled independently.

> [!IMPORTANT]
> `dim_date` is configured with `dataCategory: Time` and `isKey` on `full_date` in `dim_date.tmdl`, matching Power BI's **Mark as date table** (`full_date`) setting for `DATESMTD`, `DATEADD`, and `SAMEPERIODLASTYEAR`.

## 4. Data Refresh Procedures
### Mode A: Free Local CSV / Excel Refresh (Configured in `.pbip`)
1. Open PredictIQ Web App → **Reports & Power BI** → click **Download Power BI CSV Bundle (.zip)** or **Download Star Schema Excel (.xlsx)** (or run `python scripts/train_all_models.py` + `python scripts/build_powerbi_project.py`).
2. Ensure CSVs (including `fact_ml_models.csv`) are present in `powerbi/sample_data/`.
3. Open `powerbi/PredictIQ_Enterprise_Analytics.pbip` (or compiled `powerbi/PredictIQ_Enterprise_Analytics.pbix`) in Microsoft Power BI Desktop Free.
4. If the repo was cloned into a different folder, update `ExportFolderPath` in **Transform data → Edit parameters** to your local `powerbi\sample_data` directory, or run `python scripts/build_powerbi_project.py --export-folder-path "<your-clone>\powerbi\sample_data"` before opening `.pbip`.
5. Click **Home → Refresh** in Power BI Desktop (100% free; requires no Power BI Pro/Premium license). All `11` tables refresh into VertiPaq cleanly.

### Mode B: PostgreSQL Live Connection (Docker / RDS)
1. Ensure PostgreSQL is running (local Docker service or AWS RDS) and execute `powerbi/sql/create_powerbi_views.sql`.
2. In Power BI Desktop: **Get Data → Database → PostgreSQL database**.
3. Server: `localhost:5432` (or RDS endpoint), Database: `predictiq`.
4. Select Import or DirectQuery mode on `vw_pbi_*` views and click **Refresh**.
