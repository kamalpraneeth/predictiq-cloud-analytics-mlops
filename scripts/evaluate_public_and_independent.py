"""Evaluate PredictIQ ML pipelines on real Public Datasets vs Synthetic Demo Datasets separately."""

import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT))

from data_engineering.etl import run_etl_pipeline  # noqa: E402
from data_engineering.public_datasets import (  # noqa: E402
    fetch_public_telco_churn,
    fetch_public_uci_online_retail,
)
from data_engineering.synthetic_data import (  # noqa: E402
    generate_anomaly_transactions,
    generate_customer_churn,
    generate_retail_transactions,
)
from ml_pipelines.anomaly import (  # noqa: E402
    evaluate_independent_anomaly_benchmark,
    train_and_evaluate_anomalies,
)
from ml_pipelines.churn import train_and_evaluate_churn  # noqa: E402
from ml_pipelines.forecasting import train_and_evaluate_forecasting  # noqa: E402
from ml_pipelines.segmentation import train_and_evaluate_segmentation  # noqa: E402


def main() -> None:
    report: dict = {"public_datasets": {}, "synthetic_demo_datasets": {}, "independent_anomaly_benchmark": {}}

    with tempfile.TemporaryDirectory() as tmpdir:
        tmp = Path(tmpdir)

        # 1. Public IBM Telco Customer Churn
        try:
            telco_raw, telco_meta = fetch_public_telco_churn()
            telco_clean, telco_etl = run_etl_pipeline(telco_raw, dataset_type="customer_churn")
            churn_runs, _ = train_and_evaluate_churn(telco_clean, artifact_dir=tmp / "pub_churn")
            report["public_datasets"]["ibm_telco_churn"] = {
                "name": telco_meta["name"],
                "license": telco_meta["license"],
                "rows_raw": len(telco_raw),
                "rows_clean": len(telco_clean),
                "quality_after": telco_etl["quality_after"],
                "models": [
                    {
                        "algorithm": r["algorithm"],
                        "val_roc_auc": r["metrics"]["val_roc_auc"],
                        "test_roc_auc": r["metrics"]["roc_auc"],
                        "test_pr_auc": r["metrics"]["pr_auc"],
                        "test_f1": r["metrics"]["f1_score"],
                    }
                    for r in churn_runs
                ],
            }
        except Exception as exc:
            report["public_datasets"]["ibm_telco_churn_error"] = str(exc)

        # 2. Public UCI Online Retail
        try:
            uci_raw, uci_meta = fetch_public_uci_online_retail(max_rows=15000)
            uci_clean, uci_etl = run_etl_pipeline(uci_raw, dataset_type="retail_transactions")
            fc_runs, _ = train_and_evaluate_forecasting(uci_clean, artifact_dir=tmp / "pub_fc", horizon_days=14)
            seg_run, _ = train_and_evaluate_segmentation(uci_clean, artifact_dir=tmp / "pub_seg")
            report["public_datasets"]["uci_online_retail"] = {
                "name": uci_meta["name"],
                "license": uci_meta["license"],
                "rows_raw": len(uci_raw),
                "rows_clean": len(uci_clean),
                "quality_after": uci_etl["quality_after"],
                "forecasting_models": [
                    {
                        "algorithm": r["algorithm"],
                        "val_rmse": r["metrics"]["val_rmse"],
                        "test_rmse": r["metrics"]["rmse"],
                        "test_wape": r["metrics"]["wape"],
                        "walk_forward_rmse": r["metrics"]["walk_forward_rmse"],
                    }
                    for r in fc_runs
                ],
                "segmentation": seg_run["metrics"],
            }
        except Exception as exc:
            report["public_datasets"]["uci_online_retail_error"] = str(exc)

        # 3. Synthetic Demo Datasets (Evaluated strictly separately)
        syn_churn, _ = run_etl_pipeline(generate_customer_churn(n_customers=1200, seed=42), "customer_churn")
        syn_ch_runs, _ = train_and_evaluate_churn(syn_churn, artifact_dir=tmp / "syn_churn")
        syn_ret, _ = run_etl_pipeline(generate_retail_transactions(n_days=400, seed=42), "retail_transactions")
        syn_fc_runs, _ = train_and_evaluate_forecasting(syn_ret, artifact_dir=tmp / "syn_fc", horizon_days=30)
        syn_seg_run, _ = train_and_evaluate_segmentation(syn_ret, artifact_dir=tmp / "syn_seg")
        syn_an_df, _ = run_etl_pipeline(generate_anomaly_transactions(n_rows=1000, seed=42), "anomaly_transactions")
        syn_an_run, _ = train_and_evaluate_anomalies(syn_an_df, artifact_dir=tmp / "syn_anom")

        report["synthetic_demo_datasets"] = {
            "churn": [
                {
                    "algorithm": r["algorithm"],
                    "val_roc_auc": r["metrics"]["val_roc_auc"],
                    "test_roc_auc": r["metrics"]["roc_auc"],
                    "test_pr_auc": r["metrics"]["pr_auc"],
                }
                for r in syn_ch_runs
            ],
            "forecasting": [
                {
                    "algorithm": r["algorithm"],
                    "val_rmse": r["metrics"]["val_rmse"],
                    "test_rmse": r["metrics"]["rmse"],
                    "test_wape": r["metrics"]["wape"],
                    "walk_forward_rmse": r["metrics"]["walk_forward_rmse"],
                }
                for r in syn_fc_runs
            ],
            "segmentation": syn_seg_run["metrics"],
            "anomaly": syn_an_run["metrics"],
        }

        # 4. Independent External Anomaly Detection Benchmark
        report["independent_anomaly_benchmark"] = evaluate_independent_anomaly_benchmark()

    out_path = ROOT / "docs" / "evaluation_comparison.json"
    out_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
