# PredictIQ Performance, Memory Stability & Load Benchmarks

**Release Version:** `2.0.0`  
**Verification Date:** `2026-12-06`  
**Target Environment:** Render Free Docker Web Service (`512 MB RAM`, `0.1 vCPU`) + Neon Free PostgreSQL 16 (`aws-us-east-2`)  
**CI Container Smoke Gate:** Run `47636782973` (`docker-compose-validate`, job `146042796284`)

---

## 1. Memory Stability Investigation & Optimization (`485.9 MB -> 305.8 MB RSS / 232.7 MB Container RAM`)

### Root Cause of Historical `485.9 MB` RSS Baseline
Investigation of the prior `485.9 MB` RSS peak on Render's `512 MB` container limit identified four primary contributors:
1. Eager top-level imports of `shap`, `numba`, `llvmlite`, `scipy`, `scikit-learn`, `xgboost`, `pandera`, and `reportlab` during FastAPI boot (~150+ MB resident immediately).
2. Unbounded in-memory caches for analytics payloads, ML pipelines, and SHAP explainers.
3. Full-table ORM object hydration into memory when generating 9-sheet Power BI `.xlsx` workbooks (`pandas.ExcelWriter` default mode).
4. Unconstrained concurrent heavy requests (multiple simultaneous PDF/XLSX exports and SHAP scoring calls spiking RSS concurrently).

### Implemented Production Optimizations (Zero Accuracy or Feature Loss)
- **Exact NumPy Interventional Linear SHAP (`ml_pipelines/explainability.py`):** Eliminates runtime `shap`/`numba`/`llvmlite` overhead for linear champions while matching `shap.LinearExplainer` to `< 1e-4` tolerance (proven by `test_linear_shap_matches_shap_linear_explainer`).
- **Lazy Module Loading:** Heavy scientific and export packages load strictly on first invocation; `MALLOC_ARENA_MAX=2` and `OMP_NUM_THREADS=1` cap glibc heap arena fragmentation and OpenMP thread pools.
- **Bounded Caches & Concurrency Guardrails:** `_ANALYTICS_CACHE_MAX_ENTRIES=24`, `_EXPLAINER_CACHE_MAX=8`, `_PIPELINE_CACHE_MAX=4`, and `MAX_CONCURRENT_HEAVY_REQUESTS=4` async semaphore in `backend/app/main.py`.
- **Streaming Exports:** `openpyxl.Workbook(write_only=True)` + column-projected SQLAlchemy queries + explicit `del` / `gc.collect()` in `backend/app/services/report_service.py`.
- **Frontend Route-Level Code Splitting (`frontend/src/App.tsx`, `frontend/vite.config.ts`):** Lazy-loaded all 16 route modules with `manualChunks` (`vendor-react`, `vendor-recharts`, `vendor-plotly`, `vendor-icons`). Main entry chunk reduced to **`44.52 kB` (`12.19 kB` gzip)** so initial page paint does not download the `4.84 MB` Plotly chunk until needed.
- **Graceful Shutdown & Cold-Start Reconnection (`backend/app/core/database.py`, `backend/app/main.py`):** `pool_pre_ping=True`, `pool_recycle=300`, `verify_database_connection_with_retry()` handling Neon scale-to-zero cold starts, and `engine.dispose()` on ASGI lifespan shutdown.

---

## 2. Observed Live Render Production Memory & Sustained Load (`v2.0.0`, `2026-12-06`)

Command executed directly against live **`https://predictiq-cloud-analytics.onrender.com`**:
```bash
python scripts/verify_container_smoke.py \
  --base-url https://predictiq-cloud-analytics.onrender.com \
  --concurrency 4 --sustained-loops 3 --max-rss-mb 400
```

| Metric | Historical Baseline | Live Render `v2.0.0` Sustained Result | Target / Limit | Status |
| :--- | :---: | :---: | :---: | :--- |
| **Process RSS (Post-Sustained Load)** | `485.9 MB` | **`305.8 MB`** (`-37.1%`) | `< 400.0 MB` | **PASS (Implemented and verified live)** |
| **Total Container Memory (`cgroup`)** | `~475 MB` | **`232.7 MB`** | `< 400.0 MB` (`512 MB` hard cap) | **PASS (54.5% headroom)** |
| **Container Peak Memory (`cgroup`)** | `> 485 MB` | **`237.1 MB`** | `< 512.0 MB` | **PASS** |
| **Sustained Mixed Workload Success** | — | **`24 / 24` (`100.0%` HTTP 200)** | `100%` | **PASS** (3 loops × concurrency 4 across Executive, Sales, Churn+SHAP, RAG AI, ZIP, XLSX, PDF, `.pbix`) |
| **All 17 SPA Routes HTTP 200** | — | **`17 / 17` verified** | `100%` | **PASS** |
| **Single Churn + SHAP Latency (WAN HTTPS)** | — | `1,300.4 ms` (first warm call over internet + Neon) | `< 5,000 ms` | **PASS** |
| **RAG + pgvector AI Query (WAN HTTPS)** | — | `3,616.0 ms` (incl. live Neon `pgvector` indexing) | `< 10,000 ms` | **PASS** |
| **Sustained Mixed Burst `p95` (incl. 9-sheet XLSX + `.pbix` over WAN on 0.1 vCPU)** | — | `16,049.2 ms` (0 errors, 0 timeouts) | `< 30,000 ms` | **PASS** |
| **SQLAlchemy Pool Health (`/system/health`)** | — | `QueuePool(size=5, checkedin=4, checkedout=1, overflow=0)` | Zero leaks | **PASS** |

