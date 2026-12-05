"""Model monitoring, drift detection, and ground-truth degradation service."""

import uuid
from typing import Optional

import numpy as np
import pandas as pd
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.exceptions import ValidationError
from app.models.analytics_record import AnomalyTransaction, CustomerChurnRecord
from app.models.ml_run import MLModelRun
from app.models.monitoring import MonitoringReport
from app.models.setting import SystemSetting
from app.models.user import User
from app.models.warehouse import DimDate, DimProduct, DimRegion, FactSales
from app.services.activity_service import record_activity
from mlops.drift_detector import run_evidently_drift_check


def _get_thresholds(db: Session) -> tuple[float, float, float]:
    settings = get_settings()
    drift_t = settings.DRIFT_SHARE_THRESHOLD
    psi_t = settings.PSI_THRESHOLD
    perf_drop_t = settings.PERFORMANCE_DROP_THRESHOLD
    row = db.query(SystemSetting).filter(SystemSetting.key == "monitoring_thresholds").first()
    if row and isinstance(row.value_json, dict):
        drift_t = float(row.value_json.get("drift_share_threshold", drift_t))
        psi_t = float(row.value_json.get("psi_threshold", psi_t))
        perf_drop_t = float(row.value_json.get("performance_drop_threshold", perf_drop_t))
    return drift_t, psi_t, perf_drop_t


