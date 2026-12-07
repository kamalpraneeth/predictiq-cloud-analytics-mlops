"""Idempotent production bootstrapper for Cloud PaaS / Hugging Face Spaces / Docker deployments.

Supports two execution modes:
- Default (`python scripts/start_production.py`): runs idempotent DB/artifact bootstrap and exits.
- Unified server (`python scripts/start_production.py --serve`): restores pre-baked local models,
  starts Uvicorn immediately in the main thread so the frontend/login SPA and health probe are
  available right away, and executes the fast-path DB verification/bootstrap in a background
  startup thread while updating `/api/v1/health/ready` and `/api/v1/health/startup`.
"""

from __future__ import annotations

import argparse
import logging
import os
import re
import shutil
import sys
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT))

from sqlalchemy import create_engine, inspect, text  # noqa: E402

from app.core.config import get_settings  # noqa: E402
from app.core.database import (  # noqa: E402
    Base,
    SessionLocal,
    engine,
    normalize_database_url,
    verify_database_connection_with_retry,
)
from app.core.security import redact_uri_credentials  # noqa: E402

logging.basicConfig(level=logging.INFO, format="[bootstrap] %(levelname)s %(message)s")
log = logging.getLogger("predictiq.bootstrap")

ALL_ML_TASKS = (
    "churn_prediction",
    "sales_forecasting",
    "customer_segmentation",
    "anomaly_detection",
)
EXPECTED_PBI_VIEW_COUNT = 10
_REV_RE = re.compile(r'^revision(?:\s*:\s*[^=]+)?\s*=\s*["\']([^"\']+)["\']', re.MULTILINE)
_DOWN_REV_RE = re.compile(r'^down_revision(?:\s*:\s*[^=]+)?\s*=\s*["\']([^"\']+)["\']', re.MULTILINE)


def _expected_alembic_heads() -> set[str]:
    """Resolve Alembic head revision(s) locally without importing Alembic on warm startups."""
    versions_dir = ROOT / "backend" / "alembic" / "versions"
    revs: set[str] = set()
    downs: set[str] = set()
    if versions_dir.exists():
        for py_file in versions_dir.glob("*.py"):
            txt = py_file.read_text(encoding="utf-8")
            rev_m = _REV_RE.search(txt)
            if rev_m:
                revs.add(rev_m.group(1))
            down_m = _DOWN_REV_RE.search(txt)
            if down_m:
                downs.add(down_m.group(1))
    heads = revs - downs
    if heads:
        return heads
    from alembic.config import Config as AlembicConfig
    from alembic.script import ScriptDirectory

    cfg = AlembicConfig(str(ROOT / "backend" / "alembic.ini"))
    cfg.set_main_option("script_location", str(ROOT / "backend" / "alembic"))
    return set(ScriptDirectory.from_config(cfg).get_heads())


def _restore_pretrained_models(models_dir: Path) -> int:
    pretrained_root = Path(os.environ.get("PRETRAINED_MODELS_DIR", str(ROOT / "pretrained_models")))
    if not pretrained_root.exists():
        return 0
    restored = 0
    for src in pretrained_root.rglob("*.joblib"):
        rel = src.relative_to(pretrained_root)
        dest = models_dir / rel
        if not dest.exists():
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dest)
            restored += 1
    return restored


def _role_can_create_in_public(bind_engine) -> bool:
    if bind_engine.dialect.name != "postgresql":
        return True
    try:
        with bind_engine.connect() as conn:
            res = conn.execute(
                text("SELECT has_schema_privilege(current_user, 'public', 'CREATE')")
            ).scalar()
            return bool(res)
    except Exception:
        return False


