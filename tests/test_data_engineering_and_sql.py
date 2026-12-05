"""Dataset ingestion, Pandera quality scoring, idempotent ETL, Star Schema SQL, and BI tests."""

import io
import json

import pandas as pd

from data_engineering.synthetic_data import (
    generate_anomaly_transactions,
    generate_customer_churn,
    generate_retail_transactions,
)
from data_engineering.validation import evaluate_data_quality


def test_synthetic_generators_reproducible():
    df1 = generate_retail_transactions(n_days=90, seed=7)
    df2 = generate_retail_transactions(n_days=90, seed=7)
    pd.testing.assert_frame_equal(df1, df2)
    assert len(generate_customer_churn(n_customers=200, seed=7)) >= 200
    assert len(generate_anomaly_transactions(n_rows=200, seed=7)) == 200


def test_quality_scoring_formula():
    df = pd.DataFrame(
        {
            "order_id": ["O1", "O1", "O2", "O3"],
            "order_date": ["2026-01-01", "2026-01-01", "2026-01-02", "2026-01-03"],
            "customer_id": ["C1", "C1", "C2", None],
            "product": ["P1", "P1", "P2", "P3"],
            "quantity": [1, 1, 2, 3],
            "unit_price": [100.0, 100.0, 50.0, 20.0],
            "revenue": [100.0, 100.0, 100.0, 60.0],
        }
    )
    qr = evaluate_data_quality(df, dataset_type="retail_transactions")
    assert 0 <= qr["overall_score"] <= 100
    assert qr["duplicate_rows"] == 1
    assert qr["missing_cells"] == 1


