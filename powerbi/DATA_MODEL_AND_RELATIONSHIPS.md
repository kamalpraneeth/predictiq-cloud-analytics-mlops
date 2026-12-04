# PredictIQ Star Schema & Power BI Data Model Specification

## 1. Star Schema Architecture
The Power BI semantic model follows Kimball dimensional modeling with **single-direction one-to-many (`1:*`)** relationships flowing from Dimension tables into Fact tables.

```mermaid
erDiagram
    dim_date ||--o{ fact_sales : "date_key (1:*)"
    dim_customer ||--o{ fact_sales : "customer_key (1:*)"
    dim_product ||--o{ fact_sales : "product_key (1:*)"
    dim_region ||--o{ fact_sales : "region_key (1:*)"
    dim_region ||--o{ dim_customer : "region_key (1:*)"
    dim_customer ||--o{ fact_churn_predictions : "customer_id (1:*)"
    dim_customer ||--o{ fact_customer_segments : "customer_id (1:*)"
    dim_customer ||--o{ fact_anomalies : "customer_id (1:*)"
```

## 2. Relationship Definitions
| From Table (Many) | Column | To Table (One) | Column | Cardinality | Cross-Filter |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `fact_sales` | `date_key` | `dim_date` | `date_key` | Many-to-One (`*:1`) | Single |
| `fact_sales` | `customer_key` | `dim_customer` | `customer_key` | Many-to-One (`*:1`) | Single |
| `fact_sales` | `product_key` | `dim_product` | `product_key` | Many-to-One (`*:1`) | Single |
| `fact_sales` | `region_key` | `dim_region` | `region_key` | Many-to-One (`*:1`) | Single |
| `fact_churn_predictions` | `customer_id` | `dim_customer` | `customer_id` | Many-to-One (`*:1`) | Single |
| `fact_customer_segments` | `customer_id` | `dim_customer` | `customer_id` | Many-to-One (`*:1`) | Single |
| `fact_anomalies` | `customer_id` | `dim_customer` | `customer_id` | Many-to-One (`*:1`) | Single |

> [!IMPORTANT]
> Mark `dim_date` as a **Date Table** (`full_date` column) in Power BI Desktop so time-intelligence DAX functions (`DATESMTD`, `DATEADD`, `SAMEPERIODLASTYEAR`) evaluate accurately.

## 3. Data Refresh Procedures
### Mode A: Free Local CSV / Excel Refresh
1. Open PredictIQ Web App → **Reports & Power BI** → click **Download Power BI CSV Bundle (.zip)** or **Download Star Schema Excel (.xlsx)** (or run `python scripts/export_powerbi_bundle.py`).
2. Extract CSVs into `powerbi/sample_data/`.
3. In Power BI Desktop, set the Power Query parameter `ExportFolderPath` to your local `powerbi/sample_data` path.
4. Click **Home → Refresh** in Power BI Desktop (100% free; requires no Power BI Pro/Premium license).

### Mode B: PostgreSQL Live Connection (Docker / RDS)
1. Ensure PostgreSQL is running (local Docker service or AWS RDS) and execute `powerbi/sql/create_powerbi_views.sql`.
2. In Power BI Desktop: **Get Data → Database → PostgreSQL database**.
3. Server: `localhost:5432` (or RDS endpoint), Database: `predictiq`.
4. Select Import or DirectQuery mode on `vw_pbi_*` views and click **Refresh**.
