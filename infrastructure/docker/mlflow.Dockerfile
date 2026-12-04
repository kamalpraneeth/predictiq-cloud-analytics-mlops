FROM python:3.11-slim

ENV PIP_NO_CACHE_DIR=1
WORKDIR /mlflow

RUN apt-get update && apt-get install -y --no-install-recommends curl \
    && rm -rf /var/lib/apt/lists/* \
    && pip install mlflow==3.18.0 psycopg2-binary==2.9.10

EXPOSE 5000

CMD ["mlflow", "server", "--host", "0.0.0.0", "--port", "5000", "--backend-store-uri", "postgresql+psycopg2://predictiq:predictiq_pass@postgres:5432/mlflow_db", "--default-artifact-root", "/mlflow/artifacts"]
