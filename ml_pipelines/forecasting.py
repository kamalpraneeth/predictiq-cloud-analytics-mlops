"""Leakage-free time-series sales forecasting with TimeSeriesSplit HPO, residual-EMA7 mode, and uncertainty intervals."""

from datetime import timedelta
from pathlib import Path
from typing import Any, Dict, List, Tuple

import joblib
import numpy as np
import pandas as pd

from ml_pipelines.explainability import compute_global_shap_importance

FORECAST_FEATURES = [
    "lag_1",
    "lag_2",
    "lag_7",
    "lag_14",
    "lag_21",
    "ema_7",
    "rolling_mean_7",
    "rolling_median_7",
    "rolling_std_7",
    "rolling_mean_30",
    "day_of_week",
    "day_of_week_sin",
    "day_of_week_cos",
    "day_of_month",
    "is_weekend",
    "is_month_end",
]


def prepare_sales_series(retail_df: pd.DataFrame, freq: str = "D") -> pd.DataFrame:
    df = retail_df.copy()
    date_col = "order_date"
    id_col = "order_id" if "order_id" in df.columns else "transaction_id"
    df[date_col] = pd.to_datetime(df[date_col]).dt.normalize()
    daily = (
        df.groupby(date_col, as_index=False)
        .agg(revenue=("revenue", "sum"), orders=(id_col, "nunique"), units=("quantity", "sum"))
        .sort_values(date_col)
    )
    full_range = pd.date_range(start=daily[date_col].min(), end=daily[date_col].max(), freq="D")
    daily = (
        daily.set_index(date_col)
        .reindex(full_range)
        .fillna({"revenue": 0.0, "orders": 0, "units": 0})
        .rename_axis("order_date")
        .reset_index()
    )
    if freq == "W":
        daily = daily.set_index("order_date").resample("W").sum().reset_index()
    return daily


def build_forecast_features(series_df: pd.DataFrame) -> pd.DataFrame:
    """Build strictly causal lag, rolling, EMA, and stationary cyclical calendar features (zero target leakage)."""
    df = series_df.copy().sort_values("order_date").reset_index(drop=True)
    rev = df["revenue"].astype(float)
    shifted = rev.shift(1)

    df["lag_1"] = rev.shift(1)
    df["lag_2"] = rev.shift(2)
    df["lag_7"] = rev.shift(7)
    df["lag_14"] = rev.shift(14)
    df["lag_21"] = rev.shift(21)
    df["ema_7"] = shifted.ewm(span=7, adjust=False, min_periods=3).mean()
    df["rolling_mean_7"] = shifted.rolling(window=7, min_periods=3).mean()
    df["rolling_median_7"] = shifted.rolling(window=7, min_periods=3).median()
    df["rolling_std_7"] = shifted.rolling(window=7, min_periods=3).std().fillna(0.0)
    df["rolling_mean_30"] = shifted.rolling(window=30, min_periods=7).mean()

    dt = pd.to_datetime(df["order_date"])
    df["day_of_week"] = dt.dt.dayofweek
    df["day_of_week_sin"] = np.sin(2.0 * np.pi * df["day_of_week"] / 7.0)
    df["day_of_week_cos"] = np.cos(2.0 * np.pi * df["day_of_week"] / 7.0)
    df["day_of_month"] = dt.dt.day
    df["is_weekend"] = (dt.dt.dayofweek >= 5).astype(int)
    df["is_month_end"] = (dt.dt.day >= 25).astype(int)
    return df


def _transform_target(X_df: pd.DataFrame, y: np.ndarray, target_mode: str) -> np.ndarray:
    if target_mode == "residual_ema7":
        return y - X_df["ema_7"].to_numpy(dtype=float)
    if target_mode == "residual_lag7":
        return y - X_df["lag_7"].to_numpy(dtype=float)
    return y


