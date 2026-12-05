-- =============================================================================
-- PredictIQ Microsoft Power BI Reporting Views (PostgreSQL 14+ / SQLite Compatible)
-- =============================================================================

-- 1. Dimension: Date
CREATE OR REPLACE VIEW vw_pbi_dim_date AS
SELECT
    date_key,
    full_date,
    year,
    quarter,
    'Q' || CAST(quarter AS TEXT) || '-' || CAST(year AS TEXT) AS year_quarter,
    month,
    month_name,
    (year * 100 + month) AS year_month_sort,
    week_of_year,
    day_of_month,
    day_of_week,
    day_name,
    is_weekend,
    is_month_end
FROM dim_date;

-- 2. Dimension: Region
CREATE OR REPLACE VIEW vw_pbi_dim_region AS
SELECT
    region_key,
    region_name,
    market_tier
FROM dim_region;

-- 3. Dimension: Product
CREATE OR REPLACE VIEW vw_pbi_dim_product AS
SELECT
    product_key,
    product_id,
    product_name,
    category,
    standard_unit_price,
    standard_unit_cost
FROM dim_product;

-- 4. Dimension: Customer (Enriched with RFM Segment & Churn Risk Tier)
CREATE OR REPLACE VIEW vw_pbi_dim_customer AS
SELECT
    c.customer_key,
    c.customer_id,
    c.region_key,
    COALESCE(c.plan_tier, 'Standard') AS plan_tier,
    COALESCE(c.contract_type, 'Standard') AS contract_type,
    COALESCE(c.rfm_segment, 'Unassigned') AS rfm_segment,
    COALESCE(c.churn_risk_tier, 'Unscored') AS churn_risk_tier,
    c.is_synthetic
FROM dim_customer c;

-- 5. Fact: Sales Transactions
CREATE OR REPLACE VIEW vw_pbi_fact_sales AS
SELECT
    f.sales_key,
    f.dataset_id,
    f.order_id,
    f.date_key,
    f.customer_key,
    f.product_key,
    f.region_key,
    f.quantity,
    f.unit_price,
    f.discount_pct,
    f.revenue,
    f.cost,
    f.profit,
    f.payment_method,
    f.is_outlier,
    f.is_synthetic
FROM fact_sales f;

-- 6. Predictive Insights: Customer Churn Scoring
CREATE OR REPLACE VIEW vw_pbi_churn_predictions AS
SELECT
    c.id AS churn_record_id,
    c.customer_id,
    c.region,
    c.plan_tier,
    c.contract_type,
    c.payment_method,
    c.tenure_months,
    c.monthly_charges,
    c.total_charges,
    c.support_tickets,
    c.login_frequency_30d,
    c.payment_delay_days,
    c.auto_pay,
    c.churned AS historical_churn_label,
    c.predicted_churn_prob,
    c.predicted_churn_label,
    COALESCE(c.risk_tier, 'Unscored') AS risk_tier,
    c.is_synthetic
FROM customer_churn_records c;

-- 7. Predictive Insights: Anomaly Telemetry
CREATE OR REPLACE VIEW vw_pbi_anomalies AS
SELECT
    a.id AS anomaly_record_id,
    a.transaction_id,
    a.timestamp,
    a.customer_id,
    a.category,
    a.region,
    a.amount,
    a.quantity,
    a.hour_of_day,
    a.velocity_24h,
    a.distance_from_home_km,
    a.anomaly_score,
    a.is_anomaly,
    a.is_synthetic
FROM anomaly_transactions a;

-- 8. Predictive Insights: Customer Segmentation Rollup
CREATE OR REPLACE VIEW vw_pbi_customer_segments AS
SELECT
    c.customer_id,
    COALESCE(r.region_name, 'Global') AS region_name,
    COALESCE(c.plan_tier, 'Standard') AS plan_tier,
    COALESCE(c.rfm_segment, 'Unassigned') AS rfm_segment,
    COALESCE(c.churn_risk_tier, 'Unscored') AS churn_risk_tier,
    COUNT(DISTINCT f.order_id) AS order_count,
    ROUND(CAST(COALESCE(SUM(f.revenue), 0) AS NUMERIC), 2) AS lifetime_revenue,
    c.is_synthetic
FROM dim_customer c
LEFT JOIN fact_sales f ON c.customer_key = f.customer_key
LEFT JOIN dim_region r ON c.region_key = r.region_key
GROUP BY c.customer_id, r.region_name, c.plan_tier, c.rfm_segment, c.churn_risk_tier, c.is_synthetic;

-- 9. MLOps Governance: Champion Models View
CREATE OR REPLACE VIEW vw_pbi_ml_champions AS
SELECT
    id AS run_id,
    task_type,
    algorithm,
    model_version,
    primary_metric_name,
    primary_metric_value,
    mlflow_run_id,
    completed_at
FROM ml_model_runs
WHERE is_champion = TRUE AND status = 'completed';

-- 10. Completed-Period Revenue vs Partial MTD Cutoff View
CREATE OR REPLACE VIEW vw_pbi_monthly_growth AS
WITH cutoff_meta AS (
    SELECT MAX(d2.full_date) AS reporting_cutoff_date, MAX(d2.year * 100 + d2.month) AS max_ym
    FROM fact_sales f2 INNER JOIN dim_date d2 ON f2.date_key = d2.date_key
),
start_meta AS (
    SELECT MIN(d3.year * 100 + d3.month) AS min_ym
    FROM fact_sales f3 INNER JOIN dim_date d3 ON f3.date_key = d3.date_key
)
SELECT
    d.year,
    d.month,
    (d.year * 100 + d.month) AS year_month_sort,
    cm.reporting_cutoff_date,
    MIN(d.day_of_month) AS first_active_day,
    MAX(d.day_of_month) AS last_active_day,
    CASE
        WHEN (d.year * 100 + d.month) = cm.max_ym AND MAX(d.day_of_month) < (
            CASE WHEN d.month IN (1,3,5,7,8,10,12) THEN 31 WHEN d.month IN (4,6,9,11) THEN 30 WHEN (d.year % 4 = 0 AND (d.year % 100 <> 0 OR d.year % 400 = 0)) THEN 29 ELSE 28 END
        ) THEN 'Partial (MTD)'
        WHEN (d.year * 100 + d.month) = sm.min_ym AND MIN(d.day_of_month) > 1 THEN 'Partial (Leading)'
        ELSE 'Completed'
    END AS period_status,
    ROUND(CAST(SUM(f.revenue) AS NUMERIC), 2) AS monthly_revenue,
    ROUND(CAST(SUM(COALESCE(f.profit, 0)) AS NUMERIC), 2) AS monthly_profit,
    COUNT(DISTINCT f.order_id) AS total_orders
FROM fact_sales f
INNER JOIN dim_date d ON f.date_key = d.date_key
CROSS JOIN cutoff_meta cm
CROSS JOIN start_meta sm
GROUP BY d.year, d.month, cm.reporting_cutoff_date, cm.max_ym, sm.min_ym;
