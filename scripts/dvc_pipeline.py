"""Reproducible multi-stage DVC-compatible ML & Data Engineering pipeline runner.

Runs identically under `dvc repro` or standalone `python scripts/dvc_pipeline.py --all`
(used inside GitHub Actions scheduled retraining so heavy training never overloads Render 512MB RAM).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT))

from data_engineering.etl import run_etl_pipeline  # noqa: E402
from data_engineering.synthetic_data import (  # noqa: E402
    generate_anomaly_transactions,
    generate_customer_churn,
    generate_retail_transactions,
)
from data_engineering.validation import evaluate_data_quality  # noqa: E402
from ml_pipelines.anomaly import train_and_evaluate_anomalies  # noqa: E402
from ml_pipelines.churn import train_and_evaluate_churn  # noqa: E402
from ml_pipelines.forecasting import train_and_evaluate_forecasting  # noqa: E402
from ml_pipelines.segmentation import train_and_evaluate_segmentation  # noqa: E402
from mlops.drift_detector import run_evidently_drift_check  # noqa: E402
from mlops.governance import compute_file_sha256, evaluate_promotion_gate  # noqa: E402

OUT_DIR = ROOT / "data" / "dvc_artifacts"


def _load_params() -> Dict[str, Any]:
    with open(ROOT / "params.yaml", "r", encoding="utf-8") as fh:
        return yaml.safe_load(fh)


def _sha256_bytes(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def stage_prepare(params: Dict[str, Any]) -> Dict[str, Any]:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    seed = int(params["seed"])
    syn = params["synthetic"]

    specs = {
        "retail_transactions": generate_retail_transactions(n_days=int(syn["n_days"]), seed=seed),
        "customer_churn": generate_customer_churn(n_customers=int(syn["n_customers"]), seed=seed),
        "anomaly_transactions": generate_anomaly_transactions(n_rows=int(syn["n_anomaly_rows"]), seed=seed),
    }
    manifest: Dict[str, Any] = {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "seed": seed,
        "datasets": {},
    }
    for dtype, raw_df in specs.items():
        cleaned_df, etl_meta = run_etl_pipeline(raw_df, dtype)
        q_rep = evaluate_data_quality(cleaned_df, dtype)
        csv_path = OUT_DIR / f"{dtype}_cleaned.csv"
        csv_bytes = cleaned_df.to_csv(index=False).encode("utf-8")
        csv_path.write_bytes(csv_bytes)
        manifest["datasets"][dtype] = {
            "path": str(csv_path.relative_to(ROOT)).replace("\\", "/"),
            "rows": int(len(cleaned_df)),
            "sha256": _sha256_bytes(csv_bytes),
            "quality_score": q_rep["overall_score"],
            "duplicates_removed": etl_meta.get("duplicates_removed", 0),
        }
    (OUT_DIR / "datasets_manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return manifest


def stage_train(params: Dict[str, Any]) -> Dict[str, Any]:
    import pandas as pd

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    models_root = OUT_DIR / "models"
    retail_df = pd.read_csv(OUT_DIR / "retail_transactions_cleaned.csv")
    churn_df = pd.read_csv(OUT_DIR / "customer_churn_cleaned.csv")
    anom_df = pd.read_csv(OUT_DIR / "anomaly_transactions_cleaned.csv")

    fc_runs, fc_bundle = train_and_evaluate_forecasting(
        retail_df, models_root / "sales_forecasting", horizon_days=int(params["forecasting"]["horizon_days"])
    )
    ch_runs, ch_bundle = train_and_evaluate_churn(
        churn_df,
        models_root / "churn_prediction",
        high_risk_threshold=float(params["churn"]["high_risk_threshold"]),
        medium_risk_threshold=float(params["churn"]["medium_risk_threshold"]),
    )
    seg_run, _ = train_and_evaluate_segmentation(retail_df, models_root / "customer_segmentation")
    anom_run, _ = train_and_evaluate_anomalies(
        anom_df, models_root / "anomaly_detection", contamination=float(params["anomaly"]["contamination"])
    )

    all_tasks = {
        "sales_forecasting": fc_runs,
        "churn_prediction": ch_runs,
        "customer_segmentation": [seg_run],
        "anomaly_detection": [anom_run],
    }

    metrics_out: Dict[str, Any] = {"trained_at_utc": datetime.now(timezone.utc).isoformat(), "tasks": {}}
    cards_out: Dict[str, Any] = {}
    for task, runs in all_tasks.items():
        task_entries = []
        for r in runs:
            passed, gate = evaluate_promotion_gate(task, r, runs)
            sha = compute_file_sha256(Path(r["artifact_path"])) if r.get("artifact_path") else None
            task_entries.append(
                {
                    "algorithm": r["algorithm"],
                    "primary_metric_name": r["primary_metric_name"],
                    "primary_metric_value": r["primary_metric_value"],
                    "val_metric_value": r.get("val_metric_value"),
                    "metrics": r["metrics"],
                    "hpo_summary": r.get("hpo_summary"),
                    "promotion_gate_passed": passed,
                    "promotion_gate": gate,
                    "artifact_sha256": sha,
                }
            )
        metrics_out["tasks"][task] = task_entries
        cards_out[task] = {
            "champion_algorithm": (
                fc_bundle["champion_algorithm"]
                if task == "sales_forecasting"
                else (ch_bundle["champion_algorithm"] if task == "churn_prediction" else runs[0]["algorithm"])
            ),
            "candidates": task_entries,
        }

    (OUT_DIR / "ml_metrics.json").write_text(json.dumps(metrics_out, indent=2), encoding="utf-8")
    (OUT_DIR / "model_cards.json").write_text(json.dumps(cards_out, indent=2), encoding="utf-8")
    return metrics_out


def stage_evaluate(params: Dict[str, Any]) -> Dict[str, Any]:
    import pandas as pd

    metrics = json.loads((OUT_DIR / "ml_metrics.json").read_text(encoding="utf-8"))
    churn_df = pd.read_csv(OUT_DIR / "customer_churn_cleaned.csv")
    mid = len(churn_df) // 2
    drift = run_evidently_drift_check(
        churn_df.iloc[:mid],
        churn_df.iloc[mid:],
        drift_threshold=float(params["monitoring"]["drift_share_threshold"]),
        psi_threshold=float(params["monitoring"]["psi_threshold"]),
    )
    gate_summary = {
        task: {
            "total_candidates": len(entries),
            "passed_gate": sum(1 for e in entries if e["promotion_gate_passed"]),
        }
        for task, entries in metrics["tasks"].items()
    }
    summary = {
        "evaluated_at_utc": datetime.now(timezone.utc).isoformat(),
        "promotion_gates": gate_summary,
        "churn_baseline_drift": {
            "dataset_drift_detected": drift["dataset_drift_detected"],
            "drift_share": drift["drift_share"],
            "avg_psi": drift["avg_psi"],
            "retraining_recommended": drift["retraining_recommended"],
        },
    }
    (OUT_DIR / "gate_and_drift_summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    return summary


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--stage", choices=["prepare", "train", "evaluate"])
    parser.add_argument("--all", action="store_true")
    args = parser.parse_args()
    params = _load_params()

    if args.all or args.stage == "prepare":
        stage_prepare(params)
    if args.all or args.stage == "train":
        stage_train(params)
    if args.all or args.stage == "evaluate":
        out = stage_evaluate(params)
        print(json.dumps(out, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
