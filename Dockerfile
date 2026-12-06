# Multi-stage Production Dockerfile for Hugging Face Spaces (port 7860) & Cloud PaaS
# Stage 1: Build React + TypeScript SPA
FROM node:22-alpine AS frontend-builder
WORKDIR /build
COPY frontend/package*.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
ARG VITE_API_BASE_URL=/api/v1
ENV VITE_API_BASE_URL=${VITE_API_BASE_URL}
RUN npm run build

# Stage 2: FastAPI + ML Runtime + Pre-baked Deterministic ML Artifacts
FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PYTHONPATH=/app/backend:/app \
    APP_ENV=production \
    ENABLE_DEMO_ACCOUNTS=false \
    ENABLE_PUBLIC_DEMO=true \
    SERVE_FRONTEND_SPA=true \
    REPORTING_CUTOFF_DATE=2026-12-04 \
    DO_NOT_TRACK=1 \
    OMP_NUM_THREADS=1 \
    OPENBLAS_NUM_THREADS=1 \
    MKL_NUM_THREADS=1 \
    NUMEXPR_NUM_THREADS=1 \
    MALLOC_ARENA_MAX=2 \
    MPLCONFIGDIR=/tmp/mpl \
    LOCAL_DATA_DIR=/app/data \
    PRETRAINED_MODELS_DIR=/app/pretrained_models \
    MLFLOW_TRACKING_URI=sqlite:////app/data/mlflow.db \
    MLFLOW_ARTIFACT_ROOT=/app/mlartifacts \
    PORT=7860

RUN apt-get update && apt-get upgrade -y --no-install-recommends && apt-get install -y --no-install-recommends \
    libgomp1 \
    curl \
    && rm -rf /var/lib/apt/lists/*

# Use UID 1000 cleanly for Hugging Face Spaces non-root execution
RUN useradd -m -u 1000 appuser

WORKDIR /app

COPY backend/requirements.txt ./backend/requirements.txt
RUN pip install --upgrade pip "setuptools>=80.9.0" "wheel>=0.46.2" "jaraco.context>=6.1.0" \
    && pip install -r backend/requirements.txt \
    && pip install --upgrade --force-reinstall --no-deps "setuptools>=80.9.0" "wheel>=0.46.2" "jaraco.context>=6.1.0" \
    && rm -rf /usr/local/lib/python3.11/ensurepip/_bundled/*.whl \
    && find /usr/local/lib/python3.11/site-packages -maxdepth 1 -name "setuptools-70.*" -exec rm -rf {} + \
    && python -c "import importlib.metadata as m; v=m.version('setuptools'); print('Verified setuptools:', v); assert int(v.split('.')[0]) >= 78"

COPY backend ./backend
COPY data_engineering ./data_engineering
COPY analytics ./analytics
COPY ml_pipelines ./ml_pipelines
COPY mlops ./mlops
# AI assistant routes and service live inside backend/app/api/routes/assistant.py and backend/app/services/assistant_service.py
COPY scripts ./scripts
COPY docs/evaluation_comparison.json docs/ARCHITECTURE.md docs/DEMO_GUIDE.md docs/TROUBLESHOOTING.md ./docs/
COPY README.md ./README.md
COPY powerbi/sql/create_powerbi_views.sql ./powerbi/sql/create_powerbi_views.sql

# Pre-bake deterministic seed=42 ML .joblib artifacts without shipping any dev DB or credentials
RUN SECRET_KEY="build_time_ephemeral_key_0123456789abcdef0123456789" \
    APP_ENV="development" \
    DATABASE_URL="sqlite:////tmp/bake.db" \
    LOCAL_DATA_DIR="/tmp/bake_data" \
    MLFLOW_TRACKING_URI="sqlite:////tmp/bake_mlflow.db" \
    MLFLOW_ARTIFACT_ROOT="/tmp/bake_mlartifacts" \
    python scripts/seed_demo_data.py && \
    SECRET_KEY="build_time_ephemeral_key_0123456789abcdef0123456789" \
    APP_ENV="development" \
    DATABASE_URL="sqlite:////tmp/bake.db" \
    LOCAL_DATA_DIR="/tmp/bake_data" \
    MLFLOW_TRACKING_URI="sqlite:////tmp/bake_mlflow.db" \
    MLFLOW_ARTIFACT_ROOT="/tmp/bake_mlartifacts" \
    python scripts/train_all_models.py && \
    mkdir -p /app/pretrained_models && \
    cp -r /tmp/bake_data/models/* /app/pretrained_models/ && \
    rm -rf /tmp/bake.db /tmp/bake_data /tmp/bake_mlflow.db /tmp/bake_mlartifacts /app/mlruns /app/mlartifacts /app/powerbi/sample_data && \
    mkdir -p /app/data/raw /app/data/processed /app/data/synthetic /app/data/exports /app/data/models /app/mlartifacts

COPY powerbi ./powerbi
COPY --from=frontend-builder /build/dist ./frontend/dist

# Production hardening: strip build/test/dev packages & bundled ensurepip wheels from the runtime image
RUN pip uninstall -y setuptools wheel pip-audit pytest pytest-cov moto ruff bandit || true \
    && rm -rf /usr/local/lib/python3.11/ensurepip \
              /usr/local/lib/python3.11/site-packages/setuptools* \
              /usr/local/lib/python3.11/site-packages/pkg_resources* \
              /usr/local/lib/python3.11/site-packages/wheel* \
              /usr/local/lib/python3.11/site-packages/_distutils_hack* \
    && find / -iname "*setuptools-70*" -exec rm -rf {} + 2>/dev/null || true \
    && chown -R appuser:appuser /app

USER appuser

EXPOSE 7860

HEALTHCHECK --interval=30s --timeout=10s --start-period=60s --retries=3 \
    CMD curl -fsS http://127.0.0.1:${PORT}/api/v1/health || exit 1

CMD ["sh", "-c", "python scripts/start_production.py && exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-7860} --workers 1 --proxy-headers --forwarded-allow-ips='*'"]
