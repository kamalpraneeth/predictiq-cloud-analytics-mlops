# Prometheus & Grafana Observability Stack

PredictIQ exposes real-time application, ML, and ETL metrics at `/api/v1/metrics` in Prometheus exposition format.

## Exported Metrics
- `predictiq_http_requests_total` (method, endpoint, status_code)
- `predictiq_http_request_duration_seconds` (latency histogram for p50/p95 tracking)
- `predictiq_http_errors_total` (4xx/5xx error counter)
- `predictiq_predictions_total` (task_type, mode)
- `predictiq_inference_duration_seconds` (task_type)
- `predictiq_training_duration_seconds` (task_type)
- `predictiq_etl_duration_seconds` (dataset_type)
- `predictiq_etl_failures_total` (dataset_type)
- `predictiq_app_health_status` (gauge)

## Launching via Docker Compose Profile
```bash
docker compose --profile monitoring up -d
```
- **Prometheus UI:** http://localhost:9090
- **Grafana UI:** http://localhost:3001 (pre-provisioned with `monitoring/grafana/dashboards/predictiq_overview.json`)
