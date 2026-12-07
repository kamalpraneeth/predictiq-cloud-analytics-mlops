"""PredictIQ FastAPI entry point with security headers, CSRF guard, bounded concurrency, tracing & lifespan."""

import asyncio
import gc
import os
import sys
import time
import uuid
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.gzip import GZipMiddleware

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
from app.services.analytics_service import invalidate_analytics_cache  # noqa: E402
from app.services.auth_service import ensure_demo_users  # noqa: E402
from app.services.scheduler_service import start_scheduler, stop_scheduler  # noqa: E402

settings = get_settings()
configure_logging(settings.LOG_LEVEL)
logger = get_logger("predictiq.main")

_HEAVY_PREFIXES = (
    "/api/v1/training/run",
    "/api/v1/reports/powerbi-bundle",
    "/api/v1/reports/export",
    "/api/v1/monitoring/run",
    "/api/v1/predictions/churn/batch",
)
_HEAVY_SEMAPHORE = asyncio.Semaphore(max(1, settings.MAX_CONCURRENT_HEAVY_REQUESTS))


def _init_optional_opentelemetry(fastapi_app: FastAPI) -> None:
    """Enable OpenTelemetry tracing cleanly when OTEL_ENABLED=true and SDK is installed."""
    if not settings.OTEL_ENABLED:
        return
    try:
        from opentelemetry import trace
        from opentelemetry.sdk.resources import Resource
        from opentelemetry.sdk.trace import TracerProvider
        from opentelemetry.sdk.trace.export import BatchSpanProcessor, ConsoleSpanExporter

        resource = Resource.create(
            {"service.name": settings.OTEL_SERVICE_NAME, "service.version": settings.APP_VERSION}
        )
        provider = TracerProvider(resource=resource)
        if settings.OTEL_EXPORTER_OTLP_ENDPOINT:
            from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter

            provider.add_span_processor(
                BatchSpanProcessor(OTLPSpanExporter(endpoint=settings.OTEL_EXPORTER_OTLP_ENDPOINT))
            )
        else:
            provider.add_span_processor(BatchSpanProcessor(ConsoleSpanExporter()))
        trace.set_tracer_provider(provider)
        try:
            from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor

            FastAPIInstrumentor.instrument_app(fastapi_app)
        except Exception:
            pass
        logger.info("OpenTelemetry tracer initialized", extra={"service": settings.OTEL_SERVICE_NAME})
    except Exception as exc:
        logger.warning("OpenTelemetry skipped: %s", exc)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    if os.environ.get("PREDIQ_BOOTSTRAP_MANAGED") != "1":
        Base.metadata.create_all(bind=engine)
        db = SessionLocal()
        try:
            ensure_demo_users(db)
        finally:
            db.close()
    start_scheduler()
    logger.info("PredictIQ API started", extra={"env": settings.APP_ENV, "version": settings.APP_VERSION})
    yield
    stop_scheduler()
    invalidate_analytics_cache()
    engine.dispose()
    gc.collect()
    logger.info("PredictIQ API gracefully shut down")


app = FastAPI(
    title="PredictIQ – Enterprise Predictive Analytics & Cloud Intelligence Platform",
    description=(
        "Transform business data into actionable intelligence through predictive analytics, "
        "machine learning, business intelligence and AI-powered insights."
    ),
    version=settings.APP_VERSION,
    docs_url="/docs",
    redoc_url="/redoc",
    openapi_url="/openapi.json",
    lifespan=lifespan,
)
_init_optional_opentelemetry(app)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "X-API-Key", "X-CSRF-Token", "X-Request-ID", "traceparent"],
)
app.add_middleware(GZipMiddleware, minimum_size=1024)


def _normalize_metrics_path(path: str) -> str:
    """Avoid Prometheus high-cardinality label explosion on numeric/UUID path IDs."""
    parts = path.split("/")
    out = []
    for seg in parts:
        if seg.isdigit() or (len(seg) >= 16 and all(c in "0123456789abcdef-" for c in seg.lower())):
            out.append("{id}")
        else:
            out.append(seg)
    return "/".join(out)