def _run_migrations(ddl_engine) -> None:
    from alembic import command
    from alembic.config import Config as AlembicConfig
    from alembic.script import ScriptDirectory
    import app.models  # noqa: F401

    settings = get_settings()
    alembic_ini = ROOT / "backend" / "alembic.ini"
    cfg = AlembicConfig(str(alembic_ini))
    cfg.set_main_option("script_location", str(ROOT / "backend" / "alembic"))
    cfg.set_main_option("prepend_sys_path", str(ROOT / "backend"))
    migration_url = normalize_database_url(settings.DIRECT_URL or settings.DATABASE_URL)
    cfg.set_main_option("sqlalchemy.url", migration_url.replace("%", "%%"))

    insp = inspect(ddl_engine)
    has_users = insp.has_table("users")
    has_alembic = insp.has_table("alembic_version")
    can_ddl = _role_can_create_in_public(ddl_engine)

    if has_alembic and not can_ddl:
        expected_heads = set(ScriptDirectory.from_config(cfg).get_heads())
        with ddl_engine.connect() as conn:
            current_revs = {
                row[0] for row in conn.execute(text("SELECT version_num FROM alembic_version")).fetchall()
            }
        if current_revs and current_revs == expected_heads:
            log.info(
                "Schema already at Alembic head (%s); skipping DDL on least-privilege runtime role.",
                ",".join(sorted(current_revs)),
            )
            return
        raise RuntimeError(
            f"Pending Alembic migrations detected (current={sorted(current_revs)}, head={sorted(expected_heads)}), "
            "but the configured database role lacks schema CREATE privileges. Set DIRECT_URL to the schema owner role."
        )

    if has_users and not has_alembic:
        log.info("Existing schema detected without alembic_version; stamping head.")
        command.stamp(cfg, "head")
    else:
        log.info("Running Alembic migrations (upgrade head)...")
        command.upgrade(cfg, "head")
    Base.metadata.create_all(bind=ddl_engine)


def _ensure_postgres_views(ddl_engine) -> None:
    if ddl_engine.dialect.name != "postgresql":
        return
    if not _role_can_create_in_public(ddl_engine):
        with ddl_engine.connect() as conn:
            view_count = conn.execute(
                text(
                    "SELECT COUNT(*) FROM information_schema.views "
                    "WHERE table_schema = 'public' AND table_name LIKE 'vw_pbi_%'"
                )
            ).scalar() or 0
        log.info(
            "Verified %d existing PostgreSQL Power BI views (read-only metadata check on least-privilege role).",
            int(view_count),
        )
        return

    sql_file = ROOT / "powerbi" / "sql" / "create_powerbi_views.sql"
    if not sql_file.exists():
        return
    raw_sql = sql_file.read_text(encoding="utf-8")
    statements = []
    for raw_stmt in raw_sql.split(";"):
        clean_lines = [ln for ln in raw_stmt.splitlines() if not ln.strip().startswith("--")]
        sql = "\n".join(clean_lines).strip()
        if sql:
            statements.append(sql)
    with ddl_engine.begin() as conn:
        for sql in statements:
            conn.execute(text(sql))
    log.info("Verified %d PostgreSQL Power BI view statement(s).", len(statements))


def _reconcile_artifact_paths(db, models_dir: Path) -> None:
    from app.models import MLModelRun

    runs = db.query(MLModelRun).filter(MLModelRun.artifact_path.isnot(None)).all()
    updated = 0
    for run in runs:
        if not run.artifact_path:
            continue
        p = Path(run.artifact_path)
        if p.exists():
            continue
        # Handle Windows backslashes and job-versioned subdirectories cleanly inside Linux containers
        filename = run.artifact_path.replace("\\", "/").rsplit("/", 1)[-1]
        task_dir = models_dir / run.task_type
        candidate = task_dir / filename
        if not candidate.exists() and task_dir.exists():
            matches = sorted(task_dir.rglob(filename))
            if matches:
                candidate = matches[-1]
        if not candidate.exists() and task_dir.exists() and run.algorithm:
            algo_l = run.algorithm.lower()
            algo_matches = sorted(
                m for m in task_dir.rglob("*.joblib") if algo_l in m.name.lower()
            )
            if algo_matches:
                candidate = algo_matches[-1]
        if candidate.exists():
            run.artifact_path = str(candidate)
            db.add(run)
            updated += 1
    if updated:
        db.commit()
        log.info("Re-linked %d ML artifact path(s) to local %s.", updated, models_dir)


