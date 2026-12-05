"""PDF, CSV, Excel, JSON reporting and Power BI Star Schema export bundle service."""

import io
import json
import zipfile
from datetime import datetime, timezone
from typing import Dict, Tuple

import pandas as pd
from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
from sqlalchemy.orm import Session

from app.models.analytics_record import AnomalyTransaction, CustomerChurnRecord
from app.models.dataset import Dataset
from app.models.ml_run import MLModelRun
from app.models.monitoring import MonitoringReport
from app.models.prediction import PredictionResult
from app.models.warehouse import (
    DimCustomer,
    DimDate,
    DimProduct,
    DimRegion,
    FactSales,
)
from app.services.analytics_service import get_executive_dashboard


def build_powerbi_star_tables(db: Session) -> Dict[str, pd.DataFrame]:
    """Assemble Star Schema dimensions, facts, and ML predictions for Power BI Desktop."""
    dim_date = pd.DataFrame(
        [
            {
                "date_key": d.date_key,
                "full_date": d.full_date.isoformat(),
                "year": d.year,
                "quarter": d.quarter,
                "month": d.month,
                "month_name": d.month_name,
                "week_of_year": d.week_of_year,
                "day_of_month": d.day_of_month,
                "day_of_week": d.day_of_week,
                "day_name": d.day_name,
                "is_weekend": d.is_weekend,
                "is_month_end": d.is_month_end,
            }
            for d in db.query(DimDate).order_by(DimDate.date_key).all()
        ]
    )
    dim_region = pd.DataFrame(
        [
            {"region_key": r.region_key, "region_name": r.region_name, "market_tier": r.market_tier}
            for r in db.query(DimRegion).all()
        ]
    )
    dim_product = pd.DataFrame(
        [
            {
                "product_key": p.product_key,
                "product_id": p.product_id,
                "product_name": p.product_name,
                "category": p.category,
                "standard_unit_price": p.standard_unit_price,
                "standard_unit_cost": p.standard_unit_cost,
            }
            for p in db.query(DimProduct).all()
        ]
    )
    dim_customer = pd.DataFrame(
        [
            {
                "customer_key": c.customer_key,
                "customer_id": c.customer_id,
                "region_key": c.region_key,
                "plan_tier": c.plan_tier or "Standard",
                "contract_type": c.contract_type or "Standard",
                "rfm_segment": c.rfm_segment or "Unassigned",
                "churn_risk_tier": c.churn_risk_tier or "Unscored",
                "is_synthetic": c.is_synthetic,
            }
            for c in db.query(DimCustomer).all()
        ]
    )
    fact_sales = pd.DataFrame(
        [
            {
                "sales_key": f.sales_key,
                "dataset_id": f.dataset_id,
                "order_id": f.order_id,
                "date_key": f.date_key,
                "customer_key": f.customer_key,
                "product_key": f.product_key,
                "region_key": f.region_key,
                "quantity": f.quantity,
                "unit_price": f.unit_price,
                "discount_pct": f.discount_pct,
                "revenue": f.revenue,
                "cost": f.cost,
                "profit": f.profit,
                "payment_method": f.payment_method,
                "is_outlier": f.is_outlier,
                "is_synthetic": f.is_synthetic,
            }
            for f in db.query(FactSales).all()
        ]
    )
    fact_churn = pd.DataFrame(
        [
            {
                "customer_id": c.customer_id,
                "region": c.region,
                "plan_tier": c.plan_tier,
                "contract_type": c.contract_type,
                "payment_method": c.payment_method,
                "tenure_months": c.tenure_months,
                "monthly_charges": c.monthly_charges,
                "total_charges": c.total_charges,
                "support_tickets": c.support_tickets,
                "predicted_churn_prob": c.predicted_churn_prob,
                "risk_tier": c.risk_tier or "Unscored",
                "is_synthetic": c.is_synthetic,
            }
            for c in db.query(CustomerChurnRecord).all()
        ]
    )
    fc_pred = (
        db.query(PredictionResult)
        .filter(PredictionResult.task_type == "sales_forecasting")
        .order_by(PredictionResult.created_at.desc())
        .first()
    )
    fact_forecasts = pd.DataFrame(
        fc_pred.predictions_json.get("future_forecast", []) if fc_pred and fc_pred.predictions_json else []
    )
    seg_pred = (
        db.query(PredictionResult)
        .filter(PredictionResult.task_type == "customer_segmentation")
        .order_by(PredictionResult.created_at.desc())
        .first()
    )
    fact_segments = pd.DataFrame(
        seg_pred.predictions_json.get("customer_samples", []) if seg_pred and seg_pred.predictions_json else []
    )
    fact_anomalies = pd.DataFrame(
        [
            {
                "transaction_id": a.transaction_id,
                "timestamp": a.timestamp.isoformat(),
                "customer_id": a.customer_id,
                "category": a.category,
                "region": a.region,
                "amount": a.amount,
                "quantity": a.quantity,
                "anomaly_score": a.anomaly_score,
                "is_anomaly": a.is_anomaly,
                "is_synthetic": a.is_synthetic,
            }
            for a in db.query(AnomalyTransaction).all()
        ]
    )
    return {
        "dim_date": dim_date,
        "dim_region": dim_region,
        "dim_product": dim_product,
        "dim_customer": dim_customer,
        "fact_sales": fact_sales,
        "fact_churn_predictions": fact_churn,
        "fact_sales_forecasts": fact_forecasts,
        "fact_customer_segments": fact_segments,
        "fact_anomalies": fact_anomalies,
    }


