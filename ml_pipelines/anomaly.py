"""Unsupervised anomaly detection using Isolation Forest (statistical deviations, not fraud proof)."""

from pathlib import Path
from typing import Any, Dict, List, Tuple

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import IsolationForest
from sklearn.impute import SimpleImputer
from sklearn.metrics import f1_score, precision_score, recall_score
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

ANOMALY_FEATURES = [
    "amount",
    "quantity",
    "hour_of_day",
    "velocity_24h",
    "distance_from_home_km",
    "amount_per_unit",
    "log_amount",
    "is_night_transaction",
]


def _ensure_anomaly_features(df: pd.DataFrame) -> pd.DataFrame:
    out = df.copy()
    if "amount_per_unit" not in out.columns:
        out["amount_per_unit"] = out["amount"] / np.maximum(out["quantity"], 1)
    if "log_amount" not in out.columns:
        out["log_amount"] = np.log1p(np.maximum(out["amount"], 0.0))
    if "is_night_transaction" not in out.columns:
        out["is_night_transaction"] = out["hour_of_day"].isin([0, 1, 2, 3, 4, 23]).astype(int)
    else:
        out["is_night_transaction"] = out["is_night_transaction"].astype(int)
    return out


def _explain_anomaly_row(z_row: np.ndarray, features: List[str]) -> str:
    top_idx = np.argsort(np.abs(z_row))[::-1][:2]
    reasons = [f"{features[i]} ({z_row[i]:+.1f}σ)" for i in top_idx]
    return f"Statistical deviation driven by {', '.join(reasons)}; requires analyst verification (not confirmed fraud)."


def train_and_evaluate_anomalies(
    anom_df: pd.DataFrame,
    artifact_dir: Path,
    contamination: float = 0.05,
) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    df = _ensure_anomaly_features(anom_df)
    features = [c for c in ANOMALY_FEATURES if c in df.columns]
    X = df[features]

    pipe = Pipeline(
        [
            ("imputer", SimpleImputer(strategy="median")),
            ("scaler", StandardScaler()),
            (
                "isolation_forest",
                IsolationForest(
                    n_estimators=200,
                    contamination=contamination,
                    random_state=42,
                    n_jobs=1,
                ),
            ),
        ]
    )
    pipe.fit(X)

    X_scaled = pipe.named_steps["scaler"].transform(pipe.named_steps["imputer"].transform(X))
    raw_decision = pipe.named_steps["isolation_forest"].decision_function(X_scaled)
    anomaly_scores = np.round(-raw_decision, 4)
    is_anomaly = pipe.predict(X) == -1

    scored = df.copy()
    scored["anomaly_score"] = anomaly_scores
    scored["is_anomaly"] = is_anomaly

    metrics: Dict[str, Any] = {
        "transactions_scored": int(len(scored)),
        "anomalies_detected": int(is_anomaly.sum()),
        "anomaly_rate_pct": round(float(is_anomaly.mean()) * 100.0, 2),
        "contamination_param": contamination,
        "mean_anomaly_score": round(float(np.mean(anomaly_scores)), 4),
        "max_anomaly_score": round(float(np.max(anomaly_scores)), 4),
    }

    if "ground_truth_anomaly" in scored.columns and scored["ground_truth_anomaly"].notna().all():
        gt = scored["ground_truth_anomaly"].astype(int).to_numpy()
        pred_bin = is_anomaly.astype(int)
        metrics["precision_vs_benchmark"] = round(float(precision_score(gt, pred_bin, zero_division=0)), 4)
        metrics["recall_vs_benchmark"] = round(float(recall_score(gt, pred_bin, zero_division=0)), 4)
        metrics["f1_vs_benchmark"] = round(float(f1_score(gt, pred_bin, zero_division=0)), 4)

    anom_mean = np.abs(np.mean(X_scaled[is_anomaly], axis=0)) if np.any(is_anomaly) else np.zeros(len(features))
    total_dev = float(np.sum(anom_mean)) or 1.0
    feature_imp = sorted(
        [
            {"feature": f, "importance": round(float(v / total_dev), 4), "shap_mean_abs": round(float(v), 4)}
            for f, v in zip(features, anom_mean)
        ],
        key=lambda x: x["importance"],
        reverse=True,
    )

    artifact_dir.mkdir(parents=True, exist_ok=True)
    saved_path = artifact_dir / "anomaly_IsolationForest.joblib"
    joblib.dump(pipe, saved_path)

    counts, bin_edges = np.histogram(anomaly_scores, bins=12)
    score_distribution = [
        {
            "bucket": f"{bin_edges[i]:.2f}..{bin_edges[i+1]:.2f}",
            "count": int(counts[i]),
            "is_high_risk_zone": bool(bin_edges[i] >= 0.0),
        }
        for i in range(len(counts))
    ]

    flagged_idx = scored.index[scored["is_anomaly"]].tolist()
    flagged_sorted = sorted(flagged_idx, key=lambda idx: float(scored.loc[idx, "anomaly_score"]), reverse=True)
    flagged_list = []
    for idx in flagged_sorted[:100]:
        r = scored.loc[idx]
        pos_in_arr = scored.index.get_loc(idx)
        z_row = X_scaled[pos_in_arr] if isinstance(pos_in_arr, int) else X_scaled[0]
        ts_val = r.get("timestamp")
        flagged_list.append(
            {
                "transaction_id": str(r["transaction_id"]),
                "timestamp": ts_val.isoformat() if hasattr(ts_val, "isoformat") else str(ts_val),
                "customer_id": str(r["customer_id"]),
                "category": str(r.get("category", "General")),
                "region": str(r.get("region", "Global")),
                "amount": round(float(r["amount"]), 2),
                "quantity": int(r["quantity"]),
                "hour_of_day": int(r["hour_of_day"]),
                "velocity_24h": int(r["velocity_24h"]),
                "distance_from_home_km": round(float(r["distance_from_home_km"]), 2),
                "anomaly_score": float(r["anomaly_score"]),
                "explanation": _explain_anomaly_row(z_row, features),
            }
        )

    scatter_sample = scored.sample(n=min(250, len(scored)), random_state=42)
    scatter_points = [
        {
            "transaction_id": str(r["transaction_id"]),
            "amount": round(float(r["amount"]), 2),
            "distance_from_home_km": round(float(r["distance_from_home_km"]), 2),
            "velocity_24h": int(r["velocity_24h"]),
            "anomaly_score": float(r["anomaly_score"]),
            "is_anomaly": bool(r["is_anomaly"]),
        }
        for _, r in scatter_sample.iterrows()
    ]

    primary_score = metrics.get("f1_vs_benchmark", metrics["anomaly_rate_pct"])

    return (
        {
            "algorithm": "IsolationForest",
            "hyperparameters": {"n_estimators": 200, "contamination": contamination},
            "metrics": metrics,
            "primary_metric_name": "f1_vs_benchmark" if "f1_vs_benchmark" in metrics else "anomaly_rate_pct",
            "primary_metric_value": float(primary_score),
            "feature_importance": {
                "features": feature_imp,
                "shap_method": "anomaly_zscore_attribution",
                "note": "Normalized absolute feature z-score shift for isolated anomalies.",
            },
            "artifact_path": str(saved_path),
            "extra_payload": {"score_distribution": score_distribution, "scatter_points": scatter_points},
        },
        {
            "summary": metrics,
            "score_distribution": score_distribution,
            "scatter_points": scatter_points,
            "flagged_transactions": flagged_list,
            "scored_records": scored[["transaction_id", "anomaly_score", "is_anomaly"]].to_dict(
                orient="records"
            ),
        },
    )


