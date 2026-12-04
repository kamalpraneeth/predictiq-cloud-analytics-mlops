# Power BI Desktop Dashboard Build & Configuration Guide

> [!NOTE]
> Uses **Power BI Desktop Free** (zero Power BI Pro or Premium subscription required). Because Power BI `.pbix` files use a proprietary binary VertiPaq container, PredictIQ does not fabricate synthetic `.pbix` binaries; follow these exact instructions with the exported star-schema datasets in `powerbi/sample_data/` or PostgreSQL views in `powerbi/sql/create_powerbi_views.sql`.

## Step 1: Load Data & Define Relationships
1. Launch **Microsoft Power BI Desktop**.
2. Go to **Home → Get Data → Text/CSV** (or **Excel Workbook** / **PostgreSQL database**).
3. Load all star-schema tables from `powerbi/sample_data/`:
   - `dim_date`, `dim_customer`, `dim_product`, `dim_region`, `fact_sales`
   - `fact_churn_predictions`, `fact_sales_forecasts`, `fact_customer_segments`, `fact_anomalies`
4. Open **Transform Data (Power Query Editor)** and apply the cleaning/type scripts from `powerbi/power_query/transform_star_schema.pq`.
5. Click **Close & Apply**.
6. In **Model View**, verify all `1:*` relationships per `powerbi/DATA_MODEL_AND_RELATIONSHIPS.md`.
7. Right-click `dim_date` → **Mark as date table** → select `full_date`.
8. Create a `_Measures` table (**Enter Data**) and paste the DAX measures from `powerbi/dax/measures_and_columns.dax`.

---

## Step 2: Configure the Five Enterprise Report Pages

### Page 1: Executive Overview
- **Top Slicers:** `dim_date[full_date]` (Between slider), `dim_region[region_name]`, `dim_product[category]`.
- **KPI Cards:** `[Total Revenue]`, `[Total Profit]`, `[Profit Margin]`, `[Average Order Value]`, `[Revenue Growth]`, `[Customer Churn Rate]`.
- **Visuals:**
  - Line & Clustered Column Chart: `dim_date[YearMonthLabel]` vs `[Total Revenue]` and `[Total Orders]`.
  - Donut Chart: `[Total Revenue]` by `dim_region[region_name]`.
  - Top 10 Horizontal Bar Chart: `dim_product[product_name]` by `[Total Revenue]`.

### Page 2: Sales and Revenue Analytics
- **Slicers:** `dim_date[year]`, `dim_date[quarter]`, `dim_product[category]`, `fact_sales[payment_method]`.
- **KPI Cards:** `[Monthly Revenue]`, `[Prior Year Revenue]`, `[Year-over-Year Growth]`, `[Total Units Sold]`.
- **Visuals:**
  - Waterfall / Area Chart: Monthly revenue progression and `[Previous Month Revenue]`.
  - Matrix Table: Rows = `dim_product[category]` → `dim_product[product_name]`; Values = `[Total Revenue]`, `[Total Profit]`, `[Profit Margin]`, `[Total Orders]`.

### Page 3: Customer Analytics
- **Slicers:** `dim_customer[rfm_segment]`, `dim_customer[plan_tier]`, `fact_churn_predictions[risk_tier]`.
- **KPI Cards:** `[Total Customers]`, `[Repeat Customer Rate]`, `[Customer Retention Rate]`, `[High Risk Customers]`, `[Monthly Revenue at Churn Risk]`.
- **Visuals:**
  - Clustered Bar Chart: Customer count & revenue by `dim_customer[rfm_segment]`.
  - Scatter Plot: `fact_customer_segments[recency_days]` vs `fact_customer_segments[monetary]`, Legend = `segment_name`.
  - Detailed Customer Drill-Through Table (Enable **Drill-Through** on `dim_customer[customer_id]`).

### Page 4: Regional and Product Performance
- **Slicers:** `dim_region[market_tier]`, `dim_product[category]`.
- **Visuals:**
  - Filled Map / Clustered Column: `dim_region[region_name]` by `[Total Revenue]` & `[Profit Margin]`.
  - Decomposition Tree: Analyze `[Total Revenue]` split by `region_name` → `category` → `product_name`.
  - Conditional Formatted Table: Highlight rows where `NetMarginTier = "Low Margin"`.

### Page 5: Predictive Business Insights
- **KPI Cards:** `[Forecasted 30d Revenue]`, `[Customer Churn Rate]`, `[Flagged Anomaly Count]`, `[Anomaly Detection Rate]`.
- **Visuals:**
  - Line Chart with Error/Confidence Bounds: `fact_sales_forecasts[date]` vs `predicted_revenue`, `lower_bound`, `upper_bound`.
  - Stacked Bar Chart: `fact_churn_predictions[contract_type]` vs `[High Risk Customers]`.
  - Anomaly Review Table: `transaction_id`, `customer_id`, `amount`, `anomaly_score`, `category`, `region` filtered to `is_anomaly = TRUE`.
