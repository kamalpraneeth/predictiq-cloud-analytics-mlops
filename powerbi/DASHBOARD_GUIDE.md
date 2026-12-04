# Power BI Desktop Dashboard Build, Verification & Export Guide

> [!NOTE]
> PredictIQ provides a **complete Power BI Project (`.pbip`)** in `powerbi/PredictIQ_Enterprise_Analytics.pbip` (TMDL Semantic Model + PBIR-Legacy 5-page Report + Reusable Theme JSON + validated DAX measures + 10 CSV exports) engineered for **Microsoft Power BI Desktop Free**.
>
> Because Power BI Desktop (`2.160.1151.0` Store MSIX) exposes no headless CLI/COM API for automated `.pbix` serialization or page screenshot capture from an isolated command runner, PredictIQ **never fabricates `.pbix` binaries or mock screenshots**. Follow the quick 4-step procedure below in Power BI Desktop to refresh, save `.pbix`, and export/capture genuine screenshots.

---

## 1. Generated & Verified Power BI Assets

| Asset | Path | Purpose |
| :--- | :--- | :--- |
| **Power BI Project Entry** | `powerbi/PredictIQ_Enterprise_Analytics.pbip` | Opens the complete 5-page report & TMDL semantic model in Power BI Desktop |
| **TMDL Semantic Model** | `powerbi/PredictIQ_Enterprise_Analytics.SemanticModel/` | `11` tables, `8` relationships (`1:*`, single-direction), `dim_date` Time/Date Table (`full_date` key), `59` DAX measures |
| **5-Page Report Definition** | `powerbi/PredictIQ_Enterprise_Analytics.Report/` | `1920 × 1080` canvas, `5` enterprise pages + `PredictIQ Tooltip` (`380 × 240`) + `Customer Drill-Through` + `5` per-page Reset Bookmarks |
| **Reusable Theme JSON** | `powerbi/themes/PredictIQ_Enterprise_Theme.json` | Navy (`#0F172A`), Blue (`#2563EB`), Teal (`#14B8A6`), Canvas (`#F8FAFC`), Cards (`#FFFFFF`), `Segoe UI` |
| **Generator Script** | `scripts/build_powerbi_project.py` | Rebuilds `.pbip`, TMDL, PBIR, theme, and `fact_ml_models.csv` deterministically |
| **Star-Schema CSVs & Excel** | `powerbi/sample_data/` | `10` CSVs (`fact_sales`, `dim_*`, ML predictions & `fact_ml_models`) + `predictiq_star_schema.xlsx` |
| **SQL, M & DAX Companion Files** | `powerbi/sql/`, `powerbi/power_query/`, `powerbi/dax/` | PostgreSQL `vw_pbi_*` views, Power Query M loaders, and complete DAX catalog |

---

## 2. Five Enterprise Dashboard Pages + Tooltip & Drill-Through

### Page 1 — Executive Overview
- **Top Slicers:** `Order Date Range` (`dim_date[full_date]`, Between), `Region` (`dim_region[region_name]`), `Category` (`dim_product[category]`).
- **KPI Cards (7):** `Total Revenue` (`$8.41M`), `Total Profit` (`$4.37M`), `Profit Margin` (`52.00%`), `Total Orders` (`4,364`), `Active Customers` (`260`), `Average Order Value` (`$1,926.79`), `MoM Revenue Growth` (`+4.81%` latest full month Nov 2026 vs Oct 2026).
- **Visuals:**
  - `Monthly Revenue & Profit Trend` (Line & Clustered Column Combo with Report Page Tooltip).
  - `Revenue & Profit by Region` (Clustered Bar Chart with Report Page Tooltip).
  - `Active Customer Segment Share` (Donut Chart).
  - `Top Performing Products (Revenue & Profit)` (Clustered Bar Chart with Report Page Tooltip).

### Page 2 — Sales Analytics
- **Top Slicers:** `Year` (`dim_date[year]`), `Quarter` (`dim_date[quarter]`), `Category` (`dim_product[category]`), `Payment Method` (`fact_sales[payment_method]`).
- **Left KPI Stack (5):** `Total Revenue`, `Latest Completed Month Revenue` (`$702.65K`), `Prior Year Latest Month Rev` (`$484.72K`), `YoY Revenue Growth` (`+44.96%`), `Total Units Sold` (`11,805`).
- **Visuals:**
  - `Revenue & Profit by Category (Drill-Down)` (Clustered Bar Chart with `category → product_name` drill-down & Tooltip).
  - `Revenue by Payment Method` (Donut Chart).
  - `Product Ranking (Top to Bottom)` (Table of all 10 products sorted descending by Revenue).
  - `Monthly & Year-over-Year Revenue Comparison` (Multi-series Line Chart: `Total Revenue`, `Previous Month Revenue`, `Prior Year Revenue`).

### Page 3 — Customer Analytics
- **Top Slicers:** `RFM Segment` (`dim_customer[rfm_segment]`), `Plan Tier` (`dim_customer[plan_tier]`), `Churn Risk Tier` (`dim_customer[churn_risk_tier]`, cross-filters all fact tables).
- **KPI Cards (5):** `Customer Churn Rate` (`43.73%`), `Customer Retention Rate` (`56.27%`), `Repeat Buyer Rate` (`100.00%` of transacting accounts), `High-Risk Accounts` (`272`), `MRR at Churn Risk` (`$54,284.08`).
- **Visuals:**
  - `RFM Segments: Customer Count & Avg Recency (Days)` (Combo Chart).
  - `Purchasing Behavior: Recency (Days) vs Monetary Spend` (Scatter Chart sized by Frequency, colored by RFM Segment).
  - `Customer Risk Tier Distribution` (Donut Chart).
  - `Customer Purchasing & Churn Risk Roster` (Table supporting **Right-Click → Drill through → Customer Drill-Through** on `customer_id`).

