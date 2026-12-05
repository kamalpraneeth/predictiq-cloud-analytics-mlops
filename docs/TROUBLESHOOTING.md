# PredictIQ Setup & Troubleshooting Guide

## 1. Windows PowerShell & Virtual Environment Setup
- Always use the isolated project `.venv`:
  ```powershell
  python -m venv .venv
  .\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
  ```
- Note: PowerShell 5.1 does not support `&&` chaining; separate commands with `;` or newlines.

## 2. Database & Alembic Migrations (`SQLite` vs `PostgreSQL`)
- If `predictiq.db` schema falls behind code changes, apply migrations from `backend/`:
  ```powershell
  Set-Location backend
  ..\.venv\Scripts\python.exe -m alembic upgrade head
  ```
- For PostgreSQL production testing (`DATABASE_URL=postgresql+psycopg://...`), ensure PostgreSQL 16 is reachable and apply `powerbi/sql/create_powerbi_views.sql` after tables exist.

## 3. ML Training Performance & Threading on Windows
- PredictIQ pins `n_jobs=1` on Scikit-Learn / XGBoost estimators so restricted container/sandbox environments avoid `loky` multiprocessing deadlocks.
- Set `OMP_NUM_THREADS=1` and `DO_NOT_TRACK=1` (disables Evidently external telemetry) when running headless batch jobs or offline CI suites.

## 4. Evidently & NumPy Compatibility
- `evidently==0.6.7` requires `numpy<2.1`. `backend/requirements.txt` pins `numpy==2.0.2` and `scipy==1.15.2` to preserve mutually compatible wheels.

## 5. Vitest on Restricted Windows Shells
- If running `npm test` inside a sandboxed directory lacking read permission on ancestor directories (`EPERM` on `..\package.json`), set:
  ```powershell
  $env:VITEST_SKIP_INSTALL_CHECKS="1"
  npm test
  ```

## 6. Ollama Optional AI Assistant Behavior
- If `http://localhost:11434` (Ollama) is not running, PredictIQ does **not** error or fabricate text: it logs the fallback status and routes queries through the deterministic SQL/ML rule-based analyst (`deterministic_rule_based_analyst`), exposing `grounded_data` and `tools_used` transparently.

## 7. Power BI Desktop Free Workflow
- Power BI Desktop `.pbix` binaries are not scripted without GUI automation; if Power BI Desktop is installed via Microsoft Store without COM automation, use the generated files in `powerbi/sample_data/` (`*.csv` and `predictiq_star_schema.xlsx`) alongside `powerbi/power_query/transform_star_schema.pq` and `powerbi/dax/measures_and_columns.dax` per `powerbi/DASHBOARD_GUIDE.md`.

## 8. Cloud Docker Context & AI Assistant Location
- AI assistant endpoints and service logic live inside `backend/app/api/routes/assistant.py` and `backend/app/services/assistant_service.py` (never a top-level `ai_assistant/` directory). `.github/workflows/ci.yml` executes `docker build --no-cache -f Dockerfile` + `--memory=512m` smoke verification on every push to catch context path regressions before cloud deployment.

## 9. PostgreSQL 16 vs SQLite Dialect Differences
- PostgreSQL rejects `ROUND(double precision, integer)` unless explicitly cast to `NUMERIC`. All SQL CTE/window expressions in `analytics/sql_warehouse_queries.py` and `powerbi/sql/create_powerbi_views.sql` use `ROUND(CAST(... AS NUMERIC), 2)` with `Decimal` normalization in `run_named_warehouse_query`.
- Cross-OS containers connected to a database initially seeded from Windows normalize backslash `artifact_path` strings (`replace("\\", "/").rsplit("/", 1)[-1]`) in `scripts/start_production.py` and `backend/app/services/training_service.py`, while `dataset_service.py` re-materializes `seed=42` synthetic CSV previews on ephemeral disks automatically.

## 10. Local Windows ISP DNS vs Neon Hostnames
- Some local consumer routers reject `.aws.neon.tech` SRV/A lookups (`RCODE_REFUSED`). Cloud PaaS environments (Render / AWS / GitHub Actions) resolve `.aws.neon.tech` natively; for local CLI diagnostics on Windows when router DNS blocks lookup, resolve via `8.8.8.8` with `sslmode=require`.