def _invert_prediction(X_df: pd.DataFrame, raw_pred: np.ndarray, target_mode: str) -> np.ndarray:
    if target_mode == "residual_ema7":
        return np.maximum(0.0, X_df["ema_7"].to_numpy(dtype=float) + raw_pred)
    if target_mode == "residual_lag7":
        return np.maximum(0.0, X_df["lag_7"].to_numpy(dtype=float) + raw_pred)
    return np.maximum(0.0, raw_pred)


def _regression_metrics(y_true: np.ndarray, y_pred: np.ndarray) -> Dict[str, Any]:
    from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score

    mae = float(mean_absolute_error(y_true, y_pred))
    rmse = float(np.sqrt(mean_squared_error(y_true, y_pred)))
    r2 = float(r2_score(y_true, y_pred)) if len(y_true) > 1 else 0.0

    total_abs_y = float(np.sum(np.abs(y_true)))
    wape = round(float(np.sum(np.abs(y_true - y_pred)) / total_abs_y) * 100.0, 2) if total_abs_y > 1e-6 else None

    pos_mask = y_true > 1e-6
    if np.any(pos_mask):
        mape = float(
            np.mean(np.abs((y_true[pos_mask] - y_pred[pos_mask]) / y_true[pos_mask])) * 100.0
        )
        mape_val: float | None = round(mape, 2)
    else:
        mape_val = None

    return {
        "mae": round(mae, 2),
        "rmse": round(rmse, 2),
        "r2": round(r2, 4),
        "mape": mape_val,
        "wape": wape,
    }


def _walk_forward_rmse(
    feat_df: pd.DataFrame, algo_name: str, estimator_factory: Any, target_mode: str = "raw"
) -> float:
    """Expanding-window 3-fold walk-forward validation respecting chronological ordering."""
    from sklearn.metrics import mean_squared_error

    n = len(feat_df)
    split_points = [int(n * 0.55), int(n * 0.68), int(n * 0.80)]
    step_len = max(7, int(n * 0.10))
    rmses: List[float] = []

    for sp in split_points:
        tr = feat_df.iloc[:sp]
        va = feat_df.iloc[sp : min(sp + step_len, n)]
        if len(va) < 3 or len(tr) < 15:
            continue
        y_tr = tr["revenue"].to_numpy(dtype=float)
        y_va = va["revenue"].to_numpy(dtype=float)
        if algo_name == "SeasonalNaive":
            preds = va["lag_7"].to_numpy(dtype=float)
        elif algo_name == "MovingAverage":
            preds = va["rolling_mean_7"].to_numpy(dtype=float)
        else:
            est = estimator_factory()
            X_tr_f = tr[FORECAST_FEATURES]
            X_va_f = va[FORECAST_FEATURES]
            est.fit(X_tr_f, _transform_target(X_tr_f, y_tr, target_mode))
            preds = _invert_prediction(X_va_f, est.predict(X_va_f), target_mode)
        rmses.append(float(np.sqrt(mean_squared_error(y_va, preds))))

    return round(float(np.mean(rmses)), 2) if rmses else 0.0


def _ts_cv_hpo(
    X_tr: pd.DataFrame,
    y_tr: np.ndarray,
    grid: List[Tuple[Dict[str, Any], Any, str]],
) -> Tuple[Dict[str, Any], Any, str, Dict[str, Any]]:
    """Leakage-free TimeSeriesSplit HPO selecting the lowest CV RMSE configuration."""
    from sklearn.metrics import mean_squared_error
    from sklearn.model_selection import TimeSeriesSplit

    n_splits = 3 if len(X_tr) >= 60 else 2
    tscv = TimeSeriesSplit(n_splits=n_splits)
    trials: List[Dict[str, Any]] = []
    best_rmse = float("inf")
    best_choice = grid[0]

    for params, factory, target_mode in grid:
        fold_rmses = []
        for tr_idx, va_idx in tscv.split(X_tr):
            est = factory()
            X_f_tr = X_tr.iloc[tr_idx]
            X_f_va = X_tr.iloc[va_idx]
            est.fit(X_f_tr, _transform_target(X_f_tr, y_tr[tr_idx], target_mode))
            pred = _invert_prediction(X_f_va, est.predict(X_f_va), target_mode)
            fold_rmses.append(float(np.sqrt(mean_squared_error(y_tr[va_idx], pred))))
        mean_rmse = round(float(np.mean(fold_rmses)), 2)
        trials.append({"params": {**params, "target_mode": target_mode}, "cv_rmse": mean_rmse})
        if mean_rmse < best_rmse:
            best_rmse = mean_rmse
            best_choice = (params, factory, target_mode)

    return (
        best_choice[0],
        best_choice[1],
        best_choice[2],
        {
            "cv_strategy": f"TimeSeriesSplit(n_splits={n_splits})",
            "trials_evaluated": len(trials),
            "best_cv_rmse": best_rmse,
            "best_params": {**best_choice[0], "target_mode": best_choice[2]},
            "trials": trials,
        },
    )


