"""Leakage-free customer churn pipeline: tuning, validation threshold, ROC/PR curves, SHAP."""

from pathlib import Path
from typing import Any, Dict, List, Tuple

import joblib
import numpy as np
import pandas as pd

from ml_pipelines.explainability import (
    compute_global_shap_importance,
    compute_local_shap_drivers,
)

CHURN_NUMERIC_FEATURES = [
    "tenure_months",
    "monthly_charges",
    "total_charges",
    "support_tickets",
    "login_frequency_30d",
    "payment_delay_days",
    "avg_monthly_spend",
    "tickets_per_year",
    "engagement_health_index",
]

CHURN_CATEGORICAL_FEATURES = [
    "region",
    "plan_tier",
    "contract_type",
    "payment_method",
    "auto_pay",
]


def _ensure_churn_features(df: pd.DataFrame) -> pd.DataFrame:
    out = df.copy()
    if "payment_method" not in out.columns:
        out["payment_method"] = "Electronic Check"
    if "avg_monthly_spend" not in out.columns:
        out["avg_monthly_spend"] = out["total_charges"] / np.maximum(out["tenure_months"], 1)
    if "tickets_per_year" not in out.columns:
        out["tickets_per_year"] = out["support_tickets"] / np.maximum(
            out["tenure_months"] / 12.0, 0.25
        )
    if "engagement_health_index" not in out.columns:
        out["engagement_health_index"] = (
            out["login_frequency_30d"] * 2.0 - out["payment_delay_days"] * 1.5
        )
    out["auto_pay"] = out["auto_pay"].astype(str)
    return out


def _build_preprocessor(num_cols: List[str], cat_cols: List[str]) -> Any:
    from sklearn.compose import ColumnTransformer
    from sklearn.impute import SimpleImputer
    from sklearn.pipeline import Pipeline
    from sklearn.preprocessing import OneHotEncoder, StandardScaler

    return ColumnTransformer(
        transformers=[
            (
                "num",
                Pipeline(
                    [
                        ("imputer", SimpleImputer(strategy="median")),
                        ("scaler", StandardScaler()),
                    ]
                ),
                num_cols,
            ),
            (
                "cat",
                Pipeline(
                    [
                        ("imputer", SimpleImputer(strategy="most_frequent")),
                        ("encoder", OneHotEncoder(handle_unknown="ignore", sparse_output=False)),
                    ]
                ),
                cat_cols,
            ),
        ]
    )


def _select_validation_threshold(y_val: np.ndarray, val_probs: np.ndarray) -> float:
    """Select probability threshold on validation split maximizing F1 without touching test set."""
    from sklearn.metrics import f1_score

    best_t, best_f1 = 0.50, -1.0
    for thresh in np.linspace(0.30, 0.70, 17):
        preds = (val_probs >= thresh).astype(int)
        score = float(f1_score(y_val, preds, zero_division=0))
        if score > best_f1:
            best_f1 = score
            best_t = float(thresh)
    return round(best_t, 2)


def _retention_action_for_tier(tier: str, drivers: List[Dict[str, Any]]) -> str:
    if tier == "High":
        top_feat = drivers[0]["feature"] if drivers else "account health"
        return f"Assign Customer Success Manager outreach within 48h; review {top_feat} and offer annual contract incentive."
    if tier == "Medium":
        return "Enroll in proactive onboarding/usage check-in sequence and highlight underutilized features."
    return "Maintain standard quarterly business review cadence."


