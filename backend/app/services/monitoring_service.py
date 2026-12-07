"""Model monitoring, drift detection, and ground-truth degradation service."""

from __future__ import annotations

import uuid
from typing import Optional

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.exceptions import ValidationError
from app.core.metrics import DRIFT_SHARE_GAUGE, MODEL_ALERTS_OPEN_GAUGE
from app.models.analytics_record import AnomalyTransaction, CustomerChurnRecord
from app.models.ml_run import MLModelRun
from app.models.mlops_governance import ModelAlert
from app.models.monitoring import MonitoringReport
from app.models.setting import SystemSetting
from app.models.user import User
from app.models.warehouse import DimDate, DimProduct, DimRegion, FactSales
from app.services.activity_service import record_activity
from app.services.tenant_scope import (
    filter_org_scoped_query,
    is_demo_or_viewer,
    resolve_scoped_dataset_ids,
)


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
    import numpy as np
    import pandas as pd
    from mlops.drift_detector import run_evidently_drift_check
    from mlops.governance import create_model_alert

    settings = get_settings()
    drift_t, psi_t, perf_drop_t = _get_thresholds(db)
    threshold = drift_threshold_override if drift_threshold_override is not None else drift_t

    prediction_col: Optional[str] = None
    perf_summary: Optional[dict] = None
    model_run: Optional[MLModelRun] = None

    org_id = user.organization_id if user else None
    only_syn = is_demo_or_viewer(user)

    if task_type == "customer_churn":
        churn_ds_ids, is_priv = resolve_scoped_dataset_ids(
            db, organization_id=org_id, dataset_type="customer_churn", only_synthetic=only_syn, user=user
        )
        q = db.query(CustomerChurnRecord)
        if churn_ds_ids is not None:
            q = q.filter(CustomerChurnRecord.dataset_id.in_(churn_ds_ids)) if churn_ds_ids else q.filter(False)
        rows = q.order_by(CustomerChurnRecord.id.asc()).all()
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
            filter_org_scoped_query(
                db,
                db.query(MLModelRun).filter(
                    MLModelRun.task_type == "churn_prediction", MLModelRun.is_champion.is_(True)
                ),
                MLModelRun,
                organization_id=org_id,
                only_synthetic=only_syn,
                private_workspace=is_priv,
            )
            .order_by(MLModelRun.completed_at.desc())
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
        sales_ds_ids, is_priv = resolve_scoped_dataset_ids(
            db, organization_id=org_id, dataset_type="retail_transactions", only_synthetic=only_syn, user=user
        )
        q = (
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
        )
        if sales_ds_ids is not None:
            q = q.filter(FactSales.dataset_id.in_(sales_ds_ids)) if sales_ds_ids else q.filter(False)
        rows = q.order_by(DimDate.full_date.asc()).all()
        if len(rows) < 20:
            raise ValidationError("Need at least 20 sales records for drift monitoring.")
        df = pd.DataFrame([dict(r._mapping) for r in rows])
        mid = len(df) // 2
        ref_df, cur_df = df.iloc[:mid].copy(), df.iloc[mid:].copy()
        model_run = (
            filter_org_scoped_query(
                db,
                db.query(MLModelRun).filter(
                    MLModelRun.task_type == "sales_forecasting", MLModelRun.is_champion.is_(True)
                ),
                MLModelRun,
                organization_id=org_id,
                only_synthetic=only_syn,
                private_workspace=is_priv,
            )
            .order_by(MLModelRun.completed_at.desc())
            .first()
        )

    elif task_type == "anomaly_transactions":
        anom_ds_ids, is_priv = resolve_scoped_dataset_ids(
            db, organization_id=org_id, dataset_type="anomaly_transactions", only_synthetic=only_syn, user=user
        )
        q = db.query(AnomalyTransaction)
        if anom_ds_ids is not None:
            q = q.filter(AnomalyTransaction.dataset_id.in_(anom_ds_ids)) if anom_ds_ids else q.filter(False)
        rows = q.order_by(AnomalyTransaction.id.asc()).all()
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
            filter_org_scoped_query(
                db,
                db.query(MLModelRun).filter(
                    MLModelRun.task_type == "anomaly_detection", MLModelRun.is_champion.is_(True)
                ),
                MLModelRun,
                organization_id=org_id,
                only_synthetic=only_syn,
                private_workspace=is_priv,
            )
            .order_by(MLModelRun.completed_at.desc())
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
        organization_id=user.organization_id if user else (model_run.organization_id if model_run else None),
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

    DRIFT_SHARE_GAUGE.labels(task_type).set(float(report.drift_share))
    if report.dataset_drift_detected or report.retraining_recommended:
        create_model_alert(
            db,
            task_type=task_type,
            alert_type="data_drift" if report.dataset_drift_detected else "performance_degradation",
            severity="critical" if report.drift_share >= 0.50 else "warning",
            title=f"Drift / Degradation Alert on {task_type} (drift_share={report.drift_share:.1%})",
            message=report.recommendation_reason,
            organization_id=report.organization_id,
            model_run_id=report.model_run_id,
            monitoring_report_id=report.id,
            metrics={"drift_share": report.drift_share, "avg_psi": report.avg_psi},
        )
        MODEL_ALERTS_OPEN_GAUGE.set(db.query(ModelAlert).filter(ModelAlert.status == "open").count())

    record_activity(
        db,
        action="DRIFT_MONITORING_EXECUTED",
        category="monitoring",
        resource_type="monitoring_report",
        resource_id=str(report.id),
        description=(
            f"Drift check ({task_type}): drift_share={report.drift_share:.1%}, "
            f"avg_psi={report.avg_psi}, retrain={'YES' if report.retraining_recommended else 'NO'}"
        ),
        user=user,
        metadata={"monitoring_report_id": report.id, "simulated_shift": simulate_shift},
    )
    return report


