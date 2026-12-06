"""End-to-end production HTTP & concurrency smoke verifier for Docker CI and live Cloud deployments."""

from __future__ import annotations

import argparse
import concurrent.futures
import json
import sys
import time
import urllib.error
import urllib.request
from typing import Any, Dict, List, Optional, Tuple

FRONTEND_ROUTES = (
    "/login",
    "/",
    "/datasets",
    "/etl",
    "/analytics/sales",
    "/analytics/customers",
    "/churn",
    "/forecasting",
    "/segmentation",
    "/anomalies",
    "/training",
    "/registry",
    "/monitoring",
    "/assistant",
    "/reports",
    "/system-health",
    "/settings",
)


def _http_call(
    base_url: str,
    path: str,
    *,
    method: str = "GET",
    token: Optional[str] = None,
    payload: Optional[Dict[str, Any]] = None,
    timeout: float = 30.0,
) -> Tuple[int, Dict[str, str], bytes, float]:
    url = f"{base_url.rstrip('/')}{path}"
    headers: Dict[str, str] = {"Accept": "application/json, text/html, */*"}
    data: Optional[bytes] = None
    if token:
        headers["Authorization"] = f"Bearer {token}"
    if payload is not None:
        headers["Content-Type"] = "application/json"
        data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    t0 = time.perf_counter()
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:  # noqa: S310
            body = resp.read()
            resp_headers = {k.lower(): v for k, v in resp.headers.items()}
            return resp.status, resp_headers, body, (time.perf_counter() - t0) * 1000.0
    except urllib.error.HTTPError as err:
        body = err.read()
        resp_headers = {k.lower(): v for k, v in err.headers.items()}
        return err.code, resp_headers, body, (time.perf_counter() - t0) * 1000.0