def export_powerbi_bundle(db: Session, export_format: str = "zip") -> Tuple[bytes, str, str]:
    tables = build_powerbi_star_tables(db)
    if export_format == "xlsx":
        buf = io.BytesIO()
        with pd.ExcelWriter(buf, engine="openpyxl") as writer:
            for name, df in tables.items():
                sheet = name[:31]
                (df if not df.empty else pd.DataFrame({"status": ["no_records"]})).to_excel(
                    writer, sheet_name=sheet, index=False
                )
        return (
            buf.getvalue(),
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            "predictiq_powerbi_star_schema.xlsx",
        )

    zip_buf = io.BytesIO()
    with zipfile.ZipFile(zip_buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for name, df in tables.items():
            zf.writestr(f"{name}.csv", df.to_csv(index=False))
    return zip_buf.getvalue(), "application/zip", "predictiq_powerbi_star_schema_csv.zip"


def generate_executive_pdf_report(db: Session) -> bytes:
    dash = get_executive_dashboard(db)
    kpis = dash["kpis"]
    champs = (
        db.query(MLModelRun)
        .filter(MLModelRun.is_champion.is_(True), MLModelRun.status == "completed")
        .all()
    )
    datasets = db.query(Dataset).all()
    latest_mon = db.query(MonitoringReport).order_by(MonitoringReport.created_at.desc()).first()

    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=letter, title="PredictIQ Executive Report")
    styles = getSampleStyleSheet()
    elements = [
        Paragraph("PredictIQ – Enterprise Predictive Analytics Report", styles["Title"]),
        Paragraph(
            f"Generated UTC: {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')} | "
            f"Datasets: {len(datasets)} | "
            f"{'Includes [SYNTHETIC DEMO] Data' if dash['has_synthetic_data'] else 'Production Datasets'}",
            styles["Normal"],
        ),
        Spacer(1, 12),
        Paragraph("1. Executive Financial & Customer KPIs", styles["Heading2"]),
    ]

    kpi_rows = [
        ["Metric", "Computed Value"],
        ["Total Revenue", f"${kpis['total_revenue']:,.2f}"],
        ["Total Profit", f"${kpis['total_profit']:,.2f}" if kpis["total_profit"] is not None else "Unavailable"],
        ["Profit Margin", f"{kpis['profit_margin_pct']:.2f}%" if kpis["profit_margin_pct"] is not None else "Unavailable"],
        ["Total Orders / Customers", f"{kpis['total_orders']:,} / {kpis['total_customers']:,}"],
        ["Average Order Value", f"${kpis['average_order_value']:,.2f}"],
        ["Completed MoM Growth", f"{kpis['revenue_growth_pct']:.2f}% ({kpis.get('latest_completed_month') or 'N/A'})"],
        [
            "30-Day Predicted Revenue",
            f"${kpis['predicted_future_revenue_30d']:,.2f}" if kpis["predicted_future_revenue_30d"] is not None else "Not trained",
        ],
        [
            "Churn / Retention Rate",
            f"{kpis['customer_churn_rate_pct']}% / {kpis['customer_retention_rate_pct']}%"
            if kpis["customer_churn_rate_pct"] is not None
            else "Not scored",
        ],
    ]
    t = Table(kpi_rows, colWidths=[230, 260])
    t.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1D4ED8")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E1")),
                ("PADDING", (0, 0), (-1, -1), 6),
            ]
        )
    )
    elements.extend([t, Spacer(1, 14), Paragraph("2. Champion ML Models & Versioning", styles["Heading2"])])

    if champs:
        m_rows = [["Task Type", "Algorithm", "Primary Metric", "Version"]] + [
            [c.task_type, c.algorithm, f"{c.primary_metric_name}={c.primary_metric_value}", c.model_version or "v1"]
            for c in champs
        ]
        mt = Table(m_rows, colWidths=[145, 130, 145, 70])
        mt.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0D9488")),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                    ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E1")),
                    ("PADDING", (0, 0), (-1, -1), 5),
                ]
            )
        )
        elements.append(mt)
    else:
        elements.append(Paragraph("No champion models registered yet.", styles["Normal"]))

    if latest_mon:
        elements.extend(
            [
                Spacer(1, 12),
                Paragraph("3. Latest Evidently Drift Monitoring", styles["Heading2"]),
                Paragraph(
                    f"Domain: {latest_mon.task_type} | Drift Share: {latest_mon.drift_share:.1%} "
                    f"(threshold {latest_mon.drift_threshold:.0%}) | Avg PSI: {latest_mon.avg_psi} | "
                    f"Retraining Recommended: {'YES' if latest_mon.retraining_recommended else 'NO'}",
                    styles["Normal"],
                ),
            ]
        )

    doc.build(elements)
    return buf.getvalue()


