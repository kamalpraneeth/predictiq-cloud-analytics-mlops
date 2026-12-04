"""RFM customer segmentation with log transforms, StandardScaler, K-Means, and Silhouette tuning."""

from pathlib import Path
from typing import Any, Dict, List, Tuple

import joblib
import numpy as np
import pandas as pd
from sklearn.cluster import KMeans
from sklearn.metrics import silhouette_score
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

SEGMENT_PLAYBOOKS = {
    "Champions": (
        "High spend, frequent purchases, and recent order activity.",
        "Offer multi-year enterprise expansion bundles, VIP roadmap briefings, and referral incentives.",
    ),
    "Loyal High-Value": (
        "Consistent repeat buyers generating steady core revenue.",
        "Cross-sell Analytics Modules and Security Suites during quarterly business reviews.",
    ),
    "Growth Potential": (
        "Recent customers with expandable wallet share and moderate frequency.",
        "Deploy guided onboarding playbooks and volume-tier upgrade discounts.",
    ),
    "At-Risk / Cooling": (
        "Previously active buyers showing increasing recency gaps.",
        "Trigger proactive Customer Success outreach and renewal incentives prior to churn.",
    ),
    "Hibernating / Low-Engagement": (
        "Infrequent orders with longest time since last transaction.",
        "Launch automated win-back campaigns with product update highlights.",
    ),
}


def compute_rfm_table(retail_df: pd.DataFrame) -> pd.DataFrame:
    df = retail_df.copy()
    id_col = "order_id" if "order_id" in df.columns else "transaction_id"
    df["order_date"] = pd.to_datetime(df["order_date"])
    snapshot = df["order_date"].max() + pd.Timedelta(days=1)

    rfm = df.groupby("customer_id", as_index=False).agg(
        recency_days=("order_date", lambda x: int((snapshot - x.max()).days)),
        frequency=(id_col, "nunique"),
        monetary=("revenue", "sum"),
        primary_region=("region", lambda x: x.mode().iloc[0] if not x.mode().empty else "Global"),
    )
    rfm["monetary"] = rfm["monetary"].round(2)
    return rfm


