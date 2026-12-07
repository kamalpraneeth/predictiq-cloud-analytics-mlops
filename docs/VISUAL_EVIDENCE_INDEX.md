# PredictIQ Visual Evidence & Verification Index

This index links supplementary screenshots and raw verification artifacts kept out of the primary [`README.md`](../README.md) to keep the main repository page lightweight (`20` embedded screenshots totaling **`2.98 MB`**).

---

## Supplementary Live Application Captures

| Capture | Description | File |
| :--- | :--- | :--- |
| **Model Monitoring & Evidently Drift** | Live Evidently AI feature/prediction drift audit, PSI tracking, and retraining triggers | [deployed_10_model_monitoring.png](screenshots/deployed_10_model_monitoring.png) |
| **Reports & Power BI Export Center** | PDF, CSV, Excel, JSON report generator and Power BI Star Schema / `.pbix` downloads | [deployed_12_reports_powerbi.png](screenshots/deployed_12_reports_powerbi.png) |
| **Synthetic Demo Data Management** | Read-only demo Data Management catalog (`[SYNTHETIC DEMO]` isolation view) | [deployed_03_data_management.png](screenshots/deployed_03_data_management.png) |
| **Light Theme Executive Overview** | Full light-mode theme toggle verification on live Render deployment | [deployed_13_executive_toggled_theme.png](screenshots/deployed_13_executive_toggled_theme.png) |
| **Mobile Responsive Executive View** | `390 × 844` mobile viewport layout check on live Render deployment | [deployed_14_mobile_executive.png](screenshots/deployed_14_mobile_executive.png) |

---

## Structured Machine-Readable Evidence Artifacts

| Area | Verification Artifacts & Documentation |
| :--- | :--- |
| **Real AWS Deployment & Terraform (Phase 18)** | [AWS_VERIFICATION.md](../AWS_VERIFICATION.md) · [CLOUD_COST_REPORT.md](../CLOUD_COST_REPORT.md) · [aws_live_verification.json](aws_live_verification.json) · [aws_app_live_eval.json](aws_app_live_eval.json) · [aws_cleanup_verification.json](aws_cleanup_verification.json) · [docs/AWS_DEPLOYMENT.md](AWS_DEPLOYMENT.md) |
| **Docker & Kubernetes (`kind` + Calico + HPA)** | [KUBERNETES_VERIFICATION.md](../KUBERNETES_VERIFICATION.md) · [infrastructure/helm/predictiq](../infrastructure/helm/predictiq) · [docker-compose.yml](../docker-compose.yml) |
| **Prometheus, Alertmanager & Grafana** | [monitoring/prometheus.yml](../monitoring/prometheus.yml) · [monitoring/alert_rules.yml](../monitoring/alert_rules.yml) · [monitoring/alertmanager.yml](../monitoring/alertmanager.yml) · [monitoring/grafana/dashboards/predictiq_overview.json](../monitoring/grafana/dashboards/predictiq_overview.json) |
| **User-Owned Dataset Analysis (CSV/Excel/JSON)** | [docs/USER_DATASET_GUIDE.md](USER_DATASET_GUIDE.md) · [tests/test_user_owned_datasets_e2e.py](../tests/test_user_owned_datasets_e2e.py) |
| **ML Benchmarks, GenAI & Security Audits** | [docs/evaluation_comparison.json](evaluation_comparison.json) · [MLOPS_VERIFICATION.md](../MLOPS_VERIFICATION.md) · [GENAI_EVALUATION.md](../GENAI_EVALUATION.md) · [SECURITY_AUDIT.md](../SECURITY_AUDIT.md) · [PERFORMANCE_BENCHMARKS.md](../PERFORMANCE_BENCHMARKS.md) · [FINAL_ENTERPRISE_AUDIT.md](../FINAL_ENTERPRISE_AUDIT.md) |
