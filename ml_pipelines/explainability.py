"""SHAP explainable AI utilities, local drivers, and model assumptions/limitations."""

import threading
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import pandas as pd

_EXPLAINER_LOCK = threading.RLock()
_EXPLAINER_CACHE: Dict[Tuple[int, str, int], Any] = {}
_EXPLAINER_CACHE_MAX = 8


def _linear_coef_vector(estimator: Any) -> Optional[np.ndarray]:
    coef = getattr(estimator, "coef_", None)
    if coef is None:
        return None
    arr = np.asarray(coef, dtype=float)
    return arr[0] if arr.ndim > 1 else arr.ravel()


def _get_cached_explainer(estimator: Any, cls_name: str, background: Optional[np.ndarray]) -> Any:
    if any(k in cls_name for k in ("logistic", "ridge", "linear")):
        coef = _linear_coef_vector(estimator)
        if coef is not None:
            return ("linear_exact", coef)

    import shap

    n_cols = int(background.shape[1]) if background is not None else 0
    key = (id(estimator), cls_name, n_cols)
    with _EXPLAINER_LOCK:
        cached = _EXPLAINER_CACHE.get(key)
        if cached is not None:
            return cached
        if any(k in cls_name for k in ("forest", "xgb", "tree", "gbm")):
            explainer = shap.TreeExplainer(estimator)
        else:
            return None
        if len(_EXPLAINER_CACHE) >= _EXPLAINER_CACHE_MAX:
            _EXPLAINER_CACHE.clear()
        _EXPLAINER_CACHE[key] = explainer
        return explainer

MODEL_DOCS: Dict[str, Dict[str, Any]] = {
    "LogisticRegression": {
        "assumptions": [
            "Log-odds of churn are linearly related to standardized features.",
            "Observations are conditionally independent across customers.",
        ],
        "limitations": [
            "Cannot capture non-linear feature interactions without manual basis expansion.",
            "Sensitive to strongly collinear predictors if regularization is relaxed.",
        ],
    },
    "RandomForest": {
        "assumptions": [
            "Feature space relationships can be partitioned via axis-aligned decision trees.",
            "Training distribution reflects future inference feature ranges.",
        ],
        "limitations": [
            "Cannot extrapolate continuous trends outside observed training target ranges.",
            "Tree ensemble size increases artifact memory footprint compared to linear models.",
        ],
    },
    "XGBoost": {
        "assumptions": [
            "Sequential additive trees capture residual non-linear patterns smoothly.",
            "Missing patterns and feature encodings match training schema.",
        ],
        "limitations": [
            "Prone to overfitting on very small datasets without depth/subsample regularization.",
            "Like all tree ensembles, cannot extrapolate linearly beyond historical peaks.",
        ],
    },
    "Ridge": {
        "assumptions": [
            "Daily revenue exhibits additive linear dependence on lagged & calendar features.",
            "L2 penalty stabilizes correlated lag predictors.",
        ],
        "limitations": [
            "Cannot model sharp threshold effects (e.g., holiday cliff discontinuities) alone.",
        ],
    },
    "KMeans": {
        "assumptions": [
            "Log-transformed RFM clusters are approximately spherical and balanced in variance.",
        ],
        "limitations": [
            "Requires specifying k; sensitive to extreme spenders without log scaling.",
        ],
    },
    "IsolationForest": {
        "assumptions": [
            "Anomalous records are sparse and differ along fewer random feature splits.",
        ],
        "limitations": [
            "Flags statistical anomalies only—never confirms fraud without human audit.",
        ],
    },
}