def generate_analytics_export(
    db: Session, *, report_type: str, export_format: str
) -> Tuple[bytes, str, str]:
    if report_type == "executive_summary" and export_format == "pdf":
        return generate_executive_pdf_report(db), "application/pdf", "predictiq_executive_report.pdf"

    if report_type == "executive_summary":
        payload = get_executive_dashboard(db)
        rows = payload["monthly_sales_trends"]
    elif report_type == "sales_forecast":
        pred = db.query(PredictionResult).filter(PredictionResult.task_type == "sales_forecasting").order_by(PredictionResult.created_at.desc()).first()
        rows = pred.predictions_json.get("future_forecast", []) if pred and pred.predictions_json else []
        payload = rows
    elif report_type == "churn_risk":
        pred = db.query(PredictionResult).filter(PredictionResult.task_type == "churn_prediction").order_by(PredictionResult.created_at.desc()).first()
        raw = pred.predictions_json.get("high_risk_customers", []) if pred and pred.predictions_json else []
        rows = [{k: v for k, v in r.items() if k != "top_shap_drivers"} for r in raw]
        payload = raw
    elif report_type == "anomalies":
        pred = db.query(PredictionResult).filter(PredictionResult.task_type == "anomaly_detection").order_by(PredictionResult.created_at.desc()).first()
        rows = pred.predictions_json.get("flagged_transactions", []) if pred and pred.predictions_json else []
        payload = rows
    elif report_type == "data_quality":
        rows = [
            {
                "dataset_id": d.id,
                "name": d.name,
                "version": d.version,
                "is_synthetic": d.is_synthetic,
                "row_count": d.row_count,
                "quality_score": d.quality_score,
                "status": d.status,
            }
            for d in db.query(Dataset).all()
        ]
        payload = rows
    elif report_type == "drift_monitoring":
        rows = [
            {
                "id": m.id,
                "task_type": m.task_type,
                "drift_share": m.drift_share,
                "avg_psi": m.avg_psi,
                "dataset_drift_detected": m.dataset_drift_detected,
                "retraining_recommended": m.retraining_recommended,
                "created_at": m.created_at.isoformat(),
            }
            for m in db.query(MonitoringReport).order_by(MonitoringReport.created_at.desc()).all()
        ]
        payload = rows
    else:  # model_runs
        rows = [
            {
                "id": r.id,
                "task_type": r.task_type,
                "algorithm": r.algorithm,
                "primary_metric": f"{r.primary_metric_name}={r.primary_metric_value}",
                "is_champion": r.is_champion,
                "model_version": r.model_version,
                "mlflow_run_id": r.mlflow_run_id,
                "status": r.status,
            }
            for r in db.query(MLModelRun).order_by(MLModelRun.created_at.desc()).all()
        ]
        payload = rows

    if export_format == "json":
        return json.dumps(payload, indent=2, default=str).encode("utf-8"), "application/json", f"predictiq_{report_type}.json"

    df = pd.DataFrame(rows)
    if export_format == "xlsx":
        buf = io.BytesIO()
        df.to_excel(buf, index=False, engine="openpyxl")
        return buf.getvalue(), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", f"predictiq_{report_type}.xlsx"

    return df.to_csv(index=False).encode("utf-8"), "text/csv", f"predictiq_{report_type}.csv"