---

## 3. CI 512 MB Memory-Capped Docker Container Gate (`ubuntu-latest`)

Executed cleanly in GitHub Actions Run **`47636782973`** (`docker-compose-validate`, job `146042796284`):
- **Command:** `docker run --memory=512m ... predictiq-production:ci` followed by `python3 scripts/verify_container_smoke.py --base-url http://127.0.0.1:10000 --concurrency 8 --sustained-loops 3 --max-rss-mb 400`
- **Result:** **PASS** (`0` OOM kills, `0` failed requests, sustained RSS & container cgroup memory strictly `< 400 MB`, `/health/live` & `/health/ready` verified before burst).

---

## 4. Local Single-Worker `uvicorn` HTTP Concurrency Benchmark (`docs/perf_baseline.json` vs `docs/perf_optimized.json`)

| Endpoint | Concurrency | Baseline `p50 / p95 (ms)` | Optimized `p50 / p95 (ms)` | Throughput (`RPS`) | Error Rate |
| :--- | :---: | :---: | :---: | :---: | :---: |
| `GET /api/v1/health` | `1` / `20` | `2.99 / 3.85` · `23.07 / 87.83` | `3.48 / 4.55` · `29.50 / 63.38` | `283.63` · `523.04` | `0.0%` |
| `GET /api/v1/analytics/executive` | `1` / `20` | `113.90 / 190.55` · `9,952.71 / 18,353.60` | **`4.05 / 5.94` · `61.65 / 86.24`** | `7.58 -> 237.20` · **`1.59 -> 299.79`** | `0.0%` |
| `GET /api/v1/analytics/sales` | `1` / `20` | `106.26 / 188.11` · `9,105.94 / 14,725.46` | **`4.28 / 5.22` · `81.16 / 168.98`** | `8.77 -> 228.38` · **`1.87 -> 200.47`** | `0.0%` |
| `GET /api/v1/predictions/latest/churn_prediction` | `1` / `20` | `6.65 / 7.72` · `129.19 / 179.33` | `7.13 / 7.91` · `121.38 / 171.01` | `140.56` · `147.06` | `0.0%` |
| `POST /api/v1/predictions/churn/single` | `1` / `10` | `19.48 / 21.13` · `183.50 / 299.44` | `17.30 / 23.58` · `155.60 / 185.81` | `54.63` · `62.37` | `0.0%` |

---

## 5. Frontend Production Bundle Audit (`vite build`, `2026-12-06`)

| Asset Chunk | Minified Size | Gzip Size | Loading Strategy |
| :--- | :---: | :---: | :--- |
| `dist/index.html` | `0.80 kB` | `0.42 kB` | Immediate |
| `dist/assets/index-*.css` | `35.35 kB` | `6.57 kB` | Immediate |
| `dist/assets/index-*.js` (App Entry) | **`44.52 kB`** | **`12.19 kB`** | Immediate |
| `dist/assets/vendor-react-*.js` | `181.50 kB` | `59.81 kB` | Cached vendor chunk |
| `dist/assets/vendor-icons-*.js` | `28.28 kB` | `5.86 kB` | Cached vendor chunk |
| `dist/assets/vendor-recharts-*.js` | `458.22 kB` | `120.70 kB` | Lazy on chart routes |
| `dist/assets/vendor-plotly-*.js` | `4,842.90 kB` | `1,468.65 kB` | Lazy only on Plotly pages (`Churn`, `Forecast`, `Segmentation`) |
| Route Chunks (`16` pages) | `3.17 kB – 13.41 kB` each | `1.37 kB – 3.61 kB` each | `React.lazy()` on demand |

---

## 6. Backup & Isolated Restoration Benchmark (`2026-12-06`)

Executed via `scripts/backup_restore_db.py`:
- **Backup:** `data/predictiq.db` -> gzipped JSON snapshot (`258,569` compressed bytes from `3,189,381` uncompressed bytes, `12.3x` ratio), SHA-256 `bdb2bbfb9b78439221f129278c428d4c9ff35326cb7b5a3e501d1096c839c136`.
- **Isolated Restore:** Verified checksum + restored cleanly into fresh target SQLite DB (`20` tables verified, **`8,336` / `8,336` rows** matched exactly in `13s` total).
- **Cloud Backup Strategy:** Neon Free provides instant Copy-on-Write branch snapshots (verified live via isolated branch `staging-verify` / `br-old-mud-bdzkwjcx` preserving all `4,364` `fact_sales` rows).
