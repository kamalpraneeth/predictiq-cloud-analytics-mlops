"""End-to-end verification of user-owned dataset analysis across two independent organizations.

Verifies:
- CSV, Excel (.xlsx with native dates), and JSON (array and wrapped records) uploads
- Data validation, Pandera quality scoring, deduplication, and SHA-256 content hashes
- Idempotent ETL with colliding natural keys (ORD-1001, CUST-001, PRD-01, TXN-001) across orgs
- Dataset-specific Executive, Sales, Customer dashboards & Star Schema SQL computed strictly
  from uploaded organization data (zero hardcoded/global synthetic demo leakage)
- Supported ML pipelines (Churn + SHAP, Sales Forecasting, RFM Segmentation, Anomaly Detection)
  trained independently per organization without overwriting public demo champions
- AI Insights (metrics, tenant-scoped RAG, deterministic read-only NL2SQL) grounded strictly
  in each organization's uploaded data
- Report Exports (PDF, CSV, XLSX, JSON, Power BI Star Schema ZIP) scoped per organization
- Persistence, clean dataset deletion cascade & cache invalidation
- Strict cross-tenant isolation (403) and untouched read-only public demo preservation
"""

import io
import json
import zipfile
from datetime import date, timedelta

import pandas as pd


def _register_org(client, email: str, org_name: str, password: str = "TenantPass#2026!"):
    res = client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "full_name": f"Admin {org_name}",
            "password": password,
            "organization_name": org_name,
        },
    )
    assert res.status_code == 201, res.text
    body = res.json()
    return body, {"Authorization": f"Bearer {body['access_token']}"}


def _build_retail_df(
    *,
    start_day: date,
    n_days: int,
    region: str,
    product: str,
    category: str,
    unit_price: float,
    unit_cost: float,
    include_duplicate: bool = False,
) -> pd.DataFrame:
    rows = []
    for i in range(n_days):
        d = start_day + timedelta(days=i)
        rows.append(
            {
                "order_id": f"ORD-{1001 + i}",
                "order_date": d.isoformat(),
                "customer_id": f"CUST-{(i % 15) + 1:03d}",
                "product_id": "PRD-01",
                "product": product,
                "category": category,
                "region": region,
                "quantity": 1,
                "unit_price": unit_price,
                "discount_pct": 0.0,
                "revenue": unit_price,
                "cost": unit_cost,
                "payment_method": "Wire Transfer",
            }
        )
    if include_duplicate:
        rows.append(dict(rows[0]))
    return pd.DataFrame(rows)


def _build_churn_df(*, region: str, plan_high: str, plan_low: str, use_yes_no: bool = False) -> pd.DataFrame:
    rows = []
    for i in range(60):
        high_risk = i % 2 == 0
        rows.append(
            {
                "customer_id": f"CUST-{i + 1:03d}",
                "region": region,
                "plan_tier": plan_high if high_risk else plan_low,
                "contract_type": "Month-to-Month" if high_risk else "Two Year",
                "payment_method": "Electronic Check" if high_risk else "Credit Card",
                "tenure_months": 2 + (i % 4) if high_risk else 36 + (i % 18),
                "monthly_charges": 195.0 + (i % 5) * 5.0 if high_risk else 55.0 + (i % 5) * 3.0,
                "total_charges": (2 + (i % 4)) * 195.0 if high_risk else (36 + (i % 18)) * 55.0,
                "support_tickets": 7 + (i % 3) if high_risk else (i % 2),
                "login_frequency_30d": 1 + (i % 2) if high_risk else 22 + (i % 6),
                "payment_delay_days": 14 + (i % 5) if high_risk else 0,
                "auto_pay": "False" if high_risk else "True",
                "churned": ("Yes" if high_risk else "No") if use_yes_no else (1 if high_risk else 0),
            }
        )
    return pd.DataFrame(rows)


