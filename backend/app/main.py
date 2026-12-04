"""PredictIQ FastAPI entry point with Prometheus instrumentation, RBAC, and lifespan."""

import sys
import time
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware

PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from app.api.routes import (  # noqa: E402
    analytics,
    assistant,
    auth,
    datasets,
    etl,
    health,
    models,
    monitoring,
    predictions,
    reports,
    settings as settings_route,
    training,
)
from app.core.config import get_settings  # noqa: E402
from app.core.database import Base, SessionLocal, engine  # noqa: E402
from app.core.exceptions import register_exception_handlers  # noqa: E402
from app.core.logging import configure_logging, get_logger  # noqa: E402
from app.core.metrics import (  # noqa: E402
    HTTP_ERROR_COUNT,
    HTTP_REQUEST_COUNT,
    HTTP_REQUEST_LATENCY,
)
import app.models  # noqa: E402, F401
from app.services.auth_service import ensure_demo_users  # noqa: E402
from app.services.scheduler_service import start_scheduler, stop_scheduler  # noqa: E402

settings = get_settings()
configure_logging(settings.LOG_LEVEL)
logger = get_logger("predictiq.main")


@asynccontextmanager
async def lifespan(_app: FastAPI):
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        ensure_demo_users(db)
    finally:
        db.close()
    start_scheduler()
    logger.info("PredictIQ API started", extra={"env": settings.APP_ENV})
    yield
    stop_scheduler()
    logger.info("PredictIQ API stopped")


app = FastAPI(
    title="PredictIQ – Enterprise Predictive Analytics & Cloud Intelligence Platform",
    description=(
        "Unified BI, Data Engineering, Star-Schema SQL Warehouse, ML, SHAP, "
        "MLflow Registry, Evidently Drift Monitoring, Power BI Assets, and AI Assistant."
    ),
    version="1.0.0",
    docs_url="/docs",
    redoc_url="/redoc",
    openapi_url="/openapi.json",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def prometheus_telemetry_middleware(request: Request, call_next):
    start = time.perf_counter()
    response = await call_next(request)
    elapsed = time.perf_counter() - start
    path = request.url.path
    status_str = str(response.status_code)
    HTTP_REQUEST_COUNT.labels(request.method, path, status_str).inc()
    HTTP_REQUEST_LATENCY.labels(request.method, path).observe(elapsed)
    if response.status_code >= 400:
        HTTP_ERROR_COUNT.labels(request.method, path, status_str).inc()
    return response


register_exception_handlers(app)

app.include_router(health.router, prefix=settings.API_V1_PREFIX)
app.include_router(auth.router, prefix=settings.API_V1_PREFIX)
app.include_router(datasets.router, prefix=settings.API_V1_PREFIX)
app.include_router(etl.router, prefix=settings.API_V1_PREFIX)
app.include_router(analytics.router, prefix=settings.API_V1_PREFIX)
app.include_router(training.router, prefix=settings.API_V1_PREFIX)
app.include_router(predictions.router, prefix=settings.API_V1_PREFIX)
app.include_router(models.router, prefix=settings.API_V1_PREFIX)
app.include_router(monitoring.router, prefix=settings.API_V1_PREFIX)
app.include_router(assistant.router, prefix=settings.API_V1_PREFIX)
app.include_router(reports.router, prefix=settings.API_V1_PREFIX)
app.include_router(settings_route.router, prefix=settings.API_V1_PREFIX)


@app.get("/", tags=["Root"])
def root() -> dict:
    return {
        "name": settings.APP_NAME,
        "developer": "Batchu Kamal Praneeth",
        "status": "online",
        "docs": "/docs",
        "metrics": f"{settings.API_V1_PREFIX}/metrics",
    }
