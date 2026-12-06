# PredictIQ Performance, Memory Stability & Load Benchmarks

**Release Version:** `2.0.0` (Phase 17 Synchronized Memory Accounting & Post-Cutover Live Benchmarks)  
**Verification Date:** `2026-12-06`  
**Target Environment:** Render Free Docker Web Service (`Python 3.12.16`, `512 MB RAM`, `0.1 vCPU`) + Neon Free PostgreSQL 16 (`predictiq_app` + `predictiq_mlflow` + `predictiq-storage`, `aws-us-east-2`) + Groq Free Tier (`openai/gpt-oss-120b`)  
**CI Container Smoke Gate:** Run `47663692878` (`docker-compose-validate`, `7m 22s`, `--memory=512m` PASS, Trivy `0 CRITICAL / 0 HIGH`)

---

## 1. Synchronized Kernel Memory Accounting (Explaining Process RSS vs Container cgroup Memory)

`GET /api/v1/system/health` samples `/proc/self/status` (`VmRSS`, `RssAnon`, `RssFile`, `RssShmem`), `/proc/self/smaps_rollup` (`PSS`, `USS`), and cgroup v2 (`memory.current`, `memory.peak`, `memory.max`, `memory.stat`) in one atomic snapshot (`_read_synchronized_memory_snapshot()`):

| Metric | Live Post-Cutover Sustained (`render_stability_v3.json`, Round 3) | Live 5-Domain Groq LLM Workload (`live_groq_production_eval.json`) | Kernel Accounting Explanation |
| :--- | :---: | :---: | :--- |
| **`process_rss_mb` (`VmRSS`)** | **`351.8 MB`** (`351.7 -> 351.8 MB` plateau) | **`180.6 MB`** | Total resident pages mapped into the Python process (`RssAnon + RssFile + RssShmem`) |
| **`process_pss_mb` / `process_uss_mb`** | `346.0 MB` / `343.2 MB` | — | Proportional / Unique Set Size |
| **`process_rss_anon_mb`** | **`240.9 MB`** | — | Private process heap / anonymous pages |
| **`cgroup_anon_mb`** | **`240.9 MB`** *(exact 1:1 match)* | — | Anonymous heap charged to the container cgroup — **matches `process_rss_anon_mb` identically (`0.0 MB` discrepancy)** |
| **`process_rss_file_mb` vs `cgroup_file_mb`** | `110.9 MB` vs `18.1 MB` (`+82.0 MB` delta) | — | Read-only shared base-image / overlayfs binary pages (`.so`, Python stdlib, C extensions) mapped into `VmRSS` but charged outside this container's clean cgroup page cache |
| **`container_memory_mb` (`cgroup memory.current`)** | **`269.8 MB`** (`270.3 MB` peak / `512.0 MB` = **`52.8%`**) | **`143.8 MB`** (`144.3 MB` peak / `512.0 MB` = **`28.2%`**) | True container OOM-kill numerator on Render's `512 MB` limit — well below `< 400 MB` target |

---

## 2. Live Render Production Stability Benchmarks (`v2.0.0`, `2026-12-06`)

### A. Sustained Post-Cutover Mixed Workload (`docs/render_stability_v3.json` — `predictiq_app` + `predictiq_mlflow` + `predictiq-storage`)
Executed via `scripts/verify_production_stability.py --rounds 3 --pace-seconds 1.0` across 8 mixed endpoints (Executive/Sales/Customers BI, Churn+SHAP, AI Assistant, Executive PDF, Power BI ZIP, Power BI `.pbix`):
- **Total Requests / Errors:** **`24 / 24` (`0` errors, `100.0%` HTTP 200)**
- **Latency (WAN HTTPS on `0.1 vCPU`):** `p50 = 2,479.1 ms`, `p95 = 3,905.2 ms`, `max = 4,928.5 ms`
- **Zero-Leak Memory Stabilization:** Round 1 `343.1 MB` RSS (`261.1 MB` cgroup) -> Round 2 `351.7 MB` RSS (`269.6 MB` cgroup) -> Round 3 **`351.8 MB` RSS (`269.8 MB` cgroup, `270.3 MB` peak / `512.0 MB`)** (`+0.1 MB` drift across steady-state rounds)
- **Database Pool Health:** `QueuePool(size=5, checkedin=1, checkedout=1, overflow=-3)` — zero connection leaks; transparent `pool_pre_ping=True` recovery verified immediately after `predictiq_owner` password rotation dropped compute connections.

### B. Live 5-Domain Groq Cloud LLM Workload (`docs/live_groq_production_eval.json` — Commit `eed1e62`)
- **Requests:** `5 / 5` live Groq `openai/gpt-oss-120b` (`is_real_llm=true`) + `3 / 3` firewall blocks + `1` `429` rate-limit check + `3` NL2SQL checks (`0` 5xx errors).
- **End-to-End Live LLM Latency:** `p50 = 2,923.3 ms`, `mean = 3,027.1 ms`, `max = 3,416.0 ms`.
- **Token Consumption:** `6,105` prompt + `1,480` completion = `7,585` total (`1,517` avg/query; fits within Groq's free `8,000 TPM`).
- **Memory Impact:** `164.3 -> 180.6 MB` RSS / **`135.4 -> 143.8 MB` cgroup (`144.3 MB` peak / `512 MB`)**.

### C. Pre-Cutover 5-Round Sustained Baseline (`docs/render_stability_v2.json`)
- **`40 / 40` requests (`0` errors)**, `p50 = 1,893.8 ms`, `p95 = 3,510.3 ms`, steady plateau `290.7 -> 291.0 MB` RSS / `208.4 -> 208.6 MB` cgroup (`209.2 MB` peak / `512 MB`), down **`-40.1%`** from historical `485.9 MB` baseline.

---

## 3. CI 512 MB Docker Gate, Local HTTP Concurrency & Frontend Bundles

- **CI 512 MB Memory-Capped Docker Gate (`docker-compose-validate`, Run `47663692878`):** `docker run --memory=512m ... predictiq-production:ci` + `verify_container_smoke.py --concurrency 8 --sustained-loops 3 --max-rss-mb 400` -> **PASS** (`0` OOM kills, `0` errors).
- **Local Single-Worker `uvicorn` Concurrency (`docs/perf_optimized.json`):** `GET /api/v1/analytics/executive` (`c=20`): `p95` improved **`18,353.60 ms -> 86.24 ms`** (`299.79 RPS`, `0.0%` errors); `GET /api/v1/analytics/sales` (`c=20`): **`14,725.46 ms -> 168.98 ms`** (`200.47 RPS`).
- **Frontend Production Bundle (`vite build`, `2026-12-06`):** `dist/assets/index-*.js` **`44.52 kB` (`12.19 kB` gzip)** via `React.lazy()` across 16 route chunks (`3.17–13.41 kB` each) + lazy `vendor-plotly` (`1,468.65 kB` gzip loaded only on Plotly pages).
- **Backup & Isolated Restoration (`scripts/backup_restore_db.py`):** Gzipped snapshot (`258.6 KB`, `12.3x` compression, SHA-256 verified) restored cleanly to isolated DB (`20` tables, `8,336 / 8,336` rows exact); Neon copy-on-write branch `staging-verify` (`br-old-mud-bdzkwjcx`) verified preserving all `4,364` `fact_sales` rows.
