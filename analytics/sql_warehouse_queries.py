"""Practical SQL reporting queries on the PredictIQ Star Schema (SQLite & PostgreSQL compatible)."""

from decimal import Decimal
import re
from typing import Any, Dict, List, Optional

from sqlalchemy import text
from sqlalchemy.orm import Session

_TENANT_KEY_RE = re.compile(r"^ORG\d+::(?:DS\d+::)?")

STAR_SCHEMA_QUERIES: Dict[str, Dict[str, str]] = {
    "monthly_revenue_running_total_moving_avg": {
        "title": "Monthly Revenue, Running Total & 3-Month Moving Average (CTE + Window Functions)",
        "sql": """
            WITH cutoff_meta AS (
                SELECT
                    MAX(d2.full_date) AS reporting_cutoff_date,
                    MAX(d2.year * 100 + d2.month) AS max_ym
                FROM fact_sales f2
                INNER JOIN dim_date d2 ON f2.date_key = d2.date_key
            ),
            monthly_sales AS (
                SELECT
                    d.year,
                    d.month,
                    PRINTF_OR_LPAD,
                    MIN(d.day_of_month) AS first_day,
                    MAX(d.day_of_month) AS last_day,
                    ROUND(CAST(SUM(f.revenue) AS NUMERIC), 2) AS monthly_revenue,
                    ROUND(CAST(SUM(COALESCE(f.profit, 0)) AS NUMERIC), 2) AS monthly_profit,
                    COUNT(DISTINCT f.order_id) AS total_orders
                FROM fact_sales f
                INNER JOIN dim_date d ON f.date_key = d.date_key
                GROUP BY d.year, d.month
            )
            SELECT
                m.year,
                m.month,
                m.monthly_revenue,
                m.monthly_profit,
                m.total_orders,
                CASE
                    WHEN (m.year * 100 + m.month) = cm.max_ym AND m.last_day < (
                        CASE
                            WHEN m.month IN (1, 3, 5, 7, 8, 10, 12) THEN 31
                            WHEN m.month IN (4, 6, 9, 11) THEN 30
                            WHEN (m.year % 4 = 0 AND (m.year % 100 <> 0 OR m.year % 400 = 0)) THEN 29
                            ELSE 28
                        END
                    ) THEN 'Partial (MTD)'
                    WHEN m.first_day > 1 AND (m.year * 100 + m.month) = (
                        SELECT MIN(d3.year * 100 + d3.month)
                        FROM fact_sales f3 INNER JOIN dim_date d3 ON f3.date_key = d3.date_key
                    ) THEN 'Partial (Leading)'
                    ELSE 'Completed'
                END AS period_status,
                ROUND(CAST(SUM(m.monthly_revenue) OVER (
                    ORDER BY m.year, m.month
                    ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW
                ) AS NUMERIC), 2) AS running_total_revenue,
                ROUND(CAST(AVG(m.monthly_revenue) OVER (
                    ORDER BY m.year, m.month
                    ROWS BETWEEN 2 PRECEDING AND CURRENT ROW
                ) AS NUMERIC), 2) AS moving_avg_3m_revenue,
                LAG(m.monthly_revenue) OVER (ORDER BY m.year, m.month) AS prev_month_revenue
            FROM monthly_sales m
            CROSS JOIN cutoff_meta cm
            ORDER BY m.year, m.month
        """,
    },
    "regional_product_ranking": {
        "title": "Regional Category Performance & Dense Rank (INNER JOIN + GROUP BY + HAVING + Window RANK)",
        "sql": """
            SELECT
                r.region_name,
                p.category,
                COUNT(DISTINCT f.order_id) AS order_count,
                SUM(f.quantity) AS units_sold,
                ROUND(CAST(SUM(f.revenue) AS NUMERIC), 2) AS total_revenue,
                ROUND(CAST(SUM(COALESCE(f.profit, 0)) AS NUMERIC), 2) AS total_profit,
                CASE
                    WHEN SUM(f.revenue) > 0 THEN ROUND(CAST((SUM(COALESCE(f.profit, 0)) / SUM(f.revenue)) * 100.0 AS NUMERIC), 2)
                    ELSE 0.0
                END AS profit_margin_pct,
                RANK() OVER (PARTITION BY r.region_name ORDER BY SUM(f.revenue) DESC) AS region_category_rank
            FROM fact_sales f
            INNER JOIN dim_region r ON f.region_key = r.region_key
            INNER JOIN dim_product p ON f.product_key = p.product_key
            GROUP BY r.region_name, p.category
            HAVING SUM(f.revenue) > 0
            ORDER BY r.region_name, total_revenue DESC
        """,
    },
    "customer_ltv_and_churn_join": {
        "title": "Customer LTV vs Churn Risk Tier (LEFT JOIN + Subquery + CASE Segmentation)",
        "sql": """
            SELECT
                c.customer_id,
                r.region_name,
                COALESCE(c.rfm_segment, 'Unassigned') AS rfm_segment,
                COALESCE(c.churn_risk_tier, 'Unscored') AS churn_risk_tier,
                COUNT(f.sales_key) AS order_lines,
                ROUND(CAST(COALESCE(SUM(f.revenue), 0) AS NUMERIC), 2) AS lifetime_revenue,
                CASE
                    WHEN COALESCE(SUM(f.revenue), 0) >= (
                        SELECT COALESCE(AVG(cust_tot), 0)
                        FROM (
                            SELECT SUM(revenue) AS cust_tot
                            FROM fact_sales
                            GROUP BY customer_key
                        ) sub_avg
                    ) THEN 'Above Average LTV'
                    ELSE 'Standard LTV'
                END AS ltv_tier
            FROM dim_customer c
            LEFT JOIN fact_sales f ON c.customer_key = f.customer_key
            LEFT JOIN dim_region r ON c.region_key = r.region_key
            GROUP BY c.customer_id, r.region_name, c.rfm_segment, c.churn_risk_tier
            ORDER BY lifetime_revenue DESC
            LIMIT 25
        """,
    },
    "customer_retention_cohorts": {
        "title": "Monthly Customer Acquisition & Repeat Cohort Retention (CTE + Cohort Analysis)",
        "sql": """
            WITH first_purchase AS (
                SELECT
                    f.customer_key,
                    MIN(d.year * 100 + d.month) AS cohort_ym
                FROM fact_sales f
                INNER JOIN dim_date d ON f.date_key = d.date_key
                GROUP BY f.customer_key
            ),
            activity AS (
                SELECT
                    fp.cohort_ym,
                    (d.year * 100 + d.month) AS activity_ym,
                    COUNT(DISTINCT f.customer_key) AS active_customers
                FROM fact_sales f
                INNER JOIN dim_date d ON f.date_key = d.date_key
                INNER JOIN first_purchase fp ON f.customer_key = fp.customer_key
                GROUP BY fp.cohort_ym, (d.year * 100 + d.month)
            )
            SELECT
                cohort_ym,
                activity_ym,
                active_customers,
                FIRST_VALUE(active_customers) OVER (
                    PARTITION BY cohort_ym ORDER BY activity_ym
                ) AS cohort_size,
                ROUND(
                    CAST(
                        (active_customers * 100.0) /
                        NULLIF(FIRST_VALUE(active_customers) OVER (PARTITION BY cohort_ym ORDER BY activity_ym), 0)
                        AS NUMERIC
                    ),
                    2
                ) AS retention_pct
            FROM activity
            ORDER BY cohort_ym DESC, activity_ym ASC
            LIMIT 48
        """,
    },
}


