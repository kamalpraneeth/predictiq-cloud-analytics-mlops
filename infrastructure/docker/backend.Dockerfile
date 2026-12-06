FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

RUN apt-get update && apt-get upgrade -y --no-install-recommends && apt-get install -y --no-install-recommends \
    build-essential \
    libpq-dev \
    curl \
    && rm -rf /var/lib/apt/lists/*

COPY backend/requirements.txt /app/backend/requirements.txt
RUN pip install --upgrade pip "setuptools>=80.9.0" "wheel>=0.46.2" "jaraco.context>=6.1.0" \
    && pip install -r /app/backend/requirements.txt \
    && pip install --upgrade --force-reinstall --no-deps "setuptools>=80.9.0" "wheel>=0.46.2" "jaraco.context>=6.1.0" \
    && rm -rf /usr/local/lib/python3.11/ensurepip/_bundled/*.whl \
    && find /usr/local/lib/python3.11/site-packages -maxdepth 1 -name "setuptools-70.*" -exec rm -rf {} +

COPY backend /app/backend
COPY data_engineering /app/data_engineering
COPY analytics /app/analytics
COPY ml_pipelines /app/ml_pipelines
COPY mlops /app/mlops
COPY scripts /app/scripts
COPY powerbi /app/powerbi

RUN mkdir -p /app/data/raw /app/data/processed /app/data/synthetic /app/data/models /app/data/exports /app/mlartifacts \
    && useradd -m -u 10001 predictiq && chown -R predictiq:predictiq /app

USER predictiq
WORKDIR /app/backend

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
  CMD curl -fsS http://127.0.0.1:8000/api/v1/health || exit 1

CMD ["sh", "-c", "alembic upgrade head && uvicorn app.main:app --host 0.0.0.0 --port 8000"]
