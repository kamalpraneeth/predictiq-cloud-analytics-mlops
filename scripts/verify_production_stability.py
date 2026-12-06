"""Rate-limited production stability & synchronized RSS/PSS/USS/cgroup memory sampler."""

from __future__ import annotations

import argparse
import json
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple


def _call(
    base_url: str,
    path: str,
    *,
    method: str = "GET",
    token: Optional[str] = None,
    payload: Optional[Dict[str, Any]] = None,
    timeout: float = 35.0,
) -> Tuple[int, bytes, float]:
    url = f"{base_url.rstrip('/')}{path}"
    headers = {"Accept": "application/json", "User-Agent": "PredictIQ-StabilityProbe/2.0"}
    data = None
    if token:
        headers["Authorization"] = f"Bearer {token}"
    if payload is not None:
        headers["Content-Type"] = "application/json"
        data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    t0 = time.perf_counter()
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:  # noqa: S310
            return resp.status, resp.read(), round((time.perf_counter() - t0) * 1000.0, 1)
    except urllib.error.HTTPError as err:
        return err.code, err.read(), round((time.perf_counter() - t0) * 1000.0, 1)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-url", default="https://predictiq-cloud-analytics.onrender.com")
    parser.add_argument("--rounds", type=int, default=5)
    parser.add_argument("--pace-seconds", type=float, default=1.0)
    parser.add_argument("--max-rss-mb", type=float, default=400.0)
    parser.add_argument("--output", default=None)
    args = parser.parse_args()

    # Wake / cold-start readiness check with retry
    cold_start_ms = 0.0
    t_wake = time.perf_counter()
    for attempt in range(8):
        s, _, ms = _call(args.base_url, "/api/v1/health/ready", timeout=35.0)
        if s == 200:
            cold_start_ms = round((time.perf_counter() - t_wake) * 1000.0, 1)
            break
        time.sleep(5.0)
    else:
        raise RuntimeError("Target service failed to reach /api/v1/health/ready=200")

    ds, dbody, _ = _call(args.base_url, "/api/v1/auth/demo", method="POST")
    assert ds == 200, f"Demo auth failed: {ds}"
    token = json.loads(dbody)["access_token"]

    churn_payload = {
        "contract_type": "Month-to-Month",
        "tenure_months": 4,
        "monthly_charges": 210.0,
        "support_tickets": 5,
        "login_frequency_30d": 3,
        "payment_delay_days": 12,
        "auto_pay": False,
    }
    endpoints = [
        ("GET", "/api/v1/analytics/executive", None),
        ("GET", "/api/v1/analytics/sales", None),
        ("GET", "/api/v1/analytics/customers", None),
        ("POST", "/api/v1/predictions/churn/single", churn_payload),
        ("POST", "/api/v1/assistant/query", {"question": "Which region generates the highest revenue?", "use_ollama": True}),
        ("GET", "/api/v1/reports/export?report_type=executive_summary&export_format=pdf", None),
        ("GET", "/api/v1/reports/powerbi-bundle?export_format=zip", None),
        ("GET", "/api/v1/reports/powerbi-pbix", None),
    ]

    samples: List[Dict[str, Any]] = []
    latencies: List[float] = []
    errors = 0
    total_reqs = 0
    last_ai_meta: Dict[str, Any] = {}

    for r in range(args.rounds):
        for method, path, payload in endpoints:
            code, body, ms = _call(args.base_url, path, method=method, token=token, payload=payload)
            total_reqs += 1
            latencies.append(ms)
            if code != 200:
                errors += 1
            elif path == "/api/v1/assistant/query":
                aj = json.loads(body)
                last_ai_meta = {
                    "is_real_llm": aj.get("is_real_llm"),
                    "provider": aj.get("provider"),
                    "model": aj.get("model"),
                    "deployment_scope": aj.get("deployment_scope"),
                    "citations": len(aj.get("citations") or []),
                    "hallucination_risk": (aj.get("hallucination_eval") or {}).get("hallucination_risk"),
                }
            time.sleep(args.pace_seconds)

        hs, hbody, _ = _call(args.base_url, "/api/v1/system/health", token=token)
        assert hs == 200
        hj = json.loads(hbody)
        ma = hj.get("memory_accounting") or {}
        samples.append(
            {
                "round": r + 1,
                "sampled_at": ma.get("sampled_at") or hj.get("timestamp"),
                "process_rss_mb": hj.get("process_rss_mb"),
                "process_pss_mb": ma.get("process_pss_mb"),
                "process_uss_mb": ma.get("process_uss_mb"),
                "process_rss_anon_mb": ma.get("process_rss_anon_mb"),
                "process_rss_file_mb": ma.get("process_rss_file_mb"),
                "container_memory_mb": hj.get("container_memory_mb"),
                "container_memory_peak_mb": hj.get("container_memory_peak_mb"),
                "cgroup_anon_mb": ma.get("cgroup_anon_mb"),
                "cgroup_file_mb": ma.get("cgroup_file_mb"),
                "rss_minus_cgroup_mb": ma.get("rss_minus_cgroup_mb"),
                "db_pool": hj.get("database_pool"),
                "storage": hj.get("storage"),
                "email": hj.get("email"),
            }
        )

    latencies.sort()
    p50 = latencies[len(latencies) // 2] if latencies else 0.0
    p95 = latencies[min(len(latencies) - 1, int(len(latencies) * 0.95))] if latencies else 0.0
    max_rss = max((s["process_rss_mb"] or 0.0) for s in samples)
    max_cg = max((s["container_memory_mb"] or 0.0) for s in samples)

    report = {
        "verified_at_utc": datetime.now(timezone.utc).isoformat(),
        "base_url": args.base_url,
        "cold_start_ready_ms": cold_start_ms,
        "rounds": args.rounds,
        "pace_seconds": args.pace_seconds,
        "total_requests": total_reqs,
        "errors": errors,
        "latency_ms": {"p50": p50, "p95": p95, "max": max(latencies) if latencies else 0.0},
        "memory_peak": {
            "max_process_rss_mb": max_rss,
            "max_container_memory_mb": max_cg,
            "limit_mb": args.max_rss_mb,
            "within_target": (max_rss <= args.max_rss_mb and max_cg <= args.max_rss_mb),
        },
        "assistant_runtime": last_ai_meta,
        "synchronized_samples": samples,
    }
    out = json.dumps(report, indent=2)
    if args.output:
        Path(args.output).write_text(out, encoding="utf-8")
    print(out)
    assert errors == 0, f"Observed {errors} errors during rate-limited stability test"
    assert report["memory_peak"]["within_target"], f"Memory exceeded {args.max_rss_mb} MB limit"
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
