# PredictIQ — Enterprise Operations & Disaster Recovery Runbook

**Version:** `2.0.0`  
**Live Production URL:** https://predictiq-cloud-analytics.onrender.com  
**Hosting Architecture:** Render Free Docker Web Service (`ohio`, 512 MB RAM) + Neon Free PostgreSQL 16 (`aws-us-east-2`, `pgvector 0.8.7`, Object Storage `predictiq-storage`)

---

## 1. Service Level Reality & Free-Tier Expectations (Honest Operational Boundaries)

> [!IMPORTANT]
> PredictIQ runs on `$0/month` free infrastructure (**Render Free** + **Neon Free**). No paid SLA uptime guarantee (e.g., 99.99%) is claimed or implied on free hosting tiers:
> - **Render Free:** Spins down after 15 minutes of inactivity; first request after idle incurs a **30–65 second cold start**. Container filesystem is ephemeral; all persistent state lives in Neon PostgreSQL 16 and optional S3/Neon Object Storage. Hard memory ceiling is **512 MB** (sustained workload engineered below **300 MB cgroup RAM**).
> - **Neon Free:** Compute scales to zero after 5 minutes of inactivity (1–2s automatic wakeup handled transparently by `verify_database_connection_with_retry()` and SQLAlchemy `pool_pre_ping=True`). Monthly quotas: 100 CU-hours, 0.5–1 GB DB storage, 5 GB object storage, 5 GB egress.

---

## 2. Health, Readiness, Liveness & Startup Probes

| Probe Endpoint | Purpose | Expected Healthy Output | Action When Unhealthy |
| :--- | :--- | :--- | :--- |
| `GET /api/v1/health` | Basic service & version heartbeat | `200 OK` `{"status":"healthy","version":"2.0.0"}` | Check Render deploy logs / container restart count |
| `GET /api/v1/health/live` | Kubernetes liveness probe | `200 OK` `{"status":"alive","uptime_seconds":...}` | Kubelet restarts hung pod automatically |
| `GET /api/v1/health/startup` | Kubernetes startup probe | `200 OK` `{"status":"started","database":"connected"}` (`503` if DB down) | Inspect Alembic migration or DB connection errors |
| `GET /api/v1/health/ready` | Traffic readiness gate | `200 OK` `{"status":"ready","database":"connected"}` (`503` if degraded) | Verify Neon endpoint active status & `DATABASE_URL` |
| `GET /api/v1/system/health` | Authenticated RAM, cgroup, DB pool & alert telemetry | `200 OK` with `process_rss_mb`, `container_memory_mb`, `database_pool`, `open_model_alerts` | Investigate if `container_memory_mb > 380` |
| `GET /api/v1/metrics` | Prometheus text exposition | `200 OK` (`predictiq_http_*`, `predictiq_process_rss_mb`, `predictiq_model_drift_share`, `predictiq_rag_*`) | Verify Prometheus scrape target `up` |

---

## 3. Incident Response Procedures

### 3.1 High Memory / Approaching 512 MB Ceiling (`PredictIQHighMemoryUsage`)
1. Query `GET /api/v1/system/health` and inspect `process_rss_mb`, `container_memory_mb`, and `container_memory_peak_mb`.
2. Confirm `MAX_CONCURRENT_HEAVY_REQUESTS=4`, `OMP_NUM_THREADS=1`, `OPENBLAS_NUM_THREADS=1`, `MALLOC_ARENA_MAX=2` are active in environment variables.
3. Heavy model retraining must **never** be executed inside the 512 MB Render production container under load — dispatch `.github/workflows/ml-training.yml` on GitHub Actions instead.
4. If sustained RSS exceeds 420 MB, trigger a graceful restart on Render (which executes lifespan teardown: stops scheduler, clears caches, disposes SQLAlchemy pool, and runs `gc.collect()`).

### 3.2 Cold Start & Database Wakeup Timeout
1. Render cold starts run `scripts/start_production.py` with PostgreSQL advisory lock `8429103` and 6-attempt connection retry (`verify_database_connection_with_retry`).
2. If `/api/v1/health/ready` returns `503`, check Neon Console (`green-flower-48987676`) for compute suspension or monthly quota exhaustion (`SQLSTATE 53000` / HTTP `402`).