def compute_global_shap_importance(
    estimator: Any,
    X_sample: pd.DataFrame | np.ndarray,
    feature_names: List[str],
    max_samples: int = 200,
) -> Dict[str, Any]:
    if len(X_sample) == 0:
        return {"features": [], "shap_method": "none", "note": "Empty sample."}

    if isinstance(X_sample, pd.DataFrame):
        X_arr = X_sample.iloc[:max_samples].to_numpy(dtype=float)
    else:
        X_arr = np.asarray(X_sample[:max_samples], dtype=float)

    shap_values_arr: Optional[np.ndarray] = None
    shap_method = "native_model_weights"

    try:
        cls_name = estimator.__class__.__name__.lower()
        if any(k in cls_name for k in ("logistic", "ridge", "linear")) and _linear_coef_vector(estimator) is not None:
            # Exact interventional Shapley values for linear models without loading shap/numba
            coef_vec = _linear_coef_vector(estimator)
            shap_values_arr = (X_arr - np.mean(X_arr, axis=0)) * coef_vec
            shap_method = "shap.LinearExplainer"
        elif any(k in cls_name for k in ("forest", "xgb", "tree", "gbm")):
            import shap

            explainer = shap.TreeExplainer(estimator)
            vals = explainer.shap_values(X_arr)
            if isinstance(vals, list):
                vals = vals[1] if len(vals) > 1 else vals[0]
            vals = np.asarray(vals)
            if vals.ndim == 3:
                vals = vals[:, :, 1]
            shap_values_arr = vals
            shap_method = "shap.TreeExplainer"
    except Exception:
        shap_values_arr = None

    algo_key = estimator.__class__.__name__.replace("Classifier", "").replace("Regressor", "")
    doc = MODEL_DOCS.get(algo_key, {"assumptions": [], "limitations": []})

    if shap_values_arr is not None and shap_values_arr.shape[1] == len(feature_names):
        mean_abs = np.mean(np.abs(shap_values_arr), axis=0)
        total = float(np.sum(mean_abs)) or 1.0
        items = [
            {
                "feature": feat,
                "shap_mean_abs": round(float(val), 5),
                "importance": round(float(val / total), 4),
            }
            for feat, val in zip(feature_names, mean_abs)
        ]
        items.sort(key=lambda x: x["shap_mean_abs"], reverse=True)
        return {
            "features": items[:15],
            "shap_method": shap_method,
            "note": f"Computed via {shap_method} on {len(X_arr)} holdout samples.",
            "assumptions": doc["assumptions"],
            "limitations": doc["limitations"],
        }

    raw_imp = None
    if hasattr(estimator, "feature_importances_"):
        raw_imp = np.asarray(estimator.feature_importances_, dtype=float)
    elif hasattr(estimator, "coef_"):
        coef = np.asarray(estimator.coef_, dtype=float)
        raw_imp = np.abs(coef[0] if coef.ndim > 1 else coef)

    if raw_imp is not None and len(raw_imp) == len(feature_names):
        total = float(np.sum(raw_imp)) or 1.0
        items = sorted(
            [
                {
                    "feature": feat,
                    "shap_mean_abs": round(float(val), 5),
                    "importance": round(float(val / total), 4),
                }
                for feat, val in zip(feature_names, raw_imp)
            ],
            key=lambda x: x["importance"],
            reverse=True,
        )
        return {
            "features": items[:15],
            "shap_method": "native_model_weights",
            "note": "Reported normalized estimator weights.",
            "assumptions": doc["assumptions"],
            "limitations": doc["limitations"],
        }

    return {
        "features": [],
        "shap_method": "unsupported",
        "note": "No feature attribution available.",
        "assumptions": doc["assumptions"],
        "limitations": doc["limitations"],
    }


def compute_local_shap_drivers(
    estimator: Any,
    X_rows: np.ndarray,
    feature_names: List[str],
    top_k: int = 3,
) -> List[List[Dict[str, Any]]]:
    if len(X_rows) == 0:
        return []
    try:
        cls_name = estimator.__class__.__name__.lower()
        explainer = _get_cached_explainer(estimator, cls_name, np.asarray(X_rows, dtype=float))
        if explainer is None:
            return [[] for _ in range(len(X_rows))]
        if isinstance(explainer, tuple) and explainer[0] == "linear_exact":
            vals = np.asarray(X_rows, dtype=float) * explainer[1]
        elif any(k in cls_name for k in ("forest", "xgb", "tree", "gbm")):
            vals = explainer.shap_values(X_rows)
            if isinstance(vals, list):
                vals = vals[1] if len(vals) > 1 else vals[0]
            vals = np.asarray(vals)
            if vals.ndim == 3:
                vals = vals[:, :, 1]
        else:
            vals = np.asarray(explainer.shap_values(X_rows))

        results: List[List[Dict[str, Any]]] = []
        for row_vals in vals:
            idx_sorted = np.argsort(np.abs(row_vals))[::-1][:top_k]
            results.append(
                [
                    {
                        "feature": feature_names[i],
                        "shap_value": round(float(row_vals[i]), 4),
                        "direction": "increases_risk" if row_vals[i] >= 0 else "reduces_risk",
                    }
                    for i in idx_sorted
                ]
            )
        return results
    except Exception:
        return [[] for _ in range(len(X_rows))]
