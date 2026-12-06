"""PDF, CSV, Excel, JSON reporting and Power BI Star Schema export bundle service."""

import gc
import io
import json
import zipfile
from datetime import datetime, timezone
from typing import Dict, Iterable, Iterator, Tuple

import pandas as pd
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


def _iter_powerbi_star_tables(db: Session) -> Iterator[Tuple[str, pd.DataFrame]]:
    """Stream Star Schema tables one-by-one via scalar column queries to keep RAM flat."""
    date_rows = (
        db.query(
            DimDate.date_key,
            DimDate.full_date,
            DimDate.year,
            DimDate.quarter,
            DimDate.month,
            DimDate.month_name,
            DimDate.week_of_year,
            DimDate.day_of_month,
            DimDate.day_of_week,
            DimDate.day_name,
            DimDate.is_weekend,
            DimDate.is_month_end,
        )
        .order_by(DimDate.date_key)
        .all()
    )
    dim_date = pd.DataFrame.from_records(
        [(r[0], r[1].isoformat(), r[2], r[3], r[4], r[5], r[6], r[7], r[8], r[9], r[10], r[11]) for r in date_rows],
        columns=[
            "date_key", "full_date", "year", "quarter", "month", "month_name",
            "week_of_year", "day_of_month", "day_of_week", "day_name", "is_weekend", "is_month_end",
        ],
    )
    del date_rows
    yield "dim_date", dim_date

    reg_rows = db.query(DimRegion.region_key, DimRegion.region_name, DimRegion.market_tier).all()
    yield "dim_region", pd.DataFrame.from_records(reg_rows, columns=["region_key", "region_name", "market_tier"])
    del reg_rows

    prod_rows = db.query(
        DimProduct.product_key,
        DimProduct.product_id,
        DimProduct.product_name,
        DimProduct.category,
        DimProduct.standard_unit_price,
        DimProduct.standard_unit_cost,
    ).all()
    yield "dim_product", pd.DataFrame.from_records(
        prod_rows,
        columns=["product_key", "product_id", "product_name", "category", "standard_unit_price", "standard_unit_cost"],
    )
    del prod_rows

    cust_rows = db.query(
        DimCustomer.customer_key,
        DimCustomer.customer_id,
        DimCustomer.region_key,
        DimCustomer.plan_tier,
        DimCustomer.contract_type,
        DimCustomer.rfm_segment,
        DimCustomer.churn_risk_tier,
        DimCustomer.is_synthetic,
    ).all()
    yield "dim_customer", pd.DataFrame.from_records(
        [
            (r[0], r[1], r[2], r[3] or "Standard", r[4] or "Standard", r[5] or "Unassigned", r[6] or "Unscored", r[7])
            for r in cust_rows
        ],
        columns=[
            "customer_key", "customer_id", "region_key", "plan_tier",
            "contract_type", "rfm_segment", "churn_risk_tier", "is_synthetic",
        ],
    )
    del cust_rows

    sales_rows = db.query(
        FactSales.sales_key,
        FactSales.dataset_id,
        FactSales.order_id,
        FactSales.date_key,
        FactSales.customer_key,
        FactSales.product_key,
        FactSales.region_key,
        FactSales.quantity,
        FactSales.unit_price,
        FactSales.discount_pct,
        FactSales.revenue,
        FactSales.cost,
        FactSales.profit,
        FactSales.payment_method,
        FactSales.is_outlier,
        FactSales.is_synthetic,
    ).all()
    yield "fact_sales", pd.DataFrame.from_records(
        sales_rows,
        columns=[
            "sales_key", "dataset_id", "order_id", "date_key", "customer_key", "product_key",
            "region_key", "quantity", "unit_price", "discount_pct", "revenue", "cost",
            "profit", "payment_method", "is_outlier", "is_synthetic",
        ],
    )
    del sales_rows

    churn_rows = db.query(
        CustomerChurnRecord.customer_id,
        CustomerChurnRecord.region,
        CustomerChurnRecord.plan_tier,
        CustomerChurnRecord.contract_type,
        CustomerChurnRecord.payment_method,
        CustomerChurnRecord.tenure_months,
        CustomerChurnRecord.monthly_charges,
        CustomerChurnRecord.total_charges,
        CustomerChurnRecord.support_tickets,
        CustomerChurnRecord.predicted_churn_prob,
        CustomerChurnRecord.risk_tier,
        CustomerChurnRecord.is_synthetic,
    ).all()
    yield "fact_churn_predictions", pd.DataFrame.from_records(
        [(r[0], r[1], r[2], r[3], r[4], r[5], r[6], r[7], r[8], r[9], r[10] or "Unscored", r[11]) for r in churn_rows],
        columns=[
            "customer_id", "region", "plan_tier", "contract_type", "payment_method",
            "tenure_months", "monthly_charges", "total_charges", "support_tickets",
            "predicted_churn_prob", "risk_tier", "is_synthetic",
        ],
    )
    del churn_rows

    fc_pred = (
        db.query(PredictionResult.predictions_json)
        .filter(PredictionResult.task_type == "sales_forecasting")
        .order_by(PredictionResult.created_at.desc())
        .first()
    )
    yield "fact_sales_forecasts", pd.DataFrame(
        fc_pred[0].get("future_forecast", []) if fc_pred and fc_pred[0] else []
    )

    seg_pred = (
        db.query(PredictionResult.predictions_json)
        .filter(PredictionResult.task_type == "customer_segmentation")
        .order_by(PredictionResult.created_at.desc())
        .first()
    )
    yield "fact_customer_segments", pd.DataFrame(
        seg_pred[0].get("customer_samples", []) if seg_pred and seg_pred[0] else []
    )

    anom_rows = db.query(
        AnomalyTransaction.transaction_id,
        AnomalyTransaction.timestamp,
        AnomalyTransaction.customer_id,
        AnomalyTransaction.category,
        AnomalyTransaction.region,
        AnomalyTransaction.amount,
        AnomalyTransaction.quantity,
        AnomalyTransaction.anomaly_score,
        AnomalyTransaction.is_anomaly,
        AnomalyTransaction.is_synthetic,
    ).all()
    yield "fact_anomalies", pd.DataFrame.from_records(
        [(r[0], r[1].isoformat(), r[2], r[3], r[4], r[5], r[6], r[7], r[8], r[9]) for r in anom_rows],
        columns=[
            "transaction_id", "timestamp", "customer_id", "category", "region",
            "amount", "quantity", "anomaly_score", "is_anomaly", "is_synthetic",
        ],
    )
    del anom_rows