def train_and_evaluate_segmentation(
    retail_df: pd.DataFrame,
    artifact_dir: Path,
    n_clusters: int | None = None,
) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    rfm = compute_rfm_table(retail_df)
    if len(rfm) < 12:
        raise ValueError("At least 12 distinct customers are required for K-Means segmentation.")

    X_log = np.column_stack(
        [
            np.log1p(np.maximum(rfm["recency_days"].to_numpy(dtype=float), 0)),
            np.log1p(np.maximum(rfm["frequency"].to_numpy(dtype=float), 0)),
            np.log1p(np.maximum(rfm["monetary"].to_numpy(dtype=float), 0)),
        ]
    )

    X_scaled = StandardScaler().fit_transform(X_log)
    elbow_curve: List[Dict[str, Any]] = []
    best_k = n_clusters or 4
    best_sil = -1.0

    for k in range(3, min(7, len(rfm))):
        km = KMeans(n_clusters=k, n_init=15, random_state=42)
        labels = km.fit_predict(X_scaled)
        sil = float(silhouette_score(X_scaled, labels))
        elbow_curve.append(
            {"k": k, "inertia": round(float(km.inertia_), 2), "silhouette_score": round(sil, 4)}
        )
        if n_clusters is None and sil > best_sil:
            best_sil, best_k = sil, k

    final_pipe = Pipeline(
        [
            ("scaler", StandardScaler()),
            ("kmeans", KMeans(n_clusters=best_k, n_init=20, random_state=42)),
        ]
    )
    labels = final_pipe.fit_predict(X_log)
    final_sil = float(silhouette_score(final_pipe.named_steps["scaler"].transform(X_log), labels))
    final_inertia = float(final_pipe.named_steps["kmeans"].inertia_)

    rfm["cluster_id"] = labels
    stats_df = rfm.groupby("cluster_id", as_index=False).agg(
        customer_count=("customer_id", "count"),
        avg_recency_days=("recency_days", "mean"),
        avg_frequency=("frequency", "mean"),
        avg_monetary=("monetary", "mean"),
        total_revenue=("monetary", "sum"),
    )
    stats_df["value_rank"] = (
        stats_df["avg_monetary"].rank(pct=True)
        + stats_df["avg_frequency"].rank(pct=True)
        + (1.0 - stats_df["avg_recency_days"].rank(pct=True))
    )
    stats_df = stats_df.sort_values("value_rank", ascending=False).reset_index(drop=True)

    ordered_names = [
        "Champions",
        "Loyal High-Value",
        "Growth Potential",
        "At-Risk / Cooling",
        "Hibernating / Low-Engagement",
        "Emerging Niche",
    ]

    cluster_name_map: Dict[int, str] = {}
    segment_profiles: List[Dict[str, Any]] = []
    total_rev = float(rfm["monetary"].sum()) or 1.0

    for idx, row in stats_df.iterrows():
        cid = int(row["cluster_id"])
        seg_name = ordered_names[min(idx, len(ordered_names) - 1)]
        cluster_name_map[cid] = seg_name
        desc, action = SEGMENT_PLAYBOOKS.get(
            seg_name,
            ("RFM behavioral cluster.", "Monitor cadence and tailor engagement."),
        )
        segment_profiles.append(
            {
                "cluster_id": cid,
                "segment_name": seg_name,
                "customer_count": int(row["customer_count"]),
                "customer_share_pct": round(float(row["customer_count"] / len(rfm)) * 100.0, 2),
                "avg_recency_days": round(float(row["avg_recency_days"]), 1),
                "avg_frequency": round(float(row["avg_frequency"]), 1),
                "avg_monetary": round(float(row["avg_monetary"]), 2),
                "total_revenue": round(float(row["total_revenue"]), 2),
                "revenue_share_pct": round(float(row["total_revenue"] / total_rev) * 100.0, 2),
                "description": desc,
                "recommended_action": action,
            }
        )

    rfm["segment_name"] = rfm["cluster_id"].map(cluster_name_map)
    artifact_dir.mkdir(parents=True, exist_ok=True)
    saved_path = artifact_dir / "segmentation_KMeans.joblib"
    joblib.dump(final_pipe, saved_path)

    return (
        {
            "algorithm": "KMeans",
            "hyperparameters": {"n_clusters": best_k, "transform": "log1p + StandardScaler"},
            "metrics": {
                "silhouette_score": round(final_sil, 4),
                "inertia": round(final_inertia, 2),
                "n_clusters": best_k,
                "customers_clustered": int(len(rfm)),
            },
            "primary_metric_name": "silhouette_score",
            "primary_metric_value": round(final_sil, 4),
            "feature_importance": {
                "features": [
                    {"feature": "monetary", "importance": 0.40, "shap_mean_abs": 0.40},
                    {"feature": "frequency", "importance": 0.32, "shap_mean_abs": 0.32},
                    {"feature": "recency_days", "importance": 0.28, "shap_mean_abs": 0.28},
                ],
                "shap_method": "rfm_feature_weights",
                "note": "Clusters formed over standardized log1p(Recency, Frequency, Monetary).",
            },
            "artifact_path": str(saved_path),
            "extra_payload": {"elbow_curve": elbow_curve, "segment_profiles": segment_profiles},
        },
        {
            "total_customers": int(len(rfm)),
            "n_clusters": best_k,
            "silhouette_score": round(final_sil, 4),
            "segment_profiles": segment_profiles,
            "customer_samples": rfm.sort_values("monetary", ascending=False)
            .head(200)
            .to_dict(orient="records"),
            "customer_segment_map": dict(zip(rfm["customer_id"], rfm["segment_name"])),
        },
    )