def run_drift_monitoring(
    db: Session,
    *,
    task_type: str = "customer_churn",
    drift_threshold_override: Optional[float] = None,
    simulate_shift: bool = False,
    user: Optional[User] = None,
) -> MonitoringReport:
    settings = get_settings()
    drift_t, psi_t, perf_drop_t = _get_thresholds(db)
    threshold = drift_threshold_override if drift_threshold_override is not None else drift_t

    prediction_col: Optional[str] = None
    perf_summary: Optional[dict] = None
    model_run: Optional[MLModelRun] = None

    if task_type == "customer_churn":
        rows = db.query(CustomerChurnRecord).order_by(CustomerChurnRecord.id.asc()).all()
        if len(rows) < 20:
            raise ValidationError("Need at least 20 customer churn records for drift monitoring.")
        df = pd.DataFrame(
            [
                {
                    "tenure_months": r.tenure_months,
                    "monthly_charges": r.monthly_charges,
                    "total_charges": r.total_charges,
                    "support_tickets": r.support_tickets,
                    "login_frequency_30d": r.login_frequency_30d,
                    "payment_delay_days": r.payment_delay_days,
                    "predicted_churn_prob": r.predicted_churn_prob,
                    "churned": r.churned,
                }
                for r in rows
            ]
        )
        mid = len(df) // 2
        ref_df = df.iloc[:mid].drop(columns=["churned"]).copy()
        cur_df = df.iloc[mid:].drop(columns=["churned"]).copy()
        if df["predicted_churn_prob"].notna().all():
            prediction_col = "predicted_churn_prob"
        else:
            ref_df = ref_df.drop(columns=["predicted_churn_prob"])
            cur_df = cur_df.drop(columns=["predicted_churn_prob"])

        model_run = (
            db.query(MLModelRun)
            .filter(MLModelRun.task_type == "churn_prediction", MLModelRun.is_champion.is_(True))
            .first()
        )
        if df["predicted_churn_prob"].notna().all() and model_run and model_run.metrics_json:
            from sklearn.metrics import accuracy_score, f1_score

            cur_probs = df.iloc[mid:]["predicted_churn_prob"].to_numpy(dtype=float)
            cur_true = df.iloc[mid:]["churned"].to_numpy(dtype=int)
            cur_preds = (cur_probs >= 0.5).astype(int)
            cur_f1 = round(float(f1_score(cur_true, cur_preds, zero_division=0)), 4)
            cur_acc = round(float(accuracy_score(cur_true, cur_preds)), 4)
            base_f1 = float(model_run.metrics_json.get("f1_score", cur_f1))
            degraded = (base_f1 - cur_f1) > perf_drop_t
            perf_summary = {
                "evaluated": True,
                "baseline_f1": base_f1,
                "current_f1": cur_f1,
                "current_accuracy": cur_acc,
                "degraded": degraded,
                "note": f"Current F1={cur_f1} vs baseline F1={base_f1} (drop={base_f1 - cur_f1:+.4f})",
            }

    elif task_type == "retail_transactions":
        rows = (
            db.query(
                FactSales.quantity,
                FactSales.unit_price,
                FactSales.discount_pct,
                FactSales.revenue,
                DimProduct.category,
                DimRegion.region_name.label("region"),
            )
            .join(DimDate, FactSales.date_key == DimDate.date_key)
            .join(DimProduct, FactSales.product_key == DimProduct.product_key)
            .join(DimRegion, FactSales.region_key == DimRegion.region_key)
            .order_by(DimDate.full_date.asc())
            .all()
        )
        if len(rows) < 20:
            raise ValidationError("Need at least 20 sales records for drift monitoring.")
        df = pd.DataFrame([dict(r._mapping) for r in rows])
        mid = len(df) // 2
        ref_df, cur_df = df.iloc[:mid].copy(), df.iloc[mid:].copy()
        model_run = (
            db.query(MLModelRun)
            .filter(MLModelRun.task_type == "sales_forecasting", MLModelRun.is_champion.is_(True))
            .first()
        )

    elif task_type == "anomaly_transactions":
        rows = db.query(AnomalyTransaction).order_by(AnomalyTransaction.id.asc()).all()
        if len(rows) < 20:
            raise ValidationError("Need at least 20 anomaly transaction records for drift monitoring.")
        df = pd.DataFrame(
            [
                {
                    "amount": r.amount,
                    "quantity": r.quantity,
                    "hour_of_day": r.hour_of_day,
                    "velocity_24h": r.velocity_24h,
                    "distance_from_home_km": r.distance_from_home_km,
                }
                for r in rows
            ]
        )
        mid = len(df) // 2
        ref_df, cur_df = df.iloc[:mid].copy(), df.iloc[mid:].copy()
        model_run = (
            db.query(MLModelRun)
            .filter(MLModelRun.task_type == "anomaly_detection", MLModelRun.is_champion.is_(True))
            .first()
        )
    else:
        raise ValidationError(f"Unsupported monitoring domain: {task_type}")

    if simulate_shift:
        rng = np.random.default_rng(99)
        for col in cur_df.select_dtypes(include=[np.number]).columns:
            if col == prediction_col:
                cur_df[col] = np.clip(cur_df[col] + 0.22, 0.0, 1.0)
            else:
                std = float(cur_df[col].std()) or 1.0
                cur_df[col] = cur_df[col] * 1.45 + rng.normal(std * 0.8, std * 0.2, size=len(cur_df))

    html_rel = f"exports/evidently_{task_type}_{uuid.uuid4().hex[:8]}.html"
    html_path = settings.data_dir_path / html_rel

    result = run_evidently_drift_check(
        ref_df,
        cur_df,
        drift_threshold=threshold,
        psi_threshold=psi_t,
        html_output_path=html_path,
        prediction_col=prediction_col,
        performance_summary=perf_summary,
    )

    report = MonitoringReport(
        task_type=task_type,
        model_run_id=model_run.id if model_run else None,
        reference_rows=result["reference_rows"],
        current_rows=result["current_rows"],
        dataset_drift_detected=result["dataset_drift_detected"],
        drifted_features_count=result["drifted_features_count"],
        total_features_count=result["total_features_count"],
        drift_share=result["drift_share"],
        drift_threshold=result["drift_threshold"],
        avg_psi=result["avg_psi"],
        retraining_recommended=result["retraining_recommended"],
        recommendation_reason=result["recommendation_reason"],
        feature_drift_json=result["feature_drift"],
        prediction_drift_json=result["prediction_drift"],
        performance_summary_json=result["performance_summary"],
        report_html_key=html_rel,
    )
    db.add(report)
    db.commit()
    db.refresh(report)

    record_activity(
        db,
        action="DRIFT_MONITORING_EXECUTED",
        category="monitoring",
        description=(
            f"Drift check ({task_type}): drift_share={report.drift_share:.1%}, "
            f"avg_psi={report.avg_psi}, retrain={'YES' if report.retraining_recommended else 'NO'}"
        ),
        user=user,
        metadata={"monitoring_report_id": report.id, "simulated_shift": simulate_shift},
    )
    return report