def _sync_validated_champions_to_mlflow(db, settings) -> None:
    """Ensure every MLflow @champion points to a validated trained PredictIQ model, not a probe."""
    from app.core.storage import build_tenant_storage_key, get_storage_adapter
    from app.models import Dataset, MLModelRun
    from app.services.training_service import REGISTRY_NAMES
    from mlops.governance import build_model_card, compute_file_sha256
    from mlops.mlflow_tracker import (
        _configure_mlflow,
        log_model_run_to_mlflow,
        set_mlflow_champion_alias,
    )

    try:
        _mlflow, _exp_id = _configure_mlflow()
        from mlflow.tracking import MlflowClient

        client = MlflowClient()
    except Exception as exc:
        log.warning("Skipping MLflow champion synchronization: %s", exc)
        return

    storage = get_storage_adapter()
    synced = 0
    for task_type, reg_name in REGISTRY_NAMES.items():
        champ = (
            db.query(MLModelRun)
            .filter(
                MLModelRun.task_type == task_type,
                MLModelRun.is_champion.is_(True),
                MLModelRun.status == "completed",
            )
            .order_by(MLModelRun.id.desc())
            .first()
        )
        if not champ or not champ.artifact_path or not Path(champ.artifact_path).exists():
            continue

        artifact_file = Path(champ.artifact_path)
        sha256_hex = champ.artifact_sha256 or compute_file_sha256(artifact_file)
        if not champ.artifact_sha256:
            champ.artifact_sha256 = sha256_hex

        if settings.STORAGE_BACKEND.lower() == "s3" and not champ.artifact_storage_key:
            try:
                key = build_tenant_storage_key(
                    None, f"models/{task_type}", artifact_file.name, is_synthetic=True
                )
                storage.save_bytes(key, artifact_file.read_bytes())
                champ.artifact_storage_key = key
            except Exception as exc:
                log.warning("S3 champion sync skipped for %s: %s", task_type, exc)

        already_synced = False
        try:
            mv = client.get_model_version_by_alias(reg_name, "champion")
            run_tags = client.get_run(mv.run_id).data.tags
            if (
                run_tags.get("validated_champion") == "true"
                and run_tags.get("algorithm") == champ.algorithm
                and run_tags.get("db_run_id") == str(champ.id)
            ):
                already_synced = True
        except Exception:
            already_synced = False

        if already_synced:
            if champ.lifecycle_stage != "champion":
                champ.lifecycle_stage = "champion"
            db.add(champ)
            continue

        ds = db.query(Dataset).filter(Dataset.id == champ.dataset_id).first() if champ.dataset_id else None
        model_card = build_model_card(
            task_type=champ.task_type,
            algorithm=champ.algorithm,
            model_version=str(champ.model_version or "1"),
            dataset=ds,
            feature_set_version=champ.feature_set_version or "fsv1",
            hyperparameters=champ.hyperparameters_json or {},
            metrics=champ.metrics_json or {},
            promotion_gate=champ.promotion_gate_json or {"passed": bool(champ.promotion_gate_passed)},
            feature_importance=champ.feature_importance_json,
            artifact_sha256=sha256_hex,
            hpo_summary=champ.hpo_summary_json,
        )
        mlf = log_model_run_to_mlflow(
            task_type=champ.task_type,
            algorithm=champ.algorithm,
            hyperparameters=champ.hyperparameters_json or {},
            metrics=champ.metrics_json or {},
            artifact_path=str(artifact_file),
            dataset_id=champ.dataset_id,
            dataset_version=champ.dataset_version,
            training_duration_sec=float(champ.training_duration_sec or 0.0),
            registered_model_name=reg_name,
            feature_set_version=champ.feature_set_version or "fsv1",
            artifact_sha256=sha256_hex,
            model_card=model_card,
            extra_tags={
                "validated_champion": "true",
                "source_type": "validated_trained_model",
                "db_run_id": str(champ.id),
                "primary_metric_name": str(champ.primary_metric_name or ""),
                "primary_metric_value": str(champ.primary_metric_value or ""),
            },
            register_via_artifact_only=True,
        )
        if mlf.get("model_version"):
            set_mlflow_champion_alias(reg_name, mlf["model_version"])
            champ.mlflow_run_id = mlf.get("mlflow_run_id") or champ.mlflow_run_id
            champ.mlflow_experiment_id = mlf.get("mlflow_experiment_id") or champ.mlflow_experiment_id
            champ.model_version = str(mlf["model_version"])
            champ.lifecycle_stage = "champion"
            db.add(champ)
            synced += 1

            try:
                for old_v in client.search_model_versions(f"name='{reg_name}'"):
                    if str(old_v.version) == str(mlf["model_version"]):
                        continue
                    try:
                        old_tags = client.get_run(old_v.run_id).data.tags if old_v.run_id else {}
                    except Exception:
                        old_tags = {}
                    if old_tags.get("validated_champion") != "true":
                        client.delete_model_version(name=reg_name, version=str(old_v.version))
            except Exception as exc:
                log.warning("Cleanup of non-validated MLflow version skipped for %s: %s", reg_name, exc)

    db.commit()
    if synced:
        log.info("Synchronized %d validated trained champion model(s) to MLflow Registry.", synced)