def evaluate_independent_anomaly_benchmark(random_state: int = 42) -> Dict[str, Any]:
    """Evaluate IsolationForest on an independent external dataset (sklearn Breast Cancer WDBC)."""
    from sklearn.datasets import load_breast_cancer
    from sklearn.metrics import roc_auc_score

    bunch = load_breast_cancer(as_frame=True)
    df = bunch.frame.copy()
    # Benign (target=1) as majority normal reference; subset of Malignant (target=0) as rare out-of-distribution anomalies
    normals = df[df["target"] == 1].drop(columns=["target"])
    outliers = df[df["target"] == 0].drop(columns=["target"]).sample(n=40, random_state=random_state)

    X_eval = pd.concat([normals, outliers], axis=0, ignore_index=True)
    y_true_anom = np.concatenate([np.zeros(len(normals), dtype=int), np.ones(len(outliers), dtype=int)])
    contam = round(float(len(outliers) / len(X_eval)), 4)

    pipe = Pipeline(
        [
            ("scaler", StandardScaler()),
            ("isolation_forest", IsolationForest(n_estimators=200, contamination=contam, random_state=random_state, n_jobs=1)),
        ]
    )
    pipe.fit(X_eval)
    scores = -pipe.named_steps["isolation_forest"].decision_function(pipe.named_steps["scaler"].transform(X_eval))
    preds = (pipe.predict(X_eval) == -1).astype(int)

    return {
        "benchmark_dataset": "UCI/WDBC Breast Cancer (sklearn.datasets.load_breast_cancer, rare-class split)",
        "total_rows": int(len(X_eval)),
        "true_anomalies": int(y_true_anom.sum()),
        "contamination": contam,
        "roc_auc": round(float(roc_auc_score(y_true_anom, scores)), 4),
        "precision": round(float(precision_score(y_true_anom, preds, zero_division=0)), 4),
        "recall": round(float(recall_score(y_true_anom, preds, zero_division=0)), 4),
        "f1": round(float(f1_score(y_true_anom, preds, zero_division=0)), 4),
    }
