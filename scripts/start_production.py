"""Idempotent production bootstrapper for Cloud PaaS / Hugging Face Spaces / Docker deployments.

Executes in order before Uvicorn binds:
1. Ensures writable data & MLflow directories exist.
2. Restores pre-baked deterministic seed=42 model artifacts on ephemeral disks.
3. Runs Alembic schema migrations (`upgrade head`, or `stamp head` if pre-created without stamps).
4. Creates PostgreSQL Power BI reporting views (`vw_pbi_*`) when running on PostgreSQL.
5. Ensures demo accounts (disabled in production except isolated `demo@predictiq.ai` viewer).
6. Seeds star-schema synthetic datasets + ETL + all 4 ML pipelines + initial drift report if DB is empty.
7. Re-links `MLModelRun.artifact_path` on ephemeral container restarts when local paths change.
"""

from __future__ import annotations

import logging
import os
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT))

from alembic import command  # noqa: E402
from alembic.config import Config as AlembicConfig  # noqa: E402
from alembic.script import ScriptDirectory  # noqa: E402
from sqlalchemy import create_engine, inspect, text  # noqa: E402

import app.models  # noqa: E402, F401
from app.core.config import get_settings  # noqa: E402
from app.core.database import (  # noqa: E402
    Base,
    SessionLocal,
    engine,
    normalize_database_url,
    verify_database_connection_with_retry,
)
from app.core.security import redact_uri_credentials  # noqa: E402
from app.core.storage import build_tenant_storage_key, get_storage_adapter  # noqa: E402
from app.models import Dataset, FactSales, MLModelRun, MonitoringReport  # noqa: E402
from app.services.auth_service import ensure_demo_users, ensure_public_demo_user  # noqa: E402
from app.services.dataset_service import create_synthetic_dataset  # noqa: E402
from app.services.etl_service import execute_etl_for_dataset  # noqa: E402
from app.services.monitoring_service import run_drift_monitoring  # noqa: E402
from app.services.training_service import REGISTRY_NAMES, execute_training_sync  # noqa: E402
from mlops.governance import build_model_card, compute_file_sha256  # noqa: E402
from mlops.mlflow_tracker import (  # noqa: E402
    _configure_mlflow,
    log_model_run_to_mlflow,
    set_mlflow_champion_alias,
)

logging.basicConfig(level=logging.INFO, format="[bootstrap] %(levelname)s %(message)s")
log = logging.getLogger("predictiq.bootstrap")

ALL_ML_TASKS = (
    "churn_prediction",
    "sales_forecasting",
    "customer_segmentation",
    "anomaly_detection",
)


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

            # Remove temporary non-validated probe versions from this registered model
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


def _bootstrap_body(settings, data_dir: Path, models_dir: Path) -> None:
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
            log.info("Seeded %s: %d->%d rows (quality=%.1f%%)", ds.dataset_type, run.rows_in, run.rows_out, run.quality_score_after or 0.0)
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

        try:
            _sync_validated_champions_to_mlflow(db, settings)
        except Exception as exc:
            log.warning("Non-fatal MLflow champion synchronization error: %s", exc)
    finally:
        db.close()


def main() -> int:
    settings = get_settings()
    log.info(
        "Bootstrapping PredictIQ (env=%s, db=%s)",
        settings.APP_ENV,
        redact_uri_credentials(settings.DATABASE_URL),
    )

    if not verify_database_connection_with_retry(max_attempts=6, delay_sec=2.0):
        log.error("Database unreachable after retry attempts.")
        return 1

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

    if engine.dialect.name == "postgresql":
        # Acquire PostgreSQL session advisory lock so multi-replica K8s pods never race during bootstrap
        with engine.connect() as lock_conn:
            lock_conn.execute(text("SELECT pg_advisory_lock(8429103)"))
            try:
                _bootstrap_body(settings, data_dir, models_dir)
            finally:
                lock_conn.execute(text("SELECT pg_advisory_unlock(8429103)"))
    else:
        _bootstrap_body(settings, data_dir, models_dir)

    log.info("Production bootstrap completed cleanly.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