def _fast_bootstrap_check(settings, models_dir: Path) -> bool:
    """Single-connection fast-path verification for warm Neon/PostgreSQL & SQLite restarts.

    Skips Alembic CLI, DIRECT_URL DDL engine, Power BI view re-creation, full FactSales counts,
    and ephemeral MLflow re-sync when schema, views, demo user, datasets, models, and drift
    monitoring are already initialized in the persistent database.
    """
    try:
        expected_heads = _expected_alembic_heads()
        is_pg = engine.dialect.name == "postgresql"
        with engine.connect() as conn:
            current_revs = {
                row[0] for row in conn.execute(text("SELECT version_num FROM alembic_version")).fetchall()
            }
            if not current_revs or current_revs != expected_heads:
                return False

            if is_pg:
                view_count = (
                    conn.execute(
                        text(
                            "SELECT COUNT(*) FROM information_schema.views "
                            "WHERE table_schema = 'public' AND table_name LIKE 'vw_pbi_%'"
                        )
                    ).scalar()
                    or 0
                )
                if int(view_count) < EXPECTED_PBI_VIEW_COUNT:
                    return False

            demo_check_sql = (
                "SELECT CASE WHEN EXISTS(SELECT 1 FROM users WHERE email = 'demo@predictiq.ai') THEN 1 ELSE 0 END"
                if settings.public_demo_enabled
                else "SELECT 1"
            )
            dev_check_sql = (
                "SELECT CASE WHEN EXISTS(SELECT 1 FROM users WHERE email = 'admin@predictiq.ai') THEN 1 ELSE 0 END"
                if settings.demo_accounts_enabled
                else "SELECT 1"
            )
            row = conn.execute(
                text(
                    f"SELECT ({demo_check_sql}) AS demo_ok, "
                    f"({dev_check_sql}) AS dev_ok, "
                    "(SELECT COUNT(DISTINCT dataset_type) FROM datasets "
                    " WHERE is_synthetic = :t AND status = 'cleaned' "
                    " AND dataset_type IN ('retail_transactions', 'customer_churn', 'anomaly_transactions')) AS ds_cnt, "
                    "(SELECT COUNT(DISTINCT task_type) FROM ml_model_runs "
                    " WHERE is_champion = :t AND status = 'completed' "
                    " AND task_type IN ('churn_prediction', 'sales_forecasting', 'customer_segmentation', 'anomaly_detection')) AS champ_cnt, "
                    "(SELECT CASE WHEN EXISTS(SELECT 1 FROM monitoring_reports) THEN 1 ELSE 0 END) AS mon_ok"
                ),
                {"t": True},
            ).fetchone()
            if not row or not row[0] or not row[1] or int(row[2]) < 3 or int(row[3]) < 4 or not row[4]:
                return False

            champ_paths = conn.execute(
                text(
                    "SELECT artifact_path FROM ml_model_runs "
                    "WHERE is_champion = :t AND status = 'completed'"
                ),
                {"t": True},
            ).fetchall()

        missing_local = any(not p[0] or not Path(p[0]).exists() for p in champ_paths)
        if missing_local:
            db = SessionLocal()
            try:
                _reconcile_artifact_paths(db, models_dir)
                # Ensure churn artifact is present locally if not restored from pretrained_models
                from app.models import MLModelRun

                champ_churn = (
                    db.query(MLModelRun)
                    .filter(MLModelRun.task_type == "churn_prediction", MLModelRun.is_champion.is_(True))
                    .first()
                )
                if not champ_churn or not champ_churn.artifact_path or not Path(champ_churn.artifact_path).exists():
                    return False
            finally:
                db.close()

        log.info(
            "Fast-path bootstrap verified (alembic=%s, 3 synthetic datasets, 4 ML champions, monitoring ready).",
            ",".join(sorted(current_revs)),
        )
        return True
    except Exception as exc:
        log.info("Fast-path check fell back to full bootstrap (%s).", exc)
        return False