def _recursive_future_forecast(
    model: Any,
    history_df: pd.DataFrame,
    horizon_days: int,
    residual_std: float,
    target_mode: str = "raw",
) -> List[Dict[str, Any]]:
    """Generate recursive multi-step forecasts with 95% normal-approximation intervals."""
    rev_history = list(history_df["revenue"].astype(float).values)
    last_date = pd.to_datetime(history_df["order_date"].max())
    forecasts: List[Dict[str, Any]] = []
    alpha_ema = 2.0 / (7.0 + 1.0)
    ema_val = float(pd.Series(rev_history).ewm(span=7, adjust=False).mean().iloc[-1])

    for step in range(1, horizon_days + 1):
        target_date = last_date + timedelta(days=step)
        lag_1 = rev_history[-1]
        lag_2 = rev_history[-2] if len(rev_history) >= 2 else rev_history[0]
        lag_7 = rev_history[-7] if len(rev_history) >= 7 else rev_history[0]
        lag_14 = rev_history[-14] if len(rev_history) >= 14 else rev_history[0]
        lag_21 = rev_history[-21] if len(rev_history) >= 21 else rev_history[0]
        win_7 = rev_history[-7:] if len(rev_history) >= 7 else rev_history
        win_30 = rev_history[-30:] if len(rev_history) >= 30 else rev_history
        rm7 = float(np.mean(win_7))

        row = pd.DataFrame(
            [
                {
                    "lag_1": lag_1,
                    "lag_2": lag_2,
                    "lag_7": lag_7,
                    "lag_14": lag_14,
                    "lag_21": lag_21,
                    "ema_7": ema_val,
                    "rolling_mean_7": rm7,
                    "rolling_median_7": float(np.median(win_7)),
                    "rolling_std_7": float(np.std(win_7)) if len(win_7) > 1 else 0.0,
                    "rolling_mean_30": float(np.mean(win_30)),
                    "day_of_week": target_date.dayofweek,
                    "day_of_week_sin": float(np.sin(2.0 * np.pi * target_date.dayofweek / 7.0)),
                    "day_of_week_cos": float(np.cos(2.0 * np.pi * target_date.dayofweek / 7.0)),
                    "day_of_month": target_date.day,
                    "is_weekend": int(target_date.dayofweek >= 5),
                    "is_month_end": int(target_date.day >= 25),
                }
            ]
        )
        if model == "SeasonalNaive":
            pred = float(lag_7)
        elif model == "MovingAverage":
            pred = rm7
        else:
            raw_p = float(model.predict(row[FORECAST_FEATURES])[0])
            if target_mode == "residual_ema7":
                pred = float(max(0.0, ema_val + raw_p))
            elif target_mode == "residual_lag7":
                pred = float(max(0.0, lag_7 + raw_p))
            else:
                pred = float(max(0.0, raw_p))

        margin = 1.96 * residual_std * np.sqrt(1.0 + 0.02 * step)
        forecasts.append(
            {
                "date": target_date.strftime("%Y-%m-%d"),
                "predicted_revenue": round(pred, 2),
                "lower_bound": round(max(0.0, pred - margin), 2),
                "upper_bound": round(pred + margin, 2),
            }
        )
        rev_history.append(pred)
        ema_val = alpha_ema * pred + (1.0 - alpha_ema) * ema_val
    return forecasts