def verify_production_smoke(
    base_url: str, concurrency: int, max_rss_mb: float, sustained_loops: int = 1
) -> None:
    """Verify health, security headers, 16 SPA routes, ML/SHAP, AI assistant, Power BI, concurrency, and sustained RAM."""
    status, headers, body, _ = _http_call(base_url, "/api/v1/health")
    assert status == 200, f"/api/v1/health returned {status}: {body[:200]!r}"
    assert headers.get("x-content-type-options") == "nosniff", f"Missing nosniff header: {headers}"
    assert headers.get("x-frame-options") in {"DENY", "SAMEORIGIN"}, f"Missing X-Frame-Options: {headers}"

    r_status, _, r_body, _ = _http_call(base_url, "/api/v1/health/ready")
    assert r_status == 200, f"/api/v1/health/ready returned {r_status}: {r_body[:200]!r}"

    # Verify all 16 frontend SPA routes resolve cleanly
    for route in FRONTEND_ROUTES:
        s, _, html, _ = _http_call(base_url, route)
        assert s == 200 and b"<div id=\"root\"" in html, f"SPA route {route} failed ({s})"
    print(f"[smoke] Verified all {len(FRONTEND_ROUTES)} SPA routes return HTTP 200.")

    # Verify fail-closed 401 before auth
    unauth_s, _, _, _ = _http_call(base_url, "/api/v1/analytics/executive")
    assert unauth_s == 401, f"Expected 401 unauthenticated, got {unauth_s}"

    # Authenticate via Interactive Product Demo (Read-Only)
    demo_s, _, demo_body, _ = _http_call(base_url, "/api/v1/auth/demo", method="POST")
    assert demo_s == 200, f"POST /api/v1/auth/demo failed ({demo_s}): {demo_body[:200]!r}"
    demo_json = json.loads(demo_body)
    token = demo_json["access_token"]
    assert demo_json["user"]["role"] == "viewer", f"Unexpected demo role: {demo_json['user']}"

    # Verify demo viewer RBAC guard blocks mutations cleanly
    rbac_s, _, _, _ = _http_call(
        base_url,
        "/api/v1/training/run",
        method="POST",
        token=token,
        payload={"task_type": "churn_prediction"},
    )
    assert rbac_s == 403, f"Expected 403 for demo viewer training mutation, got {rbac_s}"

    # Executive, Sales & Customer BI analytics reconciliation (guards SQL dialect compatibility)
    exec_s, _, exec_body, _ = _http_call(base_url, "/api/v1/analytics/executive", token=token)
    assert exec_s == 200, f"/analytics/executive failed ({exec_s})"
    exec_json = json.loads(exec_body)
    assert exec_json["kpis"]["total_revenue"] > 0, "Executive total_revenue must be > 0"

    sales_s, _, sales_body, _ = _http_call(base_url, "/api/v1/analytics/sales", token=token)
    assert sales_s == 200, f"/analytics/sales failed ({sales_s}): {sales_body[:200]!r}"
    assert json.loads(sales_body)["warehouse_sql_reports"], "Sales SQL warehouse reports missing"

    cust_s, _, cust_body, _ = _http_call(base_url, "/api/v1/analytics/customers", token=token)
    assert cust_s == 200, f"/analytics/customers failed ({cust_s}): {cust_body[:200]!r}"
    assert json.loads(cust_body)["cohort_retention"], "Customer cohort retention missing"

    # Dataset listing + preview (verifies ephemeral storage resilience)
    ds_s, _, ds_body, _ = _http_call(base_url, "/api/v1/datasets", token=token)
    assert ds_s == 200
    datasets = json.loads(ds_body)
    assert len(datasets) >= 3, f"Expected >= 3 datasets, found {len(datasets)}"
    prev_s, _, prev_body, _ = _http_call(
        base_url, f"/api/v1/datasets/{datasets[0]['id']}/preview?limit=5", token=token
    )
    assert prev_s == 200 and len(json.loads(prev_body)["rows"]) > 0, "Dataset preview failed"

    # Verify all 4 ML pipeline endpoints return predictions + champions
    for task in ("churn_prediction", "sales_forecasting", "customer_segmentation", "anomaly_detection"):
        ml_s, _, ml_body, _ = _http_call(base_url, f"/api/v1/predictions/latest/{task}", token=token)
        assert ml_s == 200, f"ML task {task} failed ({ml_s})"
        ml_json = json.loads(ml_body)
        assert ml_json["has_predictions"] and ml_json["champion_model"], f"Incomplete ML output for {task}"

    # Live Churn Inference + SHAP Explainability
    churn_payload = {
        "region": "North America",
        "plan_tier": "Enterprise",
        "contract_type": "Month-to-Month",
        "payment_method": "Electronic Check",
        "tenure_months": 4,
        "monthly_charges": 240.0,
        "support_tickets": 5,
        "login_frequency_30d": 3,
        "payment_delay_days": 14,
        "auto_pay": False,
    }
    ch_s, _, ch_body, ch_ms = _http_call(
        base_url, "/api/v1/predictions/churn/single", method="POST", token=token, payload=churn_payload
    )
    assert ch_s == 200, f"/predictions/churn/single failed ({ch_s}): {ch_body[:200]!r}"
    ch_json = json.loads(ch_body)
    assert len(ch_json.get("top_shap_drivers", [])) > 0, "Missing SHAP explanation drivers"

    # Grounded AI Business Assistant
    ai_s, _, ai_body, ai_ms = _http_call(
        base_url,
        "/api/v1/assistant/query",
        method="POST",
        token=token,
        payload={"question": "Which region generates the highest revenue?", "use_ollama": False},
    )
    assert ai_s == 200 and len(json.loads(ai_body)["answer"]) > 20, f"AI assistant failed ({ai_s})"

    # Power BI Native Report (.pbix), ZIP bundle, screenshot PNG, PDF executive report
    pbix_s, _, pbix_b, _ = _http_call(base_url, "/api/v1/reports/powerbi-pbix", token=token)
    assert pbix_s == 200 and pbix_b.startswith(b"PK") and len(pbix_b) > 100_000, "Invalid .pbix response"

    zip_s, _, zip_b, _ = _http_call(base_url, "/api/v1/reports/powerbi-bundle?export_format=zip", token=token)
    assert zip_s == 200 and zip_b.startswith(b"PK"), "Invalid Power BI ZIP bundle"

    png_s, _, png_b, _ = _http_call(
        base_url, "/api/v1/reports/powerbi-screenshot/01_executive_overview.png", token=token
    )
    assert png_s == 200 and png_b.startswith(b"\x89PNG"), "Invalid Power BI PNG screenshot"

    pdf_s, _, pdf_b, _ = _http_call(
        base_url, "/api/v1/reports/export?report_type=executive_summary&export_format=pdf", token=token
    )
    assert pdf_s == 200 and pdf_b.startswith(b"%PDF"), "Invalid executive PDF report"
    print(f"[smoke] Core API/ML/SHAP ({ch_ms:.1f}ms), AI ({ai_ms:.1f}ms), and Power BI downloads OK.")

    # Concurrent request burst + sustained mixed-workload endurance verification
    workload = [
        ("GET", "/api/v1/analytics/executive", None),
        ("GET", "/api/v1/analytics/sales", None),
        ("POST", "/api/v1/predictions/churn/single", churn_payload),
        ("POST", "/api/v1/assistant/query", {"question": "Which trained model performs best?", "use_ollama": False}),
        ("GET", "/api/v1/reports/powerbi-bundle?export_format=zip", None),
        ("GET", "/api/v1/reports/powerbi-bundle?export_format=xlsx", None),
        ("GET", "/api/v1/reports/export?report_type=executive_summary&export_format=pdf", None),
        ("GET", "/api/v1/reports/powerbi-pbix", None),
    ] * max(1, (concurrency * 2) // 8)

    latencies: List[float] = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=concurrency) as pool:
        for loop_idx in range(max(1, sustained_loops)):
            futs = [
                pool.submit(_http_call, base_url, path, method=m, token=token, payload=p)
                for m, path, p in workload
            ]
            for fut in concurrent.futures.as_completed(futs):
                cs, _, cbody, cms = fut.result()
                assert cs == 200, f"Loop {loop_idx + 1} request failed with status {cs}: {cbody[:150]!r}"
                latencies.append(cms)

    sys_s, _, sys_body, _ = _http_call(base_url, "/api/v1/system/health", token=token)
    assert sys_s == 200, f"/system/health failed ({sys_s})"
    sys_json = json.loads(sys_body)
    rss_mb = sys_json.get("process_rss_mb")
    container_mb = sys_json.get("container_memory_mb")
    container_peak_mb = sys_json.get("container_memory_peak_mb")
    if rss_mb is not None and rss_mb > max_rss_mb:
        raise AssertionError(f"Process RSS {rss_mb} MB exceeds max limit {max_rss_mb} MB")
    if container_mb is not None and container_mb > max_rss_mb:
        raise AssertionError(f"Container memory {container_mb} MB exceeds max limit {max_rss_mb} MB")

    latencies.sort()
    p95 = latencies[min(len(latencies) - 1, int(len(latencies) * 0.95))]
    print(
        f"[smoke] Sustained load OK ({len(latencies)}/{len(latencies)} passed, loops={sustained_loops}, "
        f"concurrency={concurrency}, p95={p95:.1f}ms, process_rss_mb={rss_mb} MB, "
        f"container_memory_mb={container_mb} MB, container_peak_mb={container_peak_mb} MB, limit={max_rss_mb} MB)."
    )


def main() -> int:
    parser = argparse.ArgumentParser(description="Verify running PredictIQ container or cloud deployment.")
    parser.add_argument("--base-url", default="http://127.0.0.1:10000")
    parser.add_argument("--concurrency", type=int, default=8)
    parser.add_argument("--max-rss-mb", type=float, default=400.0)
    parser.add_argument("--sustained-loops", type=int, default=1)
    args = parser.parse_args()
    verify_production_smoke(args.base_url, args.concurrency, args.max_rss_mb, args.sustained_loops)
    return 0


if __name__ == "__main__":
    sys.exit(main())