@app.middleware("http")
async def security_headers_and_telemetry_middleware(request: Request, call_next):
    request_id = request.headers.get("X-Request-ID") or uuid.uuid4().hex[:16]
    traceparent = request.headers.get("traceparent") or f"00-{uuid.uuid4().hex}-{uuid.uuid4().hex[:16]}-01"
    request.state.request_id = request_id
    request.state.traceparent = traceparent

    # CSRF defense-in-depth for cookie-authenticated state-changing requests
    if (
        request.method in ("POST", "PUT", "PATCH", "DELETE")
        and request.cookies
        and "authorization" not in request.headers
        and "x-api-key" not in request.headers
        and request.url.path.startswith(settings.API_V1_PREFIX)
        and not request.url.path.endswith(("/auth/login", "/auth/demo", "/auth/register", "/auth/refresh"))
    ):
        origin = (request.headers.get("origin") or "").rstrip("/")
        if origin and origin not in settings.cors_origins_list:
            return JSONResponse(
                status_code=403,
                content={"detail": "CSRF origin validation failed.", "error_code": "CSRF_BLOCKED"},
            )

    start = time.perf_counter()
    path = request.url.path
    is_heavy = any(path.startswith(p) for p in _HEAVY_PREFIXES)
    if is_heavy:
        async with _HEAVY_SEMAPHORE:
            response = await call_next(request)
    else:
        response = await call_next(request)

    elapsed = time.perf_counter() - start
    metric_path = _normalize_metrics_path(path)
    status_str = str(response.status_code)
    HTTP_REQUEST_COUNT.labels(request.method, metric_path, status_str).inc()
    HTTP_REQUEST_LATENCY.labels(request.method, metric_path).observe(elapsed)
    if response.status_code >= 400:
        HTTP_ERROR_COUNT.labels(request.method, metric_path, status_str).inc()

    response.headers.setdefault("X-Request-ID", request_id)
    response.headers.setdefault("traceparent", traceparent)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "SAMEORIGIN")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    response.headers.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
    response.headers.setdefault("Cross-Origin-Opener-Policy", "same-origin")
    response.headers.setdefault("Cross-Origin-Resource-Policy", "same-origin")
    response.headers.setdefault("X-XSS-Protection", "0")
    if not path.startswith(("/docs", "/redoc")):
        response.headers.setdefault(
            "Content-Security-Policy",
            "default-src 'self'; script-src 'self' 'unsafe-inline' 'unsafe-eval'; "
            "style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; "
            "connect-src 'self' https:; font-src 'self' data:; frame-ancestors 'self'; object-src 'none'; base-uri 'self'",
        )
    if settings.APP_ENV.lower() == "production":
        response.headers.setdefault(
            "Strict-Transport-Security", "max-age=31536000; includeSubDomains"
        )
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


class _CachedStaticFiles(StaticFiles):
    async def get_response(self, path: str, scope):
        response = await super().get_response(path, scope)
        if response.status_code == 200:
            response.headers.setdefault("Cache-Control", "public, max-age=31536000, immutable")
        return response


_SPA_DIST_DIR = PROJECT_ROOT / "frontend" / "dist"
if settings.SERVE_FRONTEND_SPA and (_SPA_DIST_DIR / "index.html").exists():
    assets_dir = _SPA_DIST_DIR / "assets"
    if assets_dir.exists():
        app.mount("/assets", _CachedStaticFiles(directory=str(assets_dir)), name="spa_assets")

    @app.get("/", include_in_schema=False)
    def serve_spa_root():
        return FileResponse(_SPA_DIST_DIR / "index.html", headers={"Cache-Control": "no-cache"})

    @app.get("/{full_path:path}", include_in_schema=False)
    def serve_spa_fallback(full_path: str):
        if full_path.startswith(("api/", "docs", "redoc", "openapi.json")):
            return JSONResponse(status_code=404, content={"detail": "Not Found"})
        candidate = (_SPA_DIST_DIR / full_path).resolve()
        if candidate.is_file() and str(candidate).startswith(str(_SPA_DIST_DIR.resolve())):
            return FileResponse(candidate)
        return FileResponse(_SPA_DIST_DIR / "index.html", headers={"Cache-Control": "no-cache"})
else:

    @app.get("/", tags=["Root"])
    def root() -> dict:
        return {
            "name": settings.APP_NAME,
            "version": settings.APP_VERSION,
            "edition": "Enterprise Cloud",
            "status": "online",
            "docs": "/docs",
            "metrics": f"{settings.API_V1_PREFIX}/metrics",
        }