### 3.3 Security Incident (Refresh Token Reuse, Brute Force, or Compromised API Key)
1. **Refresh Token Replay:** PredictIQ automatically revokes the entire `token_family_id` and records `SECURITY_REFRESH_TOKEN_REUSE` in `activity_logs`.
2. **Account Compromise:** Have the user invoke `POST /api/v1/auth/logout-all` or reset their password (`POST /api/v1/auth/password-reset/confirm`, which automatically revokes all active sessions). Admins can immediately deactivate an account via `PATCH /api/v1/auth/users/{id}/role` (`{"is_active": false}`), which immediately revokes all sessions.
3. **API Key Leak:** Revoke immediately via `DELETE /api/v1/auth/api-keys/{key_id}`; rejected with `401` on the next request.
4. **Secret Rotation:** Rotate `SECRET_KEY` in Render/Kubernetes Secrets; all existing JWTs immediately become invalid.

### 3.4 Model Drift, Concept Drift, or Artifact Integrity Failure
1. Review open alerts via `GET /api/v1/monitoring/alerts?status=open`.
2. Run live checksum validation: `POST /api/v1/models/{run_id}/verify-integrity`.
3. **Immediate Rollback:** Restore the previous verified Champion via `POST /api/v1/models/{prev_run_id}/rollback` (`reason` audited + `rolled_back_from_id` recorded).
4. **Retraining:** Trigger GitHub Actions `.github/workflows/ml-training.yml` (`workflow_dispatch`) to train challengers with HPO and verify automated promotion gates before manual Admin promotion.

---

## 4. Backup, Recovery & Isolated Restoration Procedures

### 4.1 Automated Logical Backup with SHA-256 Manifest
```bash
python scripts/backup_restore_db.py backup \
  --source-url "$DIRECT_URL" \
  --output data/exports/predictiq_backup_$(date +%Y%m%d).json.gz
```
Generates both the gzip-compressed JSON snapshot and a `.manifest.json` containing the SHA-256 digest and exact per-table row counts.

### 4.2 Isolated Restoration Verification (Zero Production Impact)
1. **Local Isolated SQLite/PostgreSQL Target:**
   ```bash
   python scripts/backup_restore_db.py restore-verify \
     --backup-file data/exports/predictiq_backup.json.gz \
     --target-url "postgresql+psycopg2://user:pass@isolated-host:5432/predictiq_restore_test"
   ```
   Verifies SHA-256 integrity, recreates schema cleanly, inserts all rows, and asserts 100% row-count parity on every table.
2. **Neon Instant Point-in-Time Branch Restore (Cloud PostgreSQL 16):**
   - Create an isolated copy-on-write recovery branch (`staging-verify`, `br-old-mud-bdzkwjcx`) from `main` or a historical LSN/timestamp within Neon's 6-hour retention window.
   - Run schema/count validation queries on the isolated branch before ever modifying production `main`.

---

## 5. Deployment Rollback Procedures

| Target Environment | Rollback Command / Procedure | Verification |
| :--- | :--- | :--- |
| **Render Production** | Render Dashboard -> **Deploys** -> select last verified commit -> **Rollback to this deploy** (or `git revert <sha> && git push origin main`) | `curl -fsS https://predictiq-cloud-analytics.onrender.com/api/v1/health/ready` |
| **Database Schema (Alembic)** | `cd backend && alembic downgrade -1` (verified reversible in CI on PostgreSQL 16) | `alembic current` |
| **Kubernetes (Helm)** | `helm rollback predictiq <revision> -n predictiq --wait` | `kubectl rollout status deployment/predictiq-app -n predictiq` |
| **ML Champion Model** | `POST /api/v1/models/{previous_champion_id}/rollback` (Admin RBAC required) | `GET /api/v1/models/registry` + `POST /api/v1/predictions/churn/single` |
| **AWS Ephemeral Verification Stack** | `cd infrastructure/terraform && terraform destroy` + `python scripts/verify_aws_cleanup.py` (see `docs/AWS_DEPLOYMENT.md`) | `zero_orphaned_predictiq_resources: true` & `accountPlanType: "FREE"` |

---

## 6. Observability & Distributed Tracing

- **Structured JSON Logging:** `SensitiveDataFilter` redacts passwords, tokens, and secrets; every request emits `X-Request-ID` and W3C `traceparent` headers.
- **OpenTelemetry:** Set `OTEL_ENABLED=true` and `OTEL_EXPORTER_OTLP_ENDPOINT=http://otel-collector:4318/v1/traces` in Docker/Kubernetes deployments (kept `false` by default in the 512 MB Render container to conserve memory).
- **Prometheus & Grafana Stack (Off-Container):** Run `docker compose --profile monitoring up -d` locally or in dedicated infrastructure; scrapes `/api/v1/metrics` every 15s, evaluates `monitoring/alert_rules.yml`, routes alerts to `alertmanager:9093`, and provisions `monitoring/grafana/dashboards/predictiq_overview.json`.