def build_powerbi_star_tables(db: Session) -> Dict[str, pd.DataFrame]:
    """Assemble Star Schema dimensions, facts, and ML predictions for Power BI Desktop."""
    return dict(_iter_powerbi_star_tables(db))


def _write_streaming_xlsx(sheets: Iterable[Tuple[str, pd.DataFrame]]) -> bytes:
    """Write Excel sheets via openpyxl write_only streaming to avoid large XML DOM retention."""
    import openpyxl

    wb = openpyxl.Workbook(write_only=True)
    for name, df in sheets:
        ws = wb.create_sheet(title=name[:31])
        out_df = df if not df.empty else pd.DataFrame({"status": ["no_records"]})
        safe_df = out_df.astype(object).where(pd.notna(out_df), None)
        ws.append([str(c) for c in safe_df.columns])
        for row in safe_df.itertuples(index=False, name=None):
            ws.append(list(row))
        del safe_df, out_df, df
    buf = io.BytesIO()
    wb.save(buf)
    wb.close()
    raw = buf.getvalue()
    buf.close()
    gc.collect()
    return raw


def export_powerbi_bundle(db: Session, export_format: str = "zip") -> Tuple[bytes, str, str]:
    if export_format == "xlsx":
        return (
            _write_streaming_xlsx(_iter_powerbi_star_tables(db)),
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            "predictiq_powerbi_star_schema.xlsx",
        )

    zip_buf = io.BytesIO()
    with zipfile.ZipFile(zip_buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for name, df in _iter_powerbi_star_tables(db):
            zf.writestr(f"{name}.csv", df.to_csv(index=False))
            del df
    raw = zip_buf.getvalue()
    zip_buf.close()
    gc.collect()
    return raw, "application/zip", "predictiq_powerbi_star_schema_csv.zip"


def generate_executive_pdf_report(db: Session) -> bytes:
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import letter
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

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
    db: Session,
    *,
    report_type: str,
    export_format: str,
    organization_id: int | None = None,
    only_synthetic: bool = False,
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
        from sqlalchemy import or_

        ds_q = db.query(Dataset)
        if only_synthetic:
            ds_q = ds_q.filter(Dataset.is_synthetic.is_(True))
        if organization_id is not None:
            ds_q = ds_q.filter(
                or_(
                    Dataset.organization_id == organization_id,
                    Dataset.organization_id.is_(None) & Dataset.is_synthetic.is_(True),
                )
            )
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
            for d in ds_q.all()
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
        return (
            _write_streaming_xlsx([(report_type[:31], df)]),
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            f"predictiq_{report_type}.xlsx",
        )

    csv_bytes = df.to_csv(index=False).encode("utf-8")
    del df
    gc.collect()
    return csv_bytes, "text/csv", f"predictiq_{report_type}.csv"
