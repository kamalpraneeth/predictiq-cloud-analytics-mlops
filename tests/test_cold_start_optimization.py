"""Regression tests for cold-start lazy loading, readiness transitions, and fast-path bootstrap."""

import subprocess
import sys
from pathlib import Path

from app.api.routes.health import is_startup_complete, set_startup_status


def test_app_main_defers_heavy_ml_and_data_imports():
    """Importing app.main in a clean interpreter must not eagerly import heavy ML/data libraries."""
    code = (
        "import sys; sys.path.insert(0, 'backend'); import app.main; "
        "heavy = [m for m in ('pandas','numpy','scipy','sklearn','xgboost','shap',"
        "'mlflow','evidently','matplotlib','httpx','apscheduler','joblib','boto3') if m in sys.modules]; "
        "assert not heavy, f'Unexpected eager heavy imports: {heavy}'"
    )
    res = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=False)
    assert res.returncode == 0, res.stderr or res.stdout


def test_startup_and_readiness_probes_reflect_bootstrap_state(client):
    """Health/live stays 200 for early login/UI while startup/ready return 503 until bootstrap finishes."""
    assert is_startup_complete() is True
    try:
        set_startup_status(False, "initializing")
        assert client.get("/api/v1/health").status_code == 200
        assert client.get("/api/v1/health/live").status_code == 200

        st = client.get("/api/v1/health/startup")
        assert st.status_code == 503
        assert st.json()["status"] == "starting"

        rd = client.get("/api/v1/health/ready")
        assert rd.status_code == 503
        assert rd.json()["status"] == "starting"
    finally:
        set_startup_status(True, "ready")

    assert client.get("/api/v1/health/startup").status_code == 200
    assert client.get("/api/v1/health/ready").status_code == 200


def test_mlflow_registry_summary_skips_empty_local_sqlite(tmp_path, monkeypatch):
    """When local ephemeral SQLite mlflow.db does not exist yet, registry listing returns [] without booting MLflow."""
    from app.core.config import get_settings
    from mlops.mlflow_tracker import list_mlflow_registry_summary

    missing_db = tmp_path / "missing_mlflow.db"
    monkeypatch.setattr(get_settings(), "MLFLOW_TRACKING_URI", f"sqlite:///{missing_db.as_posix()}")
    assert list_mlflow_registry_summary() == []
    assert not missing_db.exists()


def test_alembic_head_detection_matches_script_directory():
    """Fast local Alembic head scanner must match Alembic ScriptDirectory.get_heads()."""
    from alembic.config import Config as AlembicConfig
    from alembic.script import ScriptDirectory
    from scripts.start_production import ROOT, _expected_alembic_heads

    cfg = AlembicConfig(str(ROOT / "backend" / "alembic.ini"))
    cfg.set_main_option("script_location", str(ROOT / "backend" / "alembic"))
    expected = set(ScriptDirectory.from_config(cfg).get_heads())
    assert _expected_alembic_heads() == expected


def test_fast_bootstrap_check_on_uninitialized_sqlite(tmp_path, monkeypatch):
    """Fast-path check returns False cleanly when schema/data are missing, without throwing."""
    from sqlalchemy import create_engine
    from app.core.config import get_settings
    from scripts import start_production

    empty_db = tmp_path / "empty.db"
    test_engine = create_engine(f"sqlite:///{empty_db.as_posix()}")
    monkeypatch.setattr(start_production, "engine", test_engine)
    try:
        assert start_production._fast_bootstrap_check(get_settings(), Path(tmp_path / "models")) is False
    finally:
        test_engine.dispose()
