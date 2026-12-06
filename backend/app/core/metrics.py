"""Prometheus telemetry metrics for API, memory/CPU, DB pool, ML inference, drift, and GenAI RAG."""

from prometheus_client import CONTENT_TYPE_LATEST, Counter, Gauge, Histogram, generate_latest

HTTP_REQUEST_COUNT = Counter(
    "predictiq_http_requests_total",
    "Total HTTP API requests",
    ["method", "endpoint", "status_code"],
)

HTTP_REQUEST_LATENCY = Histogram(
    "predictiq_http_request_duration_seconds",
    "HTTP request latency in seconds",
    ["method", "endpoint"],
    buckets=(0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0, 10.0),
)

HTTP_ERROR_COUNT = Counter(
    "predictiq_http_errors_total",
    "Total HTTP 4xx/5xx responses",
    ["method", "endpoint", "status_code"],
)

PREDICTION_COUNT = Counter(
    "predictiq_predictions_total",
    "Total ML inference predictions served",
    ["task_type", "mode"],
)

INFERENCE_LATENCY = Histogram(
    "predictiq_inference_duration_seconds",
    "Model inference execution duration",
    ["task_type"],
)

TRAINING_DURATION = Histogram(
    "predictiq_training_duration_seconds",
    "ML model training pipeline duration",
    ["task_type"],
)

ETL_DURATION = Histogram(
    "predictiq_etl_duration_seconds",
    "ETL pipeline execution duration",
    ["dataset_type"],
)

ETL_FAILURES = Counter(
    "predictiq_etl_failures_total",
    "Total ETL pipeline failures",
    ["dataset_type"],
)

DRIFT_SHARE_GAUGE = Gauge(
    "predictiq_model_drift_share",
    "Latest observed feature drift share by task domain",
    ["task_type"],
)

MODEL_ALERTS_OPEN_GAUGE = Gauge(
    "predictiq_model_alerts_open",
    "Count of currently open model degradation or drift alerts",
)

RAG_QUERY_COUNT = Counter(
    "predictiq_rag_queries_total",
    "Total GenAI RAG assistant queries by provider and status",
    ["provider", "status"],
)

RAG_QUERY_LATENCY = Histogram(
    "predictiq_rag_query_duration_seconds",
    "End-to-end GenAI RAG query duration",
    ["provider"],
)

PROCESS_RSS_MB_GAUGE = Gauge(
    "predictiq_process_rss_mb",
    "Current API process resident set size (MB)",
)

CONTAINER_MEMORY_MB_GAUGE = Gauge(
    "predictiq_container_memory_mb",
    "Current Linux cgroup container memory usage (MB)",
)

DB_POOL_CHECKED_OUT_GAUGE = Gauge(
    "predictiq_db_pool_checked_out",
    "Active checked-out SQLAlchemy database connections",
)

APP_HEALTH_GAUGE = Gauge(
    "predictiq_app_health_status",
    "Application health status (1 = healthy, 0 = degraded)",
)
APP_HEALTH_GAUGE.set(1)


def render_prometheus_metrics() -> tuple[bytes, str]:
    return generate_latest(), CONTENT_TYPE_LATEST