def _scope_sql_by_dataset_ids(query_name: str, sql_str: str, dataset_ids: List[int]) -> str:
    """Inject validated integer dataset_id filters into predefined star-schema queries."""
    in_clause = ", ".join(str(int(x)) for x in dataset_ids)
    if query_name == "monthly_revenue_running_total_moving_avg":
        sql_str = sql_str.replace(
            "INNER JOIN dim_date d2 ON f2.date_key = d2.date_key",
            f"INNER JOIN dim_date d2 ON f2.date_key = d2.date_key WHERE f2.dataset_id IN ({in_clause})",
        )
        sql_str = sql_str.replace(
            "INNER JOIN dim_date d ON f.date_key = d.date_key\n                GROUP BY d.year, d.month",
            f"INNER JOIN dim_date d ON f.date_key = d.date_key\n                WHERE f.dataset_id IN ({in_clause})\n                GROUP BY d.year, d.month",
        )
        sql_str = sql_str.replace(
            "FROM fact_sales f3 INNER JOIN dim_date d3 ON f3.date_key = d3.date_key",
            f"FROM fact_sales f3 INNER JOIN dim_date d3 ON f3.date_key = d3.date_key WHERE f3.dataset_id IN ({in_clause})",
        )
    elif query_name == "regional_product_ranking":
        sql_str = sql_str.replace(
            "INNER JOIN dim_product p ON f.product_key = p.product_key\n            GROUP BY",
            f"INNER JOIN dim_product p ON f.product_key = p.product_key\n            WHERE f.dataset_id IN ({in_clause})\n            GROUP BY",
        )
    elif query_name == "customer_ltv_and_churn_join":
        sql_str = sql_str.replace(
            "FROM fact_sales\n                            GROUP BY customer_key",
            f"FROM fact_sales WHERE dataset_id IN ({in_clause})\n                            GROUP BY customer_key",
        )
        sql_str = sql_str.replace(
            "LEFT JOIN fact_sales f ON c.customer_key = f.customer_key",
            f"INNER JOIN fact_sales f ON c.customer_key = f.customer_key AND f.dataset_id IN ({in_clause})",
        )
    elif query_name == "customer_retention_cohorts":
        sql_str = sql_str.replace(
            "INNER JOIN dim_date d ON f.date_key = d.date_key\n                GROUP BY f.customer_key",
            f"INNER JOIN dim_date d ON f.date_key = d.date_key\n                WHERE f.dataset_id IN ({in_clause})\n                GROUP BY f.customer_key",
        )
        sql_str = sql_str.replace(
            "INNER JOIN first_purchase fp ON f.customer_key = fp.customer_key\n                GROUP BY",
            f"INNER JOIN first_purchase fp ON f.customer_key = fp.customer_key\n                WHERE f.dataset_id IN ({in_clause})\n                GROUP BY",
        )
    return sql_str


def run_named_warehouse_query(
    db: Session, query_name: str, dataset_ids: Optional[List[int]] = None
) -> List[Dict[str, Any]]:
    """Execute a safe, predefined parameterized star-schema SQL report."""
    if dataset_ids is not None and len(dataset_ids) == 0:
        return []
    spec = STAR_SCHEMA_QUERIES[query_name]
    sql_str = spec["sql"]
    # Clean cross-dialect monthly_revenue query (no sqlite/pg function mismatch)
    if query_name == "monthly_revenue_running_total_moving_avg":
        sql_str = sql_str.replace("PRINTF_OR_LPAD,", "(d.year * 100 + d.month) AS year_month,")
    if dataset_ids is not None:
        sql_str = _scope_sql_by_dataset_ids(query_name, sql_str, dataset_ids)
    rows = db.execute(text(sql_str)).mappings().all()
    cleaned: List[Dict[str, Any]] = []
    for r in rows:
        item = {}
        for k, v in dict(r).items():
            if isinstance(v, Decimal):
                item[k] = float(v)
            elif k == "customer_id" and isinstance(v, str):
                item[k] = _TENANT_KEY_RE.sub("", v, count=1)
            else:
                item[k] = v
        cleaned.append(item)
    return cleaned
