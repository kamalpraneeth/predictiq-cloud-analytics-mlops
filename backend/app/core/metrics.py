"""Prometheus telemetry metrics for API, ML inference, training, and ETL pipelines."""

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
    buckets=(0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0),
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

APP_HEALTH_GAUGE = Gauge(
    "predictiq_app_health_status",
    "Application health status (1 = healthy, 0 = degraded)",
)
APP_HEALTH_GAUGE.set(1)


def render_prometheus_metrics() -> tuple[bytes, str]:
    return generate_latest(), CONTENT_TYPE_LATEST
