"""Pytest configuration with isolated temporary SQLite DB, storage, and MLflow paths."""

import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT))

# Configure isolated test environment BEFORE importing app modules
_TEST_ROOT = ROOT / "data" / "_pytest_tmp"
_TEST_ROOT.mkdir(parents=True, exist_ok=True)
os.environ["DATABASE_URL"] = f"sqlite:///{(_TEST_ROOT / 'test_predictiq.db').as_posix()}"
os.environ["LOCAL_DATA_DIR"] = str(_TEST_ROOT)
os.environ["MLFLOW_TRACKING_URI"] = f"sqlite:///{(_TEST_ROOT / 'test_mlflow.db').as_posix()}"
os.environ["MLFLOW_ARTIFACT_ROOT"] = str(_TEST_ROOT / "mlartifacts")
os.environ["SCHEDULER_ENABLED"] = "false"
os.environ["AUTH_RATE_LIMIT_MAX_ATTEMPTS"] = "200"

from fastapi.testclient import TestClient  # noqa: E402
from app.core.config import get_settings  # noqa: E402
from app.core.database import Base, SessionLocal, engine  # noqa: E402
from app.core.rate_limiter import auth_rate_limiter, inference_rate_limiter  # noqa: E402
from app.main import app  # noqa: E402
from app.services.auth_service import ensure_demo_users  # noqa: E402


@pytest.fixture(scope="session", autouse=True)
def setup_test_database():
    get_settings.cache_clear()
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        ensure_demo_users(db)
    finally:
        db.close()
    yield
    Base.metadata.drop_all(bind=engine)
    engine.dispose()


@pytest.fixture(autouse=True)
def reset_limiter():
    auth_rate_limiter.reset()
    inference_rate_limiter.reset()
    yield
    auth_rate_limiter.reset()
    inference_rate_limiter.reset()


@pytest.fixture(scope="session")
def client():
    with TestClient(app) as c:
        yield c


def _login_headers(client: TestClient, email: str, password: str) -> dict:
    res = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert res.status_code == 200, res.text
    return {"Authorization": f"Bearer {res.json()['access_token']}"}


@pytest.fixture(scope="session")
def admin_headers(client: TestClient):
    return _login_headers(client, "admin@predictiq.ai", "PredictIQ#Admin2026")


@pytest.fixture(scope="session")
def analyst_headers(client: TestClient):
    return _login_headers(client, "analyst@predictiq.ai", "PredictIQ#Analyst2026")


@pytest.fixture(scope="session")
def viewer_headers(client: TestClient):
    return _login_headers(client, "viewer@predictiq.ai", "PredictIQ#Viewer2026")