### Page 4 — Regional & Product Performance
- **Top Slicers:** `Market Tier` (`dim_region[market_tier]`), `Region` (`dim_region[region_name]`), `Category` (`dim_product[category]`), `Margin Tier` (`fact_sales[NetMarginTier]`).
- **Visuals & KPIs:**
  - `Regional Revenue & Profit Comparison` (Clustered Column Chart with Tooltip).
  - `Category & Product Revenue Hierarchy` (Treemap with `category → product_name` & Tooltip).
  - `Leading Revenue Region` (`North America`) + `Portfolio Profit Margin` (`52.00%`) + honest **Regional Data Scope Note** explaining why macro-regions (`North America`, `Europe`, `Asia Pacific`, `Latin America`) without ISO country/city coordinates are visualized comparatively without fabricated geocoding.
  - `Regional Monthly Revenue Growth Trajectory` (Multi-series Line Chart with Tooltip).
  - `Product Performance & Margin Rankings` (Table with `Product Revenue Rank`, Units, Revenue, Profit, Margin, Avg Discount %, Orders).

### Page 5 — Predictive Intelligence & MLOps
- **Top Slicers:** `Churn Risk Tier` (`dim_customer[churn_risk_tier]`), `RFM Segment` (`dim_customer[rfm_segment]`), `Telemetry Status` (`fact_anomalies[AnomalyStatusLabel]`), `ML Pipeline Task` (`fact_ml_models[task_type]`).
- **KPI Cards (5):** `Forecasted 30d Revenue` (`$640,371.56`), `Customer Churn Rate` (`43.73%`), `Flagged Anomalies` (`50`), `Active Champion Models` (`4`), `Latest Prediction Run` (`2026-12-04 11:05`).
- **Visuals:**
  - `30-Day Revenue Forecast & 95% Confidence Bounds` (Line Chart over `2026-12-05`..`2027-01-03`).
  - `High-Risk Volume & Churn Rate by Contract` (Combo Chart).
  - `Customer Segmentation (RFM K-Means Clusters)` (Clustered Bar Chart of RFM Monetary by Segment).
  - `High-Risk Churn Accounts` (Table with **Right-Click → Drill through → Customer Drill-Through**).
  - `Isolation Forest Anomaly Telemetry` (Table sorted by `Anomaly Score`).
  - `MLflow Model Registry, Versions & Timestamps` (Table with `task_type`, `algorithm`, `model_version`, `is_champion`, `primary_metric_name`, `Bench Score`, `prediction_timestamp`).

> [!IMPORTANT]
> **Data Provenance:** All dashboard tables loaded from `powerbi/sample_data/` originate from PredictIQ's reproducible **`[SYNTHETIC DEMO]`** warehouse (`data/predictiq.db`). Public benchmark evaluations (**IBM Sample Telco Churn** `val ROC-AUC=0.8512`, **UCI Online Retail ID 352** `Ridge val_rmse=425.58`, and **UCI/WDBC Anomaly** `ROC-AUC=0.9318`) are tracked strictly separately in `docs/evaluation_comparison.json`.

---

## 3. Manual Steps in Power BI Desktop (Save `.pbix` & Capture Screenshots)

1. Double-click **`powerbi\PredictIQ_Enterprise_Analytics.pbip`** (or open **Power BI Desktop → File → Open report → Browse** and select `PredictIQ_Enterprise_Analytics.pbip`).
2. If you cloned the repository into a different folder than the current `ExportFolderPath`:
   - Click **Home → Transform data → Edit parameters** and set `ExportFolderPath` to `<your-repo-path>\powerbi\sample_data` (or run `python scripts/build_powerbi_project.py --export-folder-path "<your-repo-path>\powerbi\sample_data"` before opening).
3. Click **Home → Refresh** to load all `10` CSV tables into VertiPaq (if prompted for privacy levels, choose **Ignore Privacy Levels** / **Organizational** since all sources are local CSVs).
4. Verify interactive functionality across all 5 pages:
   - Test left-sidebar navigation pills (`Executive Overview` .. `Predictive Intelligence`).
   - Test slicers, cross-filtering, **Drill-Down** on `Revenue & Profit by Category`, **Hover Tooltips** (`PredictIQ Tooltip`), **Right-Click → Drill through → Customer Drill-Through**, and **Reset All Filters**.
5. Save the compiled binary report:
   - Click **File → Save as → Browse this device** and save as `powerbi\PredictIQ_Enterprise_Analytics.pbix`.
6. Capture or export genuine screenshots of all 5 pages (**File → Export → Export to PDF** or capture each full-screen page view `F11` / Snipping Tool) into:
   - `powerbi/screenshots/01_executive_overview.png`
   - `powerbi/screenshots/02_sales_analytics.png`
   - `powerbi/screenshots/03_customer_analytics.png`
   - `powerbi/screenshots/04_regional_product_performance.png`
   - `powerbi/screenshots/05_predictive_intelligence.png`