def _bootstrap_body(settings, data_dir: Path, models_dir: Path) -> None:
    import app.models  # noqa: F401
    from app.models import Dataset, FactSales, MLModelRun, MonitoringReport
    from app.services.auth_service import ensure_demo_users, ensure_public_demo_user
    from app.services.dataset_service import create_synthetic_dataset
    from app.services.etl_service import execute_etl_for_dataset
    from app.services.monitoring_service import run_drift_monitoring
    from app.services.training_service import execute_training_sync

    ddl_engine = engine
    dispose_ddl_engine = False
    if settings.DIRECT_URL:
        ddl_url = normalize_database_url(settings.DIRECT_URL)
        if ddl_url != normalize_database_url(settings.DATABASE_URL):
            ddl_engine = create_engine(ddl_url, pool_pre_ping=True, future=True)
            dispose_ddl_engine = True
    try:
        _run_migrations(ddl_engine)
        _ensure_postgres_views(ddl_engine)
    finally:
        if dispose_ddl_engine:
            ddl_engine.dispose()

    db = SessionLocal()
    try:
        ensure_demo_users(db)
        ensure_public_demo_user(db)

        for dtype in ("retail_transactions", "customer_churn", "anomaly_transactions"):
            existing = (
                db.query(Dataset)
                .filter(Dataset.dataset_type == dtype, Dataset.status == "cleaned")
                .first()
            )
            if existing:
                continue
            log.info("Seeding synthetic %s dataset (seed=42) + ETL...", dtype)
            ds = create_synthetic_dataset(db, dataset_type=dtype, user=None, seed=42)
            run = execute_etl_for_dataset(db, ds.id, user=None)
            log.info(
                "Seeded %s: %d->%d rows (quality=%.1f%%)",
                ds.dataset_type,
                run.rows_in,
                run.rows_out,
                run.quality_score_after or 0.0,
            )
        log.info("Star schema verified (%d FactSales rows).", db.query(FactSales).count())

        _reconcile_artifact_paths(db, models_dir)

        active_tasks = {
            row[0]
            for row in db.query(MLModelRun.task_type)
            .filter(MLModelRun.is_champion.is_(True), MLModelRun.status == "completed")
            .all()
        }
        missing_tasks = [t for t in ALL_ML_TASKS if t not in active_tasks]
        if missing_tasks:
            log.info("Training missing champion ML pipelines: %s", missing_tasks)
            for task in missing_tasks:
                runs = execute_training_sync(db, task_type=task, user=None)
                log.info("Trained %s (%d model candidate(s)).", task, len(runs))
        else:
            champ_churn = (
                db.query(MLModelRun)
                .filter(MLModelRun.task_type == "churn_prediction", MLModelRun.is_champion.is_(True))
                .first()
            )
            if not champ_churn or not champ_churn.artifact_path or not Path(champ_churn.artifact_path).exists():
                log.info("Re-materializing churn model artifact on fresh filesystem...")
                execute_training_sync(db, task_type="churn_prediction", user=None)

        if db.query(MonitoringReport).count() == 0:
            rep = run_drift_monitoring(db, task_type="customer_churn", user=None)
            log.info("Created baseline Evidently drift report (avg_psi=%s).", rep.avg_psi)

        if os.environ.get("PREDIQ_SYNC_MLFLOW_ON_BOOT") == "1":
            try:
                _sync_validated_champions_to_mlflow(db, settings)
            except Exception as exc:
                log.warning("Non-fatal MLflow champion synchronization error: %s", exc)
    finally:
        db.close()


