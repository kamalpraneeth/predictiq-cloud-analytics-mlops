"""Measure actual API request latencies (p50, p95) using FastAPI TestClient."""

import statistics
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT))

from fastapi.testclient import TestClient  # noqa: E402
from app.main import app  # noqa: E402


def percentile(sorted_vals, pct: float) -> float:
    idx = min(len(sorted_vals) - 1, max(0, int(round((pct / 100.0) * (len(sorted_vals) - 1)))))
    return round(sorted_vals[idx] * 1000.0, 2)


def main() -> None:
    with TestClient(app) as client:
        login_res = client.post(
            "/api/v1/auth/login",
            json={"email": "admin@predictiq.ai", "password": "PredictIQ#Admin2026"},
        )
        login_res.raise_for_status()
        token = login_res.json()["access_token"]
        headers = {"Authorization": f"Bearer {token}"}

        endpoints = [
            ("GET", "/api/v1/health", None),
            ("GET", "/api/v1/analytics/executive", None),
            ("GET", "/api/v1/analytics/sales", None),
            ("GET", "/api/v1/predictions/latest/churn_prediction", None),
            ("POST", "/api/v1/predictions/churn/single", {
                "contract_type": "Month-to-Month",
                "tenure_months": 6,
                "monthly_charges": 180,
                "support_tickets": 4,
                "login_frequency_30d": 5,
                "payment_delay_days": 10,
                "auto_pay": False,
            }),
        ]

        print("API Latency Benchmark (20 iterations per endpoint, local SQLite + TestClient):")
        for method, path, body in endpoints:
            # Warmup
            if method == "GET":
                client.get(path, headers=headers)
            else:
                client.post(path, headers=headers, json=body)

            timings = []
            for _ in range(20):
                t0 = time.perf_counter()
                res = (
                    client.get(path, headers=headers)
                    if method == "GET"
                    else client.post(path, headers=headers, json=body)
                )
                elapsed = time.perf_counter() - t0
                assert res.status_code == 200, f"{path} failed: {res.status_code}"
                timings.append(elapsed)

            timings.sort()
            p50 = round(statistics.median(timings) * 1000.0, 2)
            p95 = percentile(timings, 95)
            print(f"  {method:4s} {path:48s} p50={p50:6.2f} ms | p95={p95:6.2f} ms")


if __name__ == "__main__":
    main()