def train_and_evaluate_churn(
    churn_df: pd.DataFrame,
    artifact_dir: Path,
    high_risk_threshold: float = 0.65,
    medium_risk_threshold: float = 0.35,
) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    from sklearn.ensemble import RandomForestClassifier
    from sklearn.linear_model import LogisticRegression
    from sklearn.metrics import (
        accuracy_score,
        average_precision_score,
        confusion_matrix,
        f1_score,
        precision_recall_curve,
        precision_score,
        recall_score,
        roc_auc_score,
        roc_curve,
    )
    from sklearn.model_selection import StratifiedKFold, cross_val_score, train_test_split
    from sklearn.pipeline import Pipeline
    from xgboost import XGBClassifier

    df = _ensure_churn_features(churn_df)
    num_cols = [c for c in CHURN_NUMERIC_FEATURES if c in df.columns]
    cat_cols = [c for c in CHURN_CATEGORICAL_FEATURES if c in df.columns]
    feature_cols = num_cols + cat_cols

    X = df[feature_cols]
    y = df["churned"].astype(int).to_numpy()
    if len(np.unique(y)) < 2:
        raise ValueError("Churn dataset target column must contain both classes (0 and 1).")

    X_train_full, X_test, y_train_full, y_test = train_test_split(
        X, y, test_size=0.20, stratify=y, random_state=42
    )
    X_train, X_val, y_train, y_val = train_test_split(
        X_train_full, y_train_full, test_size=0.1875, stratify=y_train_full, random_state=42
    )

    neg_count = int((y_train == 0).sum())
    pos_count = max(int((y_train == 1).sum()), 1)
    scale_pos_weight = round(neg_count / pos_count, 3)

    # Lightweight hyperparameter selection inside train split via 3-fold CV
    cv = StratifiedKFold(n_splits=3, shuffle=True, random_state=42)

    best_c, best_lr_cv, lr_trials = 1.0, -1.0, []
    for c_val in (0.25, 1.0, 2.5):
        lr_pipe = Pipeline(
            [
                ("preprocessor", _build_preprocessor(num_cols, cat_cols)),
                (
                    "classifier",
                    LogisticRegression(C=c_val, max_iter=1000, class_weight="balanced", random_state=42),
                ),
            ]
        )
        cv_auc = float(np.mean(cross_val_score(lr_pipe, X_train, y_train, cv=cv, scoring="roc_auc")))
        lr_trials.append({"C": c_val, "cv_roc_auc": round(cv_auc, 4)})
        if cv_auc > best_lr_cv:
            best_lr_cv, best_c = cv_auc, c_val

    best_rf_depth, best_rf_cv, rf_trials = 8, -1.0, []
    for depth in (6, 8, 12):
        rf_pipe = Pipeline(
            [
                ("preprocessor", _build_preprocessor(num_cols, cat_cols)),
                (
                    "classifier",
                    RandomForestClassifier(
                        n_estimators=160,
                        max_depth=depth,
                        min_samples_leaf=3,
                        class_weight="balanced",
                        random_state=42,
                        n_jobs=1,
                    ),
                ),
            ]
        )
        cv_auc = float(np.mean(cross_val_score(rf_pipe, X_train, y_train, cv=cv, scoring="roc_auc")))
        rf_trials.append({"max_depth": depth, "cv_roc_auc": round(cv_auc, 4)})
        if cv_auc > best_rf_cv:
            best_rf_cv, best_rf_depth = cv_auc, depth

    best_xgb_cfg, best_xgb_cv, xgb_trials = (3, 0.04, 5.0), -1.0, []
    for depth, lr in ((3, 0.04), (4, 0.05)):
        xgb_pipe = Pipeline(
            [
                ("preprocessor", _build_preprocessor(num_cols, cat_cols)),
                (
                    "classifier",
                    XGBClassifier(
                        n_estimators=180,
                        max_depth=depth,
                        learning_rate=lr,
                        reg_lambda=5.0,
                        subsample=0.85,
                        colsample_bytree=0.85,
                        scale_pos_weight=scale_pos_weight,
                        eval_metric="logloss",
                        random_state=42,
                        n_jobs=1,
                    ),
                ),
            ]
        )
        cv_auc = float(np.mean(cross_val_score(xgb_pipe, X_train, y_train, cv=cv, scoring="roc_auc")))
        xgb_trials.append({"max_depth": depth, "learning_rate": lr, "cv_roc_auc": round(cv_auc, 4)})
        if cv_auc > best_xgb_cv:
            best_xgb_cv, best_xgb_cfg = cv_auc, (depth, lr, 5.0)

    candidates = [
        (
            "LogisticRegression",
            LogisticRegression(C=best_c, max_iter=1000, class_weight="balanced", random_state=42),
            {"C": best_c, "max_iter": 1000, "class_weight": "balanced", "cv_roc_auc": round(best_lr_cv, 4)},
            {"cv_strategy": "StratifiedKFold(3)", "trials_evaluated": len(lr_trials), "best_cv_roc_auc": round(best_lr_cv, 4), "trials": lr_trials},
        ),
        (
            "RandomForest",
            RandomForestClassifier(
                n_estimators=180,
                max_depth=best_rf_depth,
                min_samples_leaf=3,
                class_weight="balanced",
                random_state=42,
                n_jobs=1,
            ),
            {"n_estimators": 180, "max_depth": best_rf_depth, "class_weight": "balanced", "cv_roc_auc": round(best_rf_cv, 4)},
            {"cv_strategy": "StratifiedKFold(3)", "trials_evaluated": len(rf_trials), "best_cv_roc_auc": round(best_rf_cv, 4), "trials": rf_trials},
        ),
        (
            "XGBoost",
            XGBClassifier(
                n_estimators=220,
                max_depth=best_xgb_cfg[0],
                learning_rate=best_xgb_cfg[1],
                reg_lambda=best_xgb_cfg[2],
                subsample=0.85,
                colsample_bytree=0.85,
                scale_pos_weight=scale_pos_weight,
                eval_metric="logloss",
                random_state=42,
                n_jobs=1,
            ),
            {"n_estimators": 220, "max_depth": best_xgb_cfg[0], "learning_rate": best_xgb_cfg[1], "reg_lambda": best_xgb_cfg[2], "scale_pos_weight": scale_pos_weight, "cv_roc_auc": round(best_xgb_cv, 4)},
            {"cv_strategy": "StratifiedKFold(3)", "trials_evaluated": len(xgb_trials), "best_cv_roc_auc": round(best_xgb_cv, 4), "trials": xgb_trials},
        ),
    ]

    artifact_dir.mkdir(parents=True, exist_ok=True)
    run_results: List[Dict[str, Any]] = []
    best_pipeline: Pipeline | None = None
    best_auc = -1.0
    best_algo = ""

    for algo_name, clf, hyperparams, hpo_info in candidates:
        pipe = Pipeline(
            [
                ("preprocessor", _build_preprocessor(num_cols, cat_cols)),
                ("classifier", clf),
            ]
        )
        pipe.fit(X_train, y_train)

        val_probs = pipe.predict_proba(X_val)[:, 1]
        opt_thresh = _select_validation_threshold(y_val, val_probs)
        val_auc = float(roc_auc_score(y_val, val_probs))

        test_probs = pipe.predict_proba(X_test)[:, 1]
        test_preds = (test_probs >= opt_thresh).astype(int)

        fpr, tpr, _ = roc_curve(y_test, test_probs)
        prec_curve, rec_curve, _ = precision_recall_curve(y_test, test_probs)

        # Downsample curves cleanly for JSON payload
        step_roc = max(1, len(fpr) // 35)
        step_pr = max(1, len(prec_curve) // 35)
        roc_pts = [
            {"fpr": round(float(a), 4), "tpr": round(float(b), 4)}
            for a, b in zip(fpr[::step_roc], tpr[::step_roc])
        ]
        pr_pts = [
            {"recall": round(float(r), 4), "precision": round(float(p), 4)}
            for p, r in zip(prec_curve[::step_pr], rec_curve[::step_pr])
        ]

        prob_counts, prob_edges = np.histogram(test_probs, bins=10, range=(0.0, 1.0))
        prob_dist = [
            {"bucket": f"{int(prob_edges[i]*100)}-{int(prob_edges[i+1]*100)}%", "count": int(prob_counts[i])}
            for i in range(len(prob_counts))
        ]

        metrics = {
            "accuracy": round(float(accuracy_score(y_test, test_preds)), 4),
            "precision": round(float(precision_score(y_test, test_preds, zero_division=0)), 4),
            "recall": round(float(recall_score(y_test, test_preds, zero_division=0)), 4),
            "f1_score": round(float(f1_score(y_test, test_preds, zero_division=0)), 4),
            "roc_auc": round(float(roc_auc_score(y_test, test_probs)), 4),
            "pr_auc": round(float(average_precision_score(y_test, test_probs)), 4),
            "val_roc_auc": round(val_auc, 4),
            "selected_threshold": opt_thresh,
            "train_rows": int(len(X_train)),
            "val_rows": int(len(X_val)),
            "test_rows": int(len(X_test)),
        }
        cm = confusion_matrix(y_test, test_preds).tolist()

        cleaned_names = [
            n.split("__", 1)[-1]
            for n in pipe.named_steps["preprocessor"].get_feature_names_out()
        ]
        X_test_trans = pipe.named_steps["preprocessor"].transform(X_test)
        shap_info = compute_global_shap_importance(
            pipe.named_steps["classifier"], X_test_trans, cleaned_names
        )

        saved_path = artifact_dir / f"churn_{algo_name}.joblib"
        joblib.dump(pipe, saved_path)

        if val_auc > best_auc:
            best_auc = val_auc
            best_pipeline = pipe
            best_algo = algo_name

        run_results.append(
            {
                "algorithm": algo_name,
                "hyperparameters": {**hyperparams, "val_threshold": opt_thresh},
                "hpo_summary": hpo_info,
                "metrics": metrics,
                "primary_metric_name": "roc_auc",
                "primary_metric_value": metrics["roc_auc"],
                "val_metric_value": round(val_auc, 4),
                "feature_importance": shap_info,
                "artifact_path": str(saved_path),
                "feature_columns": list(feature_cols),
                "extra_payload": {
                    "confusion_matrix": cm,
                    "labels": ["Retained (0)", "Churned (1)"],
                    "roc_curve": roc_pts,
                    "pr_curve": pr_pts,
                    "prob_distribution": prob_dist,
                },
            }
        )

    assert best_pipeline is not None
    all_probs = best_pipeline.predict_proba(X)[:, 1]
    all_preds = (all_probs >= 0.5).astype(int)

    scored_df = df.copy()
    scored_df["predicted_churn_prob"] = np.round(all_probs, 4)
    scored_df["predicted_churn_label"] = all_preds
    scored_df["risk_tier"] = np.where(
        all_probs >= high_risk_threshold,
        "High",
        np.where(all_probs >= medium_risk_threshold, "Medium", "Low"),
    )

    top_risk = scored_df.sort_values("predicted_churn_prob", ascending=False).head(30)
    X_top_trans = best_pipeline.named_steps["preprocessor"].transform(top_risk[feature_cols])
    top_names = [
        n.split("__", 1)[-1]
        for n in best_pipeline.named_steps["preprocessor"].get_feature_names_out()
    ]
    local_drivers = compute_local_shap_drivers(
        best_pipeline.named_steps["classifier"], X_top_trans, top_names, top_k=3
    )

    high_risk_customers = []
    for idx, (_, row) in enumerate(top_risk.iterrows()):
        drv = local_drivers[idx] if idx < len(local_drivers) else []
        tier = str(row["risk_tier"])
        high_risk_customers.append(
            {
                "customer_id": row["customer_id"],
                "region": row.get("region", "Unknown"),
                "plan_tier": row.get("plan_tier", "Unknown"),
                "contract_type": row.get("contract_type", "Unknown"),
                "monthly_charges": round(float(row["monthly_charges"]), 2),
                "tenure_months": int(row["tenure_months"]),
                "support_tickets": int(row["support_tickets"]),
                "predicted_churn_prob": float(row["predicted_churn_prob"]),
                "risk_tier": tier,
                "top_shap_drivers": drv,
                "recommended_action": _retention_action_for_tier(tier, drv),
            }
        )

    risk_dist = (
        scored_df["risk_tier"].value_counts().reindex(["High", "Medium", "Low"], fill_value=0).to_dict()
    )

    prediction_bundle = {
        "champion_algorithm": best_algo,
        "total_customers": int(len(scored_df)),
        "high_risk_count": int(risk_dist["High"]),
        "medium_risk_count": int(risk_dist["Medium"]),
        "low_risk_count": int(risk_dist["Low"]),
        "avg_churn_probability": round(float(np.mean(all_probs)) * 100.0, 2),
        "revenue_at_risk_monthly": round(
            float(scored_df.loc[scored_df["risk_tier"] == "High", "monthly_charges"].sum()), 2
        ),
        "risk_thresholds": {
            "high": high_risk_threshold,
            "medium": medium_risk_threshold,
        },
        "risk_distribution": risk_dist,
        "high_risk_customers": high_risk_customers,
        "scored_records": scored_df[
            ["customer_id", "predicted_churn_prob", "predicted_churn_label", "risk_tier"]
        ].to_dict(orient="records"),
    }

    return run_results, prediction_bundle
