FROM python:3.12-slim

ENV PIP_NO_CACHE_DIR=1
WORKDIR /mlflow

RUN apt-get update && apt-get upgrade -y --no-install-recommends && apt-get install -y --no-install-recommends curl \
    && rm -rf /var/lib/apt/lists/* \
    && pip install --upgrade pip \
    && pip install mlflow==3.18.0 psycopg2-binary==2.9.10 \
    && rm -rf /usr/local/lib/python3.12/ensurepip/_bundled/*.whl \
    && useradd -m -u 10001 mlflow && mkdir -p /mlflow/artifacts && chown -R mlflow:mlflow /mlflow

USER mlflow
EXPOSE 5000

HEALTHCHECK --interval=30s --timeout=5s --retries=3 \
  CMD curl -fsS http://127.0.0.1:5000/ >/dev/null || exit 1

CMD ["mlflow", "server", "--host", "0.0.0.0", "--port", "5000", "--backend-store-uri", "postgresql+psycopg2://predictiq:predictiq_pass@postgres:5432/mlflow_db", "--default-artifact-root", "/mlflow/artifacts"]