def test_upload_csv_xlsx_json_and_validation_errors(client, analyst_headers):
    # Invalid extension rejected
    bad_ext = client.post(
        "/api/v1/datasets/upload",
        headers=analyst_headers,
        files={"file": ("malware.exe", b"abc", "application/octet-stream")},
    )
    assert bad_ext.status_code == 422

    # Valid Excel upload + JSON upload
    sample = generate_retail_transactions(n_days=65, seed=11, inject_dirty_records=False)
    xlsx_buf = io.BytesIO()
    sample.head(40).to_excel(xlsx_buf, index=False, engine="openpyxl")
    res_xlsx = client.post(
        "/api/v1/datasets/upload",
        headers=analyst_headers,
        data={"name": "Retail Excel Upload", "dataset_type": "retail_transactions"},
        files={"file": ("retail.xlsx", xlsx_buf.getvalue(), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
    )
    assert res_xlsx.status_code == 201
    assert res_xlsx.json()["version"] == "v1"

    # Second upload with same name increments dataset version to v2
    json_bytes = json.dumps(sample.head(20).to_dict(orient="records")).encode("utf-8")
    res_json = client.post(
        "/api/v1/datasets/upload",
        headers=analyst_headers,
        data={"name": "Retail Excel Upload", "dataset_type": "retail_transactions"},
        files={"file": ("retail.json", json_bytes, "application/json")},
    )
    assert res_json.status_code == 201
    assert res_json.json()["version"] == "v2"


def test_synthetic_etl_idempotency_and_star_schema_sql(client, analyst_headers):
    # Seed all 3 synthetic domains via API
    r_ret = client.post(
        "/api/v1/datasets/synthetic",
        headers=analyst_headers,
        json={"dataset_type": "retail_transactions", "n_days": 120, "seed": 42, "run_etl": True},
    )
    assert r_ret.status_code == 201
    ds_id = r_ret.json()["id"]
    assert r_ret.json()["is_synthetic"] is True
    assert r_ret.json()["status"] == "cleaned"

    # Re-run incremental ETL -> must insert 0 duplicate rows into fact_sales
    re_etl = client.post(
        "/api/v1/etl/run",
        headers=analyst_headers,
        json={"dataset_id": ds_id, "load_mode": "incremental"},
    )
    assert re_etl.status_code == 200
    assert re_etl.json()["rows_inserted"] == 0

    # Preview & download cleaned CSV
    prev = client.get(f"/api/v1/datasets/{ds_id}/preview?limit=10", headers=analyst_headers)
    assert prev.status_code == 200
    assert len(prev.json()["rows"]) == 10

    dl = client.get(f"/api/v1/datasets/{ds_id}/download?export_format=csv", headers=analyst_headers)
    assert dl.status_code == 200
    assert b"order_id" in dl.content

    # Seed churn & anomaly datasets too for downstream tests
    r_ch = client.post(
        "/api/v1/datasets/synthetic",
        headers=analyst_headers,
        json={"dataset_type": "customer_churn", "n_customers": 300, "seed": 42, "run_etl": True},
    )
    assert r_ch.status_code == 201

    r_an = client.post(
        "/api/v1/datasets/synthetic",
        headers=analyst_headers,
        json={"dataset_type": "anomaly_transactions", "n_rows": 250, "seed": 42, "run_etl": True},
    )
    assert r_an.status_code == 201

    # Verify Executive & Sales & Customer Analytics + Star Schema SQL reports
    ex = client.get("/api/v1/analytics/executive", headers=analyst_headers)
    assert ex.status_code == 200
    assert ex.json()["kpis"]["total_revenue"] > 0
    assert ex.json()["has_synthetic_data"] is True

    # Filtered executive check
    ex_filt = client.get("/api/v1/analytics/executive?region=North%20America", headers=analyst_headers)
    assert ex_filt.status_code == 200
    assert ex_filt.json()["kpis"]["total_revenue"] < ex.json()["kpis"]["total_revenue"]

    sa = client.get("/api/v1/analytics/sales", headers=analyst_headers)
    assert sa.status_code == 200
    assert len(sa.json()["quarterly_trends"]) >= 1

    ca = client.get("/api/v1/analytics/customers", headers=analyst_headers)
    assert ca.status_code == 200
    assert len(ca.json()["cohort_retention"]) >= 1
    assert len(ca.json()["statistical_eda"]["group_tests"]) >= 1

    for qname in (
        "monthly_revenue_running_total_moving_avg",
        "regional_product_ranking",
        "customer_ltv_and_churn_join",
        "customer_retention_cohorts",
    ):
        qres = client.get(f"/api/v1/analytics/warehouse-queries/{qname}", headers=analyst_headers)
        assert qres.status_code == 200
        assert len(qres.json()["rows"]) >= 1


def test_completed_period_growth_and_repeat_rate_regressions():
    from datetime import date
    from app.services.analytics_service import _compute_monthly_growth_metrics

    # 1. Trailing partial month excluded by explicit cutoff date; partial MTD tracked separately
    dates_oct = pd.date_range("2026-10-01", "2026-10-20", freq="D")
    dates_nov = pd.date_range("2026-11-01", "2026-11-20", freq="D")
    dates_dec_partial = pd.date_range("2026-12-01", "2026-12-03", freq="D")
    df = pd.DataFrame(
        {
            "order_date": list(dates_oct) + list(dates_nov) + list(dates_dec_partial),
            "revenue": [100.0] * 20 + [150.0] * 20 + [100.0] * 3,
            "profit": [50.0] * 43,
            "order_id": [f"O-{i}" for i in range(43)],
        }
    )
    _, g = _compute_monthly_growth_metrics(df)
    assert g["latest_completed_month"] == "2026-11"
    assert g["prior_completed_month"] == "2026-10"
    assert g["completed_mom_growth_pct"] == 50.0
    assert g["reporting_cutoff_date"] == "2026-12-03"
    assert g["completed_through_date"] == "2026-11-30"
    assert g["growth_basis"] == "explicit_reporting_cutoff_date"
    assert g["partial_month"]["month"] == "2026-12"
    assert g["partial_month"]["cutoff_day"] == 3
    assert g["partial_month"]["revenue"] == 300.0

    # Explicit mid-month cutoff treats November as partial MTD and October as latest completed
    _, g_mid = _compute_monthly_growth_metrics(df, reporting_cutoff_date=date(2026, 11, 10))
    assert g_mid["latest_completed_month"] == "2026-10"
    assert g_mid["partial_month"]["month"] == "2026-11"
    assert g_mid["partial_month"]["revenue"] == 1500.0

    # Exact month-end cutoff includes the cutoff month as completed with no trailing partial MTD
    _, g_eom = _compute_monthly_growth_metrics(df, reporting_cutoff_date=date(2026, 11, 30))
    assert g_eom["latest_completed_month"] == "2026-11"
    assert g_eom["completed_mom_growth_pct"] == 50.0
    assert g_eom["partial_month"] is None

    # Sparse month (e.g., 5 B2B order days) IS still completed when cutoff reaches month-end (no 15-day heuristic)
    dates_nov_sparse = pd.date_range("2026-11-02", "2026-11-10", freq="2D")
    df_sparse = pd.DataFrame(
        {
            "order_date": list(dates_oct) + list(dates_nov_sparse),
            "revenue": [100.0] * 20 + [600.0] * len(dates_nov_sparse),
            "profit": [50.0] * (20 + len(dates_nov_sparse)),
            "order_id": [f"SP-{i}" for i in range(20 + len(dates_nov_sparse))],
        }
    )
    _, g_sparse = _compute_monthly_growth_metrics(df_sparse, reporting_cutoff_date=date(2026, 11, 30))
    assert g_sparse["latest_completed_month"] == "2026-11"
    assert g_sparse["completed_mom_growth_pct"] == 50.0

    # 2. Missing intermediate calendar month (Feb missing between Jan and Mar) -> None (no skip-month jump)
    dates_jan = pd.date_range("2026-01-01", "2026-01-20", freq="D")
    dates_mar = pd.date_range("2026-03-01", "2026-03-20", freq="D")
    df_gap = pd.DataFrame(
        {
            "order_date": list(dates_jan) + list(dates_mar),
            "revenue": [100.0] * 20 + [200.0] * 20,
            "profit": [50.0] * 40,
            "order_id": [f"G-{i}" for i in range(40)],
        }
    )
    _, g_gap = _compute_monthly_growth_metrics(df_gap, reporting_cutoff_date=date(2026, 3, 31))
    assert g_gap["completed_mom_growth_pct"] is None
    assert g_gap["growth_basis"] == "insufficient_completed_periods"

    # 3. Zero-revenue prior completed month (zero denominator guard)
    dates_feb = pd.date_range("2026-02-01", "2026-02-20", freq="D")
    df_zero = pd.DataFrame(
        {
            "order_date": list(dates_feb) + list(dates_mar),
            "revenue": [0.0] * 20 + [200.0] * 20,
            "profit": [0.0] * 20 + [100.0] * 20,
            "order_id": [f"Z-{i}" for i in range(40)],
        }
    )
    _, g_zero = _compute_monthly_growth_metrics(df_zero, reporting_cutoff_date=date(2026, 3, 31))
    assert g_zero["completed_mom_growth_pct"] is None

    # 4. YoY completed-period check (Nov 2025 vs Nov 2026 with explicit month-end cutoff)
    dates_nov_py = pd.date_range("2025-11-01", "2025-11-20", freq="D")
    df_yoy = pd.DataFrame(
        {
            "order_date": list(dates_nov_py) + list(dates_oct) + list(dates_nov),
            "revenue": [100.0] * 20 + [100.0] * 20 + [150.0] * 20,
            "profit": [50.0] * 60,
            "order_id": [f"Y-{i}" for i in range(60)],
        }
    )
    _, g_yoy = _compute_monthly_growth_metrics(df_yoy, reporting_cutoff_date=date(2026, 11, 30))
    assert g_yoy["yoy_growth_pct"] == 50.0
    assert g_yoy["completed_mom_growth_pct"] == 50.0

    # 5. Year-boundary MoM (2025-12 -> 2026-01)
    dates_dec_25 = pd.date_range("2025-12-01", "2025-12-20", freq="D")
    dates_jan_26 = pd.date_range("2026-01-01", "2026-01-20", freq="D")
    df_year_roll = pd.DataFrame(
        {
            "order_date": list(dates_dec_25) + list(dates_jan_26),
            "revenue": [100.0] * 20 + [125.0] * 20,
            "profit": [50.0] * 40,
            "order_id": [f"YR-{i}" for i in range(40)],
        }
    )
    _, g_yr = _compute_monthly_growth_metrics(df_year_roll, reporting_cutoff_date=date(2026, 1, 31))
    assert g_yr["latest_completed_month"] == "2026-01"
    assert g_yr["prior_completed_month"] == "2025-12"
    assert g_yr["completed_mom_growth_pct"] == 25.0

    # 6. YoY incomplete leading prior-year stub (starts Nov 25 mid-month) and zero prior-year denominator -> None
    dates_nov_py_stub = pd.date_range("2025-11-25", "2025-11-30", freq="D")
    df_yoy_short = pd.DataFrame(
        {
            "order_date": list(dates_nov_py_stub) + list(dates_oct) + list(dates_nov),
            "revenue": [100.0] * 6 + [100.0] * 20 + [150.0] * 20,
            "profit": [50.0] * 46,
            "order_id": [f"YS-{i}" for i in range(46)],
        }
    )
    _, g_yoy_short = _compute_monthly_growth_metrics(df_yoy_short, reporting_cutoff_date=date(2026, 11, 30))
    assert g_yoy_short["yoy_growth_pct"] is None

    df_yoy_zero = pd.DataFrame(
        {
            "order_date": list(dates_nov_py) + list(dates_oct) + list(dates_nov),
            "revenue": [0.0] * 20 + [100.0] * 20 + [150.0] * 20,
            "profit": [50.0] * 60,
            "order_id": [f"YZ-{i}" for i in range(60)],
        }
    )
    _, g_yoy_zero = _compute_monthly_growth_metrics(df_yoy_zero, reporting_cutoff_date=date(2026, 11, 30))
    assert g_yoy_zero["yoy_growth_pct"] is None

    # 7. Empty DataFrame edge case
    _, g_empty = _compute_monthly_growth_metrics(pd.DataFrame())
    assert g_empty["completed_mom_growth_pct"] is None
    assert g_empty["partial_month"] is None


def test_repeat_rate_denominators_active_vs_registered(client, analyst_headers):
    ex = client.get("/api/v1/analytics/executive", headers=analyst_headers)
    assert ex.status_code == 200
    kpis = ex.json()["kpis"]
    assert kpis["total_customers"] > 0
    assert kpis["registered_customers_count"] >= kpis["total_customers"]
    assert kpis["repeat_buyers_count"] <= kpis["total_customers"]
    expected_active = round((kpis["repeat_buyers_count"] / kpis["total_customers"]) * 100.0, 2)
    expected_reg = round((kpis["repeat_buyers_count"] / kpis["registered_customers_count"]) * 100.0, 2)
    assert kpis["repeat_customer_rate_pct"] == expected_active
    assert kpis["repeat_rate_all_registered_pct"] == expected_reg


def test_warehouse_sql_queries_postgres_round_cast_and_sales_customer_routes(client, analyst_headers):
    from decimal import Decimal
    import re
    from analytics.sql_warehouse_queries import STAR_SCHEMA_QUERIES, run_named_warehouse_query
    from app.core.database import SessionLocal

    for name, spec in STAR_SCHEMA_QUERIES.items():
        # Every SQL ROUND(..., 2) call must explicitly CAST(... AS NUMERIC) for PostgreSQL compatibility
        for match in re.finditer(r"ROUND\s*\(", spec["sql"], flags=re.IGNORECASE):
            snippet = spec["sql"][match.end() :].lstrip()
            assert snippet.upper().startswith("CAST("), f"Un-cast ROUND() in {name}: {snippet[:30]!r}"

    db = SessionLocal()
    try:
        for qname in STAR_SCHEMA_QUERIES:
            rows = run_named_warehouse_query(db, qname)
            for row in rows:
                assert not any(isinstance(v, Decimal) for v in row.values())
    finally:
        db.close()

    sales = client.get("/api/v1/analytics/sales", headers=analyst_headers)
    assert sales.status_code == 200
    assert sales.json()["warehouse_sql_reports"]

    cust = client.get("/api/v1/analytics/customers", headers=analyst_headers)
    assert cust.status_code == 200
    assert "cohort_retention" in cust.json()