def train_and_evaluate_forecasting(
    retail_df: pd.DataFrame,
    artifact_dir: Path,
    horizon_days: int = 30,
) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    from sklearn.ensemble import RandomForestRegressor
    from sklearn.linear_model import Ridge
    from sklearn.pipeline import Pipeline
    from sklearn.preprocessing import StandardScaler
    from xgboost import XGBRegressor

    daily_df = prepare_sales_series(retail_df, freq="D")
    feat_df = build_forecast_features(daily_df).dropna(subset=FORECAST_FEATURES).reset_index(drop=True)

    if len(feat_df) < 40:
        raise ValueError(
            f"Need at least 40 post-lag daily rows for chronological forecasting; got {len(feat_df)}."
        )

    n = len(feat_df)
    train_end = int(n * 0.70)
    val_end = int(n * 0.85)

    train_df = feat_df.iloc[:train_end]
    val_df = feat_df.iloc[train_end:val_end]
    test_df = feat_df.iloc[val_end:]

    X_train, y_train = train_df[FORECAST_FEATURES], train_df["revenue"].to_numpy(dtype=float)
    X_val, y_val = val_df[FORECAST_FEATURES], val_df["revenue"].to_numpy(dtype=float)
    X_test, y_test = test_df[FORECAST_FEATURES], test_df["revenue"].to_numpy(dtype=float)

    # Leakage-free TimeSeriesSplit HPO strictly on training split (evaluates raw, residual_ema7 & residual_lag7)
    ridge_grid = [
        (
            {"alpha": alpha},
            (lambda a=alpha: Pipeline([("scaler", StandardScaler()), ("model", Ridge(alpha=a, random_state=42))])),
            tmode,
        )
        for alpha in (1.0, 5.0, 20.0, 75.0, 200.0)
        for tmode in ("raw", "residual_ema7", "residual_lag7")
    ]
    ridge_params, ridge_factory, ridge_mode, ridge_hpo = _ts_cv_hpo(X_train, y_train, ridge_grid)

    rf_grid = [
        (
            {"n_estimators": 180, "max_depth": d, "min_samples_leaf": msl},
            (
                lambda depth=d, leaf=msl: RandomForestRegressor(
                    n_estimators=180, max_depth=depth, min_samples_leaf=leaf, random_state=42, n_jobs=1
                )
            ),
            tmode,
        )
        for d in (6, 8)
        for msl in (2, 4)
        for tmode in ("raw", "residual_ema7", "residual_lag7")
    ]
    rf_params, rf_factory, rf_mode, rf_hpo = _ts_cv_hpo(X_train, y_train, rf_grid)

    xgb_grid = [
        (
            {"n_estimators": 200, "max_depth": d, "learning_rate": lr, "reg_lambda": reg},
            (
                lambda depth=d, lrate=lr, lam=reg: XGBRegressor(
                    n_estimators=200,
                    max_depth=depth,
                    learning_rate=lrate,
                    reg_lambda=lam,
                    subsample=0.85,
                    colsample_bytree=0.85,
                    random_state=42,
                    n_jobs=1,
                    objective="reg:squarederror",
                )
            ),
            tmode,
        )
        for d in (2, 3)
        for lr in (0.03, 0.06)
        for reg in (5.0, 15.0)
        for tmode in ("raw", "residual_ema7", "residual_lag7")
    ]
    xgb_params, xgb_factory, xgb_mode, xgb_hpo = _ts_cv_hpo(X_train, y_train, xgb_grid)

    candidates = [
        ("SeasonalNaive", lambda: "SeasonalNaive", {"lag_days": 7}, "raw", {"mode": "baseline"}),
        ("MovingAverage", lambda: "MovingAverage", {"window_days": 7}, "raw", {"mode": "baseline"}),
        ("Ridge", ridge_factory, {**ridge_params, "target_mode": ridge_mode}, ridge_mode, ridge_hpo),
        ("RandomForest", rf_factory, {**rf_params, "target_mode": rf_mode}, rf_mode, rf_hpo),
        ("XGBoost", xgb_factory, {**xgb_params, "target_mode": xgb_mode}, xgb_mode, xgb_hpo),
    ]

    artifact_dir.mkdir(parents=True, exist_ok=True)
    run_results: List[Dict[str, Any]] = []
    best_model_obj: Any = None
    best_target_mode = "raw"
    best_val_rmse = float("inf")
    champ_test_rmse = float("inf")
    best_algo = ""
    best_cov_pct = 0.0
    best_one_step_calibrated = False
    best_calib_days = 0

    for algo_name, factory, hyperparams, target_mode, hpo_info in candidates:
        est = factory()
        wf_rmse = _walk_forward_rmse(feat_df.iloc[:val_end], algo_name, factory, target_mode=target_mode)

        if algo_name in ("SeasonalNaive", "MovingAverage"):
            col = "lag_7" if algo_name == "SeasonalNaive" else "rolling_mean_7"
            val_preds = X_val[col].to_numpy(dtype=float)
            test_preds = X_test[col].to_numpy(dtype=float)
            shap_info = {
                "features": [{"feature": col, "importance": 1.0, "shap_mean_abs": 1.0}],
                "shap_method": "baseline_rule",
                "note": f"Deterministic {algo_name} baseline.",
            }
            saved_path = artifact_dir / f"forecast_{algo_name}.joblib"
            joblib.dump({"type": algo_name, "features": FORECAST_FEATURES}, saved_path)
        else:
            est.fit(X_train, _transform_target(X_train, y_train, target_mode))
            val_preds = _invert_prediction(X_val, est.predict(X_val), target_mode)
            test_preds = _invert_prediction(X_test, est.predict(X_test), target_mode)

            inner_est = est.named_steps["model"] if isinstance(est, Pipeline) else est
            X_shap = (
                est.named_steps["scaler"].transform(X_test)
                if isinstance(est, Pipeline)
                else X_test
            )
            shap_info = compute_global_shap_importance(inner_est, X_shap, FORECAST_FEATURES)
            saved_path = artifact_dir / f"forecast_{algo_name}.joblib"
            joblib.dump({"estimator": est, "target_mode": target_mode, "features": FORECAST_FEATURES}, saved_path)

        val_metrics = _regression_metrics(y_val, val_preds)
        test_metrics = _regression_metrics(y_test, test_preds)

        # Empirical 1-step holdout 95% coverage evaluated using validation-estimated RMSE (zero test leakage)
        calib_rmse = float(val_metrics["rmse"]) if val_metrics["rmse"] > 0 else float(np.std(y_val - val_preds))
        margin_1step = 1.96 * calib_rmse
        in_band = (y_test >= np.maximum(0.0, test_preds - margin_1step)) & (y_test <= (test_preds + margin_1step))
        empirical_cov_pct = round(float(np.mean(in_band)) * 100.0, 2) if len(y_test) > 0 else 0.0
        one_step_calibrated = bool(len(y_test) >= 30 and 88.0 <= empirical_cov_pct <= 99.0)

        validation_series = [
            {
                "date": pd.to_datetime(d).strftime("%Y-%m-%d"),
                "actual": round(float(a), 2),
                "predicted": round(float(p), 2),
                "lower_95": round(max(0.0, float(p) - margin_1step), 2),
                "upper_95": round(float(p) + margin_1step, 2),
            }
            for d, a, p in zip(test_df["order_date"], y_test, test_preds)
        ]

        if val_metrics["rmse"] < best_val_rmse:
            best_val_rmse = val_metrics["rmse"]
            champ_test_rmse = test_metrics["rmse"]
            best_model_obj = algo_name if algo_name in ("SeasonalNaive", "MovingAverage") else est
            best_target_mode = target_mode
            best_algo = algo_name
            best_cov_pct = empirical_cov_pct
            best_one_step_calibrated = one_step_calibrated
            best_calib_days = int(len(y_test))

        run_results.append(
            {
                "algorithm": algo_name,
                "hyperparameters": hyperparams,
                "hpo_summary": hpo_info,
                "metrics": {
                    **test_metrics,
                    "val_rmse": val_metrics["rmse"],
                    "walk_forward_rmse": wf_rmse,
                    "empirical_interval_coverage_pct": empirical_cov_pct,
                    "calibration_sample_days": int(len(y_test)),
                    "interval_calibrated_1step": one_step_calibrated,
                    "train_rows": int(len(train_df)),
                    "val_rows": int(len(val_df)),
                    "test_rows": int(len(test_df)),
                },
                "primary_metric_name": "rmse",
                "primary_metric_value": test_metrics["rmse"],
                "val_metric_value": val_metrics["rmse"],
                "feature_importance": shap_info,
                "artifact_path": str(saved_path),
                "feature_columns": list(FORECAST_FEATURES),
                "extra_payload": {"validation_series": validation_series},
            }
        )

    if best_algo not in ("SeasonalNaive", "MovingAverage") and best_model_obj is not None:
        X_all = feat_df[FORECAST_FEATURES]
        y_all = feat_df["revenue"].to_numpy(dtype=float)
        best_model_obj.fit(X_all, _transform_target(X_all, y_all, best_target_mode))
        joblib.dump(
            {"estimator": best_model_obj, "target_mode": best_target_mode, "features": FORECAST_FEATURES},
            artifact_dir / f"forecast_{best_algo}_champion.joblib",
        )

    future_forecast = _recursive_future_forecast(
        best_model_obj if best_model_obj is not None else "SeasonalNaive",
        daily_df,
        horizon_days=horizon_days,
        residual_std=champ_test_rmse if np.isfinite(champ_test_rmse) else 500.0,
        target_mode=best_target_mode,
    )

    recent_actuals = [
        {
            "date": pd.to_datetime(r["order_date"]).strftime("%Y-%m-%d"),
            "actual_revenue": round(float(r["revenue"]), 2),
        }
        for _, r in daily_df.tail(60).iterrows()
    ]

    interval_is_approximate = (not best_one_step_calibrated) or (horizon_days > 1)
    calib_status = (
        "empirical_1step_calibrated_multistep_approximate"
        if best_one_step_calibrated
        else "insufficient_calibration_approximate"
    )
    ci_method_label = (
        f"Approximate 95% normal-approximation interval: pred +/- 1.96 * test_RMSE * sqrt(1 + 0.02 * h), floored at 0 "
        f"(chronological 1-step holdout empirical coverage: {best_cov_pct:.1f}% across {best_calib_days} days; "
        + (
            "1-step holdout calibrated within tolerance, multi-step recursive band remains approximate)."
            if best_one_step_calibrated
            else "calibration insufficient/outside nominal band — treat intervals strictly as approximate)."
        )
    )

    return run_results, {
        "champion_algorithm": best_algo,
        "horizon_days": horizon_days,
        "total_predicted_revenue": round(sum(f["predicted_revenue"] for f in future_forecast), 2),
        "avg_daily_predicted": round(
            sum(f["predicted_revenue"] for f in future_forecast) / max(len(future_forecast), 1), 2
        ),
        "empirical_interval_coverage_pct": best_cov_pct,
        "calibration_sample_days": best_calib_days,
        "interval_calibrated": best_one_step_calibrated,
        "interval_is_approximate": interval_is_approximate,
        "calibration_status": calib_status,
        "confidence_interval_method": ci_method_label,
        "recent_actuals": recent_actuals,
        "future_forecast": future_forecast,
    }
