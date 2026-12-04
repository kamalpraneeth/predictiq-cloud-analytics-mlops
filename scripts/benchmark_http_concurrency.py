"""Live HTTP load & concurrency benchmark against running FastAPI/Uvicorn server."""

import argparse
import asyncio
import json
import statistics
import time
from pathlib import Path
from typing import Any, Dict, List

import httpx

DEFAULT_BASE_URL = "http://127.0.0.1:8000"


def pct(sorted_ms: List[float], p: float) -> float:
    if not sorted_ms:
        return 0.0
    idx = min(len(sorted_ms) - 1, max(0, int(round((p / 100.0) * (len(sorted_ms) - 1)))))
    return round(sorted_ms[idx], 2)


async def _run_batch(
    client: httpx.AsyncClient,
    method: str,
    path: str,
    headers: Dict[str, str],
    body: Dict[str, Any] | None,
    concurrency: int,
    total_requests: int,
) -> Dict[str, Any]:
    sem = asyncio.Semaphore(concurrency)
    latencies_ms: List[float] = []
    errors = 0

    async def one_call() -> None:
        nonlocal errors
        async with sem:
            t0 = time.perf_counter()
            try:
                if method == "GET":
                    resp = await client.get(path, headers=headers)
                else:
                    resp = await client.post(path, headers=headers, json=body)
                if resp.status_code >= 400:
                    errors += 1
            except Exception:
                errors += 1
            latencies_ms.append((time.perf_counter() - t0) * 1000.0)

    t_start = time.perf_counter()
    await asyncio.gather(*(one_call() for _ in range(total_requests)))
    wall_sec = max(time.perf_counter() - t_start, 1e-6)

    latencies_ms.sort()
    return {
        "concurrency": concurrency,
        "requests": total_requests,
        "p50_ms": round(statistics.median(latencies_ms), 2) if latencies_ms else 0.0,
        "p95_ms": pct(latencies_ms, 95),
        "p99_ms": pct(latencies_ms, 99),
        "throughput_rps": round(total_requests / wall_sec, 2),
        "error_rate_pct": round((errors / total_requests) * 100.0, 2),
    }


async def run_benchmark(base_url: str, label: str) -> Dict[str, Any]:
    timeout = httpx.Timeout(20.0)
    limits = httpx.Limits(max_connections=40, max_keepalive_connections=40)
    async with httpx.AsyncClient(base_url=base_url, timeout=timeout, limits=limits) as client:
        login = await client.post(
            "/api/v1/auth/login",
            json={"email": "admin@predictiq.ai", "password": "PredictIQ#Admin2026"},
        )
        login.raise_for_status()
        headers = {"Authorization": f"Bearer {login.json()['access_token']}"}

        targets = [
            ("GET", "/api/v1/health", None),
            ("GET", "/api/v1/analytics/executive", None),
            ("GET", "/api/v1/analytics/sales", None),
            ("GET", "/api/v1/predictions/latest/churn_prediction", None),
            (
                "POST",
                "/api/v1/predictions/churn/single",
                {
                    "contract_type": "Month-to-Month",
                    "tenure_months": 6,
                    "monthly_charges": 180,
                    "support_tickets": 4,
                    "login_frequency_30d": 5,
                    "payment_delay_days": 10,
                    "auto_pay": False,
                },
            ),
        ]

        results: Dict[str, List[Dict[str, Any]]] = {}
        for method, path, body in targets:
            # Warmup
            await (client.get(path, headers=headers) if method == "GET" else client.post(path, headers=headers, json=body))
            key = f"{method} {path}"
            results[key] = []
            for conc in (1, 5, 10, 20):
                n_req = 40 if conc < 20 else 60
                res = await _run_batch(client, method, path, headers, body, conc, n_req)
                results[key].append(res)

    return {"label": label, "base_url": base_url, "endpoints": results}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-url", default=DEFAULT_BASE_URL)
    parser.add_argument("--label", default="baseline")
    parser.add_argument("--out", default="")
    args = parser.parse_args()

    out = asyncio.run(run_benchmark(args.base_url, args.label))
    if args.out:
        p = Path(args.out)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(out, indent=2), encoding="utf-8")
    print(json.dumps(out, indent=2))


if __name__ == "__main__":
    main()
