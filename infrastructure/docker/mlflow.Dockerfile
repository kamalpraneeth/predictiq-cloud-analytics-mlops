FROM python:3.11-slim

ENV PIP_NO_CACHE_DIR=1
WORKDIR /mlflow

RUN apt-get update && apt-get upgrade -y --no-install-recommends && apt-get install -y --no-install-recommends curl \
    && rm -rf /var/lib/apt/lists/* \
    && pip install --upgrade pip "setuptools>=80.9.0" "wheel>=0.46.2" "jaraco.context>=6.1.0" \
    && pip install mlflow==3.18.0 psycopg2-binary==2.9.10 \
    && pip install --upgrade --force-reinstall --no-deps "setuptools>=80.9.0" "wheel>=0.46.2" "jaraco.context>=6.1.0" \
    && rm -rf /usr/local/lib/python3.11/ensurepip/_bundled/*.whl \
    && useradd -m -u 10001 mlflow && mkdir -p /mlflow/artifacts && chown -R mlflow:mlflow /mlflow

USER mlflow
EXPOSE 5000

HEALTHCHECK --interval=30s --timeout=5s --retries=3 \
  CMD curl -fsS http://127.0.0.1:5000/ >/dev/null || exit 1

CMD ["mlflow", "server", "--host", "0.0.0.0", "--port", "5000", "--backend-store-uri", "postgresql+psycopg2://predictiq:predictiq_pass@postgres:5432/mlflow_db", "--default-artifact-root", "/mlflow/artifacts"]