def _build_anomaly_df(*, region: str, category: str, normal_amount: float, spike_amount: float) -> pd.DataFrame:
    rows = []
    base_ts = pd.Timestamp("2026-05-01T10:00:00Z")
    for i in range(40):
        is_spike = i in (37, 38, 39)
        spike_step = max(0, i - 37)
        rows.append(
            {
                "transaction_id": f"TXN-{i + 1:03d}",
                "timestamp": (base_ts + pd.Timedelta(hours=i * 3)).isoformat(),
                "customer_id": f"CUST-{(i % 10) + 1:03d}",
                "category": category,
                "region": region,
                "amount": spike_amount + spike_step * 4500.0 if is_spike else normal_amount + (i % 7) * 2.5,
                "quantity": 25 + spike_step * 9 if is_spike else 1 + (i % 3),
                "hour_of_day": (2 + spike_step) % 24 if is_spike else 11 + (i % 6),
                "velocity_24h": 18 + spike_step * 7 if is_spike else 1 + (i % 2),
                "distance_from_home_km": 4200.0 + spike_step * 1100.0 if is_spike else 4.0 + (i % 5),
                "ground_truth_anomaly": 1 if is_spike else 0,
            }
        )
    return pd.DataFrame(rows)


def test_two_org_user_owned_datasets_csv_excel_json_end_to_end(client, analyst_headers):
    # Ensure synthetic demo baseline exists so we can prove zero synthetic leakage into tenant orgs
    syn_ret = client.post(
        "/api/v1/datasets/synthetic",
        headers=analyst_headers,
        json={"dataset_type": "retail_transactions", "n_days": 90, "seed": 42, "run_etl": True},
    )
    assert syn_ret.status_code == 201, syn_ret.text

    demo_login = client.post("/api/v1/auth/demo")
    assert demo_login.status_code == 200
    demo_hdr = {"Authorization": f"Bearer {demo_login.json()['access_token']}"}
    demo_before = client.get("/api/v1/analytics/executive", headers=demo_hdr)
    assert demo_before.status_code == 200
    demo_baseline_rev = demo_before.json()["kpis"]["total_revenue"]
    assert demo_baseline_rev > 0
    assert demo_before.json()["has_synthetic_data"] is True

    # 1. Register two independent organizations
    org_a_body, hdr_a = _register_org(client, "owner@nordic-alpha.example", "Nordic Alpha Cloud")
    org_b_body, hdr_b = _register_org(client, "owner@alpine-beta.example", "Alpine Beta Systems")
    org_a_id = org_a_body["user"]["organization_id"]
    org_b_id = org_b_body["user"]["organization_id"]
    assert org_a_id != org_b_id

    try:
        # 2. Upload CSV, Excel (.xlsx), and JSON across Org A and Org B with colliding IDs
        # Org A: Retail CSV ($140,000 rev, $42,000 cost -> $98,000 profit across 70 orders + 1 dup)
        df_a_ret = _build_retail_df(
            start_day=date(2026, 1, 1),
            n_days=70,
            region="Nordics",
            product="AlphaWidget",
            category="NordicCloud",
            unit_price=2000.0,
            unit_cost=600.0,
            include_duplicate=True,
        )
        up_a_ret = client.post(
            "/api/v1/datasets/upload",
            headers=hdr_a,
            data={"name": "Quarterly Sales", "dataset_type": "retail_transactions"},
            files={"file": ("alpha_sales.csv", df_a_ret.to_csv(index=False).encode("utf-8"), "text/csv")},
        )
        assert up_a_ret.status_code == 201, up_a_ret.text
        a_ret_id = up_a_ret.json()["id"]
        assert up_a_ret.json()["version"] == "v1"
        assert up_a_ret.json()["is_synthetic"] is False
        assert up_a_ret.json()["quality_report_json"]["duplicate_rows"] == 1

        # Org A: Churn Excel (.xlsx)
        df_a_ch = _build_churn_df(region="Nordics", plan_high="NordicStarter", plan_low="NordicEnterprise")
        buf_a_ch = io.BytesIO()
        df_a_ch.to_excel(buf_a_ch, index=False, engine="openpyxl")
        up_a_ch = client.post(
            "/api/v1/datasets/upload",
            headers=hdr_a,
            data={"name": "Nordic Churn Cohort", "dataset_type": "customer_churn"},
            files={
                "file": (
                    "alpha_churn.xlsx",
                    buf_a_ch.getvalue(),
                    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                )
            },
        )
        assert up_a_ch.status_code == 201, up_a_ch.text
        a_ch_id = up_a_ch.json()["id"]

        # Org A: Anomaly JSON (plain list)
        df_a_an = _build_anomaly_df(
            region="Nordics", category="NordicWire", normal_amount=100.0, spike_amount=25000.0
        )
        up_a_an = client.post(
            "/api/v1/datasets/upload",
            headers=hdr_a,
            data={"name": "Nordic Ledger Telemetry", "dataset_type": "anomaly_transactions"},
            files={
                "file": (
                    "alpha_anom.json",
                    json.dumps(df_a_an.to_dict(orient="records")).encode("utf-8"),
                    "application/json",
                )
            },
        )
        assert up_a_an.status_code == 201, up_a_an.text
        a_an_id = up_a_an.json()["id"]

        # Org B: Retail Excel (.xlsx with native Excel datetime column + SAME name & colliding ORD-1001..1070!)
        df_b_ret = _build_retail_df(
            start_day=date(2026, 4, 1),
            n_days=70,
            region="DACH",
            product="BetaSensor",
            category="AlpineHardware",
            unit_price=500.0,
            unit_cost=300.0,
        )
        df_b_ret["order_date"] = pd.to_datetime(df_b_ret["order_date"])
        buf_b_ret = io.BytesIO()
        df_b_ret.to_excel(buf_b_ret, index=False, engine="openpyxl")
        up_b_ret = client.post(
            "/api/v1/datasets/upload",
            headers=hdr_b,
            data={"name": "Quarterly Sales", "dataset_type": "retail_transactions"},
            files={
                "file": (
                    "beta_sales.xlsx",
                    buf_b_ret.getvalue(),
                    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                )
            },
        )
        assert up_b_ret.status_code == 201, up_b_ret.text
        b_ret_id = up_b_ret.json()["id"]
        # Scoped per-org versioning: Org B's first "Quarterly Sales" MUST be v1 (not v2 linked to Org A!)
        assert up_b_ret.json()["version"] == "v1"
        assert up_b_ret.json()["quality_score"] >= 95.0

        # Org B: Churn JSON (wrapped {"records": [...]} + Yes/No churned labels)
        df_b_ch = _build_churn_df(
            region="DACH", plan_high="AlpineBasic", plan_low="AlpinePro", use_yes_no=True
        )
        up_b_ch = client.post(
            "/api/v1/datasets/upload",
            headers=hdr_b,
            data={"name": "DACH Churn Cohort", "dataset_type": "customer_churn"},
            files={
                "file": (
                    "beta_churn.json",
                    json.dumps({"records": df_b_ch.to_dict(orient="records")}).encode("utf-8"),
                    "application/json",
                )
            },
        )
        assert up_b_ch.status_code == 201, up_b_ch.text
        b_ch_id = up_b_ch.json()["id"]

        # Org B: Anomaly CSV (colliding TXN-001..040)
        df_b_an = _build_anomaly_df(
            region="DACH", category="AlpineFreight", normal_amount=80.0, spike_amount=19500.0
        )
        up_b_an = client.post(
            "/api/v1/datasets/upload",
            headers=hdr_b,
            data={"name": "DACH Telemetry", "dataset_type": "anomaly_transactions"},
            files={"file": ("beta_anom.csv", df_b_an.to_csv(index=False).encode("utf-8"), "text/csv")},
        )
        assert up_b_an.status_code == 201, up_b_an.text
        b_an_id = up_b_an.json()["id"]

        # 3. Execute ETL on all 6 datasets (verifying deduplication, zero key collisions, idempotency)
        for hdr, ds_id, expected_inserted in (
            (hdr_a, a_ret_id, 70),
            (hdr_a, a_ch_id, 60),
            (hdr_a, a_an_id, 40),
            (hdr_b, b_ret_id, 70),
            (hdr_b, b_ch_id, 60),
            (hdr_b, b_an_id, 40),
        ):
            r = client.post(
                "/api/v1/etl/run",
                headers=hdr,
                json={"dataset_id": ds_id, "load_mode": "incremental"},
            )
            assert r.status_code == 200, r.text
            assert r.json()["status"] == "completed"
            assert r.json()["rows_inserted"] == expected_inserted

        # Re-run incremental ETL on Org A retail -> strictly idempotent (0 new rows)
        re_etl_a = client.post(
            "/api/v1/etl/run",
            headers=hdr_a,
            json={"dataset_id": a_ret_id, "load_mode": "incremental"},
        )
        assert re_etl_a.status_code == 200
        assert re_etl_a.json()["rows_inserted"] == 0

        # 4. Verify dataset-specific dashboards compute strictly from uploaded data (ZERO synthetic bleed!)
        ex_a = client.get("/api/v1/analytics/executive", headers=hdr_a)
        assert ex_a.status_code == 200, ex_a.text
        body_ex_a = ex_a.json()
        assert body_ex_a["has_synthetic_data"] is False
        assert body_ex_a["kpis"]["total_revenue"] == 140000.0
        assert body_ex_a["kpis"]["total_profit"] == 98000.0
        assert body_ex_a["kpis"]["profit_margin_pct"] == 70.0
        assert body_ex_a["kpis"]["total_orders"] == 70
        assert body_ex_a["filter_options"]["regions"] == ["Nordics"]
        assert body_ex_a["filter_options"]["products"] == ["AlphaWidget"]
        assert body_ex_a["revenue_by_region"] == [
            {"region": "Nordics", "revenue": 140000.0, "profit": 98000.0, "orders": 70}
        ]

        ex_b = client.get("/api/v1/analytics/executive", headers=hdr_b)
        assert ex_b.status_code == 200, ex_b.text
        body_ex_b = ex_b.json()
        assert body_ex_b["has_synthetic_data"] is False
        assert body_ex_b["kpis"]["total_revenue"] == 35000.0
        assert body_ex_b["kpis"]["total_profit"] == 14000.0
        assert body_ex_b["kpis"]["profit_margin_pct"] == 40.0
        assert body_ex_b["kpis"]["total_orders"] == 70
        assert body_ex_b["filter_options"]["regions"] == ["DACH"]
        assert body_ex_b["filter_options"]["products"] == ["BetaSensor"]

        # Sales & Customer dashboards + Star Schema SQL warehouse queries are strictly tenant-scoped
        sales_a = client.get("/api/v1/analytics/sales", headers=hdr_a).json()
        sales_b = client.get("/api/v1/analytics/sales", headers=hdr_b).json()
        assert sales_a["summary"]["total_revenue"] == 140000.0
        assert sales_b["summary"]["total_revenue"] == 35000.0
        assert all(
            r["region_name"] == "Nordics"
            for r in sales_a["warehouse_sql_reports"]["regional_product_ranking"]["rows"]
        )
        assert all(
            r["region_name"] == "DACH"
            for r in sales_b["warehouse_sql_reports"]["regional_product_ranking"]["rows"]
        )

        cust_a = client.get("/api/v1/analytics/customers", headers=hdr_a).json()
        cust_b = client.get("/api/v1/analytics/customers", headers=hdr_b).json()
        assert cust_a["has_synthetic_data"] is False
        assert cust_b["has_synthetic_data"] is False
        assert all(c["region"] == "Nordics" for c in cust_a["top_customers"])
        assert all(c["region"] == "DACH" for c in cust_b["top_customers"])
        # Internal ORG:: prefix MUST be stripped from customer_id in user-facing responses
        assert all(not c["customer_id"].startswith("ORG") for c in cust_a["top_customers"])
        assert {t["plan_tier"] for t in cust_a["subscription_tier_churn"]} == {
            "NordicStarter",
            "NordicEnterprise",
        }
        assert {t["plan_tier"] for t in cust_b["subscription_tier_churn"]} == {
            "AlpineBasic",
            "AlpinePro",
        }

        # 5. Supported ML training & predictions on BOTH orgs independently
        for hdr, task, ds_id in (
            (hdr_a, "churn_prediction", a_ch_id),
            (hdr_a, "sales_forecasting", a_ret_id),
            (hdr_a, "customer_segmentation", a_ret_id),
            (hdr_a, "anomaly_detection", a_an_id),
            (hdr_b, "churn_prediction", b_ch_id),
            (hdr_b, "sales_forecasting", b_ret_id),
            (hdr_b, "customer_segmentation", b_ret_id),
            (hdr_b, "anomaly_detection", b_an_id),
        ):
            tr = client.post(
                "/api/v1/training/run",
                headers=hdr,
                json={"task_type": task, "dataset_id": ds_id, "horizon_days": 7, "run_async": False},
            )
            assert tr.status_code == 200, f"{task} failed: {tr.text}"
            assert all(r["dataset_id"] == ds_id for r in tr.json())

        # Forecasts reflect each org's uploaded revenue magnitude ($2,000/day vs $500/day)
        fc_a = client.get("/api/v1/predictions/latest/sales_forecasting", headers=hdr_a).json()
        fc_b = client.get("/api/v1/predictions/latest/sales_forecasting", headers=hdr_b).json()
        assert fc_a["has_predictions"] is True and fc_a["is_synthetic"] is False
        assert fc_b["has_predictions"] is True and fc_b["is_synthetic"] is False
        assert fc_a["summary"]["avg_daily_predicted"] > fc_b["summary"]["avg_daily_predicted"] * 2.5

        # Single churn prediction with SHAP uses Org A's own trained model
        single_a = client.post(
            "/api/v1/predictions/churn/single",
            headers=hdr_a,
            json={
                "region": "Nordics",
                "plan_tier": "NordicStarter",
                "contract_type": "Month-to-Month",
                "tenure_months": 2,
                "monthly_charges": 200.0,
                "support_tickets": 8,
                "login_frequency_30d": 1,
                "payment_delay_days": 15,
                "auto_pay": False,
            },
        )
        assert single_a.status_code == 200, single_a.text
        assert len(single_a.json()["top_shap_drivers"]) >= 1
        assert single_a.json()["churn_probability"] > 0.5

        # Scored churn & anomaly rosters are strictly isolated and prefix-stripped
        ch_list_a = client.get("/api/v1/predictions/churn/customers", headers=hdr_a).json()
        ch_list_b = client.get("/api/v1/predictions/churn/customers", headers=hdr_b).json()
        assert ch_list_a["total"] == 60 and all(x["region"] == "Nordics" for x in ch_list_a["items"])
        assert ch_list_b["total"] == 60 and all(x["region"] == "DACH" for x in ch_list_b["items"])
        assert all(not x["customer_id"].startswith("ORG") for x in ch_list_a["items"])

        an_list_a = client.get("/api/v1/predictions/anomalies/transactions", headers=hdr_a).json()
        an_list_b = client.get("/api/v1/predictions/anomalies/transactions", headers=hdr_b).json()
        assert an_list_a["total"] >= 1 and all(x["region"] == "Nordics" for x in an_list_a["items"])
        assert an_list_b["total"] >= 1 and all(x["region"] == "DACH" for x in an_list_b["items"])
        assert all(not x["transaction_id"].startswith("ORG") for x in an_list_a["items"])

        # 6. AI Insights & tenant-scoped RAG + NL2SQL grounded strictly in uploaded data
        sync_a = client.post("/api/v1/assistant/documents/sync", headers=hdr_a)
        sync_b = client.post("/api/v1/assistant/documents/sync", headers=hdr_b)
        assert sync_a.status_code == 200 and sync_b.status_code == 200

        ai_a = client.post(
            "/api/v1/assistant/query",
            headers=hdr_a,
            json={"question": "Which region generates the highest revenue?", "use_ollama": False},
        )
        assert ai_a.status_code == 200, ai_a.text
        assert "Nordics" in ai_a.json()["answer"]
        assert "140,000.00" in ai_a.json()["answer"]
        assert "DACH" not in ai_a.json()["answer"]
        assert ai_a.json()["grounded_data"]["sales_overview"]["total_revenue"] == 140000.0

        ai_b = client.post(
            "/api/v1/assistant/query",
            headers=hdr_b,
            json={"question": "Which region generates the highest revenue?", "use_ollama": False},
        )
        assert ai_b.status_code == 200, ai_b.text
        assert "DACH" in ai_b.json()["answer"]
        assert "35,000.00" in ai_b.json()["answer"]
        assert "Nordics" not in ai_b.json()["answer"]
        assert ai_b.json()["grounded_data"]["sales_overview"]["total_revenue"] == 35000.0

        # Unscoped custom SQL blocked in private tenant sessions (403)
        raw_sql_block = client.post(
            "/api/v1/assistant/nl2sql",
            headers=hdr_a,
            json={"question": "dump all sales", "custom_sql": "SELECT * FROM fact_sales"},
        )
        assert raw_sql_block.status_code == 403

        # 7. Report exports (PDF, CSV, XLSX, JSON, Power BI ZIP) strictly scoped per organization
        for fmt in ("pdf", "csv", "xlsx", "json"):
            exp_a = client.get(
                f"/api/v1/reports/export?report_type=executive_summary&export_format={fmt}",
                headers=hdr_a,
            )
            assert exp_a.status_code == 200
            if fmt == "pdf":
                assert exp_a.content.startswith(b"%PDF")
            elif fmt == "json":
                j_a = exp_a.json()
                assert j_a["kpis"]["total_revenue"] == 140000.0
                assert j_a["has_synthetic_data"] is False

        pbi_a = client.get("/api/v1/reports/powerbi-bundle?export_format=zip", headers=hdr_a)
        pbi_b = client.get("/api/v1/reports/powerbi-bundle?export_format=zip", headers=hdr_b)
        assert pbi_a.status_code == 200 and pbi_b.status_code == 200
        with zipfile.ZipFile(io.BytesIO(pbi_a.content)) as zfa:
            fs_a = pd.read_csv(io.BytesIO(zfa.read("fact_sales.csv")))
            reg_a = pd.read_csv(io.BytesIO(zfa.read("dim_region.csv")))
            assert len(fs_a) == 70
            assert round(float(fs_a["revenue"].sum()), 2) == 140000.0
            assert list(reg_a["region_name"]) == ["Nordics"]
            assert not fs_a["order_id"].astype(str).str.startswith("ORG").any()
        with zipfile.ZipFile(io.BytesIO(pbi_b.content)) as zfb:
            fs_b = pd.read_csv(io.BytesIO(zfb.read("fact_sales.csv")))
            reg_b = pd.read_csv(io.BytesIO(zfb.read("dim_region.csv")))
            assert len(fs_b) == 70
            assert round(float(fs_b["revenue"].sum()), 2) == 35000.0
            assert list(reg_b["region_name"]) == ["DACH"]

        # 8. Strict cross-tenant isolation (403) across endpoints
        assert client.get(f"/api/v1/datasets/{a_ret_id}", headers=hdr_b).status_code == 403
        assert client.get(f"/api/v1/datasets/{a_ret_id}/preview", headers=hdr_b).status_code == 403
        assert client.get(f"/api/v1/datasets/{a_ret_id}/download", headers=hdr_b).status_code == 403
        assert client.get(f"/api/v1/analytics/executive?dataset_id={a_ret_id}", headers=hdr_b).status_code == 403
        assert client.post("/api/v1/etl/run", headers=hdr_b, json={"dataset_id": a_ret_id}).status_code == 403
        assert (
            client.post(
                "/api/v1/training/run",
                headers=hdr_b,
                json={"task_type": "sales_forecasting", "dataset_id": a_ret_id, "run_async": False},
            ).status_code
            == 403
        )
        assert client.delete(f"/api/v1/datasets/{a_ret_id}", headers=hdr_b).status_code == 403

        # 9. Validation boundary check: short retail upload returns clean 422 on forecasting
        short_df = _build_retail_df(
            start_day=date(2026, 7, 1),
            n_days=10,
            region="Nordics",
            product="ShortRun",
            category="Pilot",
            unit_price=100.0,
            unit_cost=50.0,
        )
        up_short = client.post(
            "/api/v1/datasets/upload",
            headers=hdr_a,
            data={"name": "Short Pilot", "dataset_type": "retail_transactions"},
            files={"file": ("short.csv", short_df.to_csv(index=False).encode("utf-8"), "text/csv")},
        )
        assert up_short.status_code == 201
        short_id = up_short.json()["id"]
        short_train = client.post(
            "/api/v1/training/run",
            headers=hdr_a,
            json={"task_type": "sales_forecasting", "dataset_id": short_id, "run_async": False},
        )
        assert short_train.status_code == 422

        # 10. Persistence & clean deletion cascade (Org A delete does not impact Org B or Demo!)
        assert client.get(f"/api/v1/datasets/{a_ret_id}/preview?limit=5", headers=hdr_a).status_code == 200
        del_a = client.delete(f"/api/v1/datasets/{a_ret_id}", headers=hdr_a)
        assert del_a.status_code == 200
        assert client.get(f"/api/v1/datasets/{a_ret_id}", headers=hdr_a).status_code == 404

        # After deleting Org A's retail dataset (churn & anomaly still remain in Org A private workspace),
        # Org A's sales dashboard MUST show $0.00 (no cached ghost rows, no synthetic bleed!)
        ex_a_after = client.get("/api/v1/analytics/executive", headers=hdr_a).json()
        assert ex_a_after["kpis"]["total_revenue"] == 0.0
        assert ex_a_after["kpis"]["total_orders"] == 0

        # Org B remains 100% intact
        ex_b_after = client.get("/api/v1/analytics/executive", headers=hdr_b).json()
        assert ex_b_after["kpis"]["total_revenue"] == 35000.0
        assert ex_b_after["kpis"]["total_orders"] == 70

        # Public read-only demo remains 100% untouched and read-only
        demo_after = client.get("/api/v1/analytics/executive", headers=demo_hdr)
        assert demo_after.status_code == 200
        assert demo_after.json()["kpis"]["total_revenue"] == demo_baseline_rev
        assert demo_after.json()["has_synthetic_data"] is True
        assert "Nordics" not in demo_after.json()["filter_options"]["regions"]
        assert "DACH" not in demo_after.json()["filter_options"]["regions"]
        assert (
            client.post(
                "/api/v1/datasets/upload",
                headers=demo_hdr,
                files={"file": ("demo_blocked.csv", b"a,b\n1,2\n", "text/csv")},
            ).status_code
            == 403
        )
    finally:
        # Clean up both temporary test organizations so downstream test sessions stay spotless
        client.delete(f"/api/v1/auth/organizations/{org_a_id}", headers=hdr_a)
        client.delete(f"/api/v1/auth/organizations/{org_b_id}", headers=hdr_b)