def _prepare_local_storage(settings) -> tuple[Path, Path]:
    data_dir = settings.data_dir_path
    models_dir = data_dir / "models"
    local_dirs = [data_dir, models_dir, data_dir / "raw", data_dir / "processed", data_dir / "exports"]
    if not settings.MLFLOW_ARTIFACT_ROOT.startswith(("s3://", "gs://", "http://", "https://")):
        local_dirs.append(Path(settings.MLFLOW_ARTIFACT_ROOT))
    for d in local_dirs:
        d.mkdir(parents=True, exist_ok=True)

    restored = _restore_pretrained_models(models_dir)
    if restored:
        log.info("Restored %d pre-trained .joblib artifact(s) into %s.", restored, models_dir)
    return data_dir, models_dir


def run_bootstrap(*, local_prepared: tuple[Path, Path] | None = None) -> int:
    t0 = time.perf_counter()
    settings = get_settings()
    log.info(
        "Bootstrapping PredictIQ (env=%s, db=%s)",
        settings.APP_ENV,
        redact_uri_credentials(settings.DATABASE_URL),
    )

    data_dir, models_dir = local_prepared or _prepare_local_storage(settings)

    if not verify_database_connection_with_retry(max_attempts=6, delay_sec=0.75):
        log.error("Database unreachable after retry attempts.")
        return 1

    if _fast_bootstrap_check(settings, models_dir):
        log.info("Production bootstrap completed via fast path in %.2fs.", time.perf_counter() - t0)
        return 0

    if engine.dialect.name == "postgresql":
        lock_url = normalize_database_url(settings.DIRECT_URL or settings.DATABASE_URL)
        lock_engine = create_engine(lock_url, pool_pre_ping=True, future=True) if lock_url != normalize_database_url(settings.DATABASE_URL) else engine
        try:
            with lock_engine.connect() as lock_conn:
                lock_conn.execute(text("SELECT pg_advisory_lock(8429103)"))
                try:
                    _bootstrap_body(settings, data_dir, models_dir)
                finally:
                    lock_conn.execute(text("SELECT pg_advisory_unlock(8429103)"))
        finally:
            if lock_engine is not engine:
                lock_engine.dispose()
    else:
        _bootstrap_body(settings, data_dir, models_dir)

    log.info("Production bootstrap completed cleanly in %.2fs.", time.perf_counter() - t0)
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="PredictIQ production bootstrapper")
    parser.add_argument(
        "--serve",
        action="store_true",
        help="Start Uvicorn immediately while running fast-path DB verification in background.",
    )
    parser.add_argument("--host", default="0.0.0.0")
    parser.add_argument("--port", type=int, default=int(os.environ.get("PORT", "7860")))
    args = parser.parse_args(argv)

    if not args.serve:
        return run_bootstrap()

    settings = get_settings()
    local_prepared = _prepare_local_storage(settings)
    os.environ["PREDIQ_BOOTSTRAP_MANAGED"] = "1"

    from app.api.routes.health import set_startup_status

    set_startup_status(False, "initializing")

    def _bg_bootstrap() -> None:
        try:
            rc = run_bootstrap(local_prepared=local_prepared)
            if rc == 0:
                set_startup_status(True, "ready")
            else:
                set_startup_status(True, "degraded", error="Database unreachable")
        except Exception as exc:
            log.exception("Background bootstrap failed: %s", exc)
            set_startup_status(True, "degraded", error=str(exc))

    t = threading.Thread(target=_bg_bootstrap, name="predictiq-bootstrap", daemon=True)
    t.start()

    import uvicorn

    uvicorn.run(
        "app.main:app",
        host=args.host,
        port=args.port,
        workers=1,
        proxy_headers=True,
        forwarded_allow_ips="*",
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