def run_concept_drift_check(
    db: Session,
    *,
    task_type: str,
    samples: list[dict],
    user: Optional[User] = None,
) -> dict:
    """Evaluate real concept drift & live performance degradation when ground-truth labels arrive."""
    import numpy as np
    from sklearn.metrics import accuracy_score, brier_score_loss, f1_score, roc_auc_score
    from mlops.drift_detector import compute_psi
    from mlops.governance import create_model_alert

    _, _, perf_drop_t = _get_thresholds(db)
    y_prob = np.array([float(s["predicted_prob"]) for s in samples], dtype=float)
    y_true = np.array([int(s["actual_label"]) for s in samples], dtype=int)
    y_pred = (y_prob >= 0.5).astype(int)

    live_acc = round(float(accuracy_score(y_true, y_pred)), 4)
    live_f1 = round(float(f1_score(y_true, y_pred, zero_division=0)), 4)
    live_brier = round(float(brier_score_loss(y_true, y_prob)), 4)
    live_auc = (
        round(float(roc_auc_score(y_true, y_prob)), 4)
        if len(np.unique(y_true)) >= 2
        else None
    )
    residuals = np.abs(y_true - y_prob)
    mean_abs_residual = round(float(np.mean(residuals)), 4)

    champ = (
        filter_org_scoped_query(
            db,
            db.query(MLModelRun).filter(
                MLModelRun.task_type == task_type, MLModelRun.is_champion.is_(True)
            ),
            MLModelRun,
            organization_id=user.organization_id if user else None,
            only_synthetic=is_demo_or_viewer(user),
        )
        .order_by(MLModelRun.completed_at.desc())
        .first()
    )
    base_metrics = (champ.metrics_json or {}) if champ else {}
    base_auc = float(base_metrics.get("roc_auc", 0.75))
    base_f1 = float(base_metrics.get("f1_score", 0.50))

    auc_drop = round(base_auc - live_auc, 4) if live_auc is not None else 0.0
    f1_drop = round(base_f1 - live_f1, 4)
    concept_drift_detected = bool(
        (live_auc is not None and auc_drop > perf_drop_t)
        or (f1_drop > perf_drop_t)
        or (live_brier > 0.30)
    )

    ref_probs = np.clip(y_true.astype(float) * 0.7 + 0.15, 0.01, 0.99)
    pred_psi = compute_psi(ref_probs, y_prob)

    alert_id = None
    if concept_drift_detected:
        alert = create_model_alert(
            db,
            task_type=task_type,
            alert_type="concept_drift",
            severity="critical" if (auc_drop > 0.10 or f1_drop > 0.10) else "warning",
            title=f"Concept Drift & Performance Degradation Detected ({task_type})",
            message=(
                f"Live ROC-AUC={live_auc} (baseline {base_auc}, drop={auc_drop:+.4f}), "
                f"Live F1={live_f1} (baseline {base_f1}, drop={f1_drop:+.4f}), Brier={live_brier}."
            ),
            organization_id=user.organization_id if user else None,
            model_run_id=champ.id if champ else None,
            metrics={
                "live_roc_auc": live_auc,
                "baseline_roc_auc": base_auc,
                "auc_drop": auc_drop,
                "live_f1": live_f1,
                "baseline_f1": base_f1,
                "f1_drop": f1_drop,
                "brier_score": live_brier,
            },
        )
        alert_id = alert.id
        MODEL_ALERTS_OPEN_GAUGE.set(db.query(ModelAlert).filter(ModelAlert.status == "open").count())

    record_activity(
        db,
        action="CONCEPT_DRIFT_EVALUATED",
        category="monitoring",
        resource_type="ml_model_run",
        resource_id=str(champ.id) if champ else None,
        description=(
            f"Concept drift evaluated ({len(samples)} labeled samples): "
            f"live_auc={live_auc}, live_f1={live_f1}, drift={concept_drift_detected}"
        ),
        user=user,
    )
    return {
        "task_type": task_type,
        "model_run_id": champ.id if champ else None,
        "sample_count": len(samples),
        "concept_drift_detected": concept_drift_detected,
        "retraining_recommended": concept_drift_detected,
        "live_metrics": {
            "roc_auc": live_auc,
            "f1_score": live_f1,
            "accuracy": live_acc,
            "brier_score": live_brier,
            "mean_abs_residual": mean_abs_residual,
            "prediction_psi": pred_psi,
        },
        "baseline_metrics": {"roc_auc": base_auc, "f1_score": base_f1},
        "degradation": {
            "auc_drop": auc_drop,
            "f1_drop": f1_drop,
            "threshold": perf_drop_t,
        },
        "alert_id": alert_id,
    }
