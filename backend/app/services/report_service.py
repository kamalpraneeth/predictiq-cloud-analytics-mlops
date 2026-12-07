"""PDF, CSV, Excel, JSON reporting and Power BI Star Schema export bundle service."""

from __future__ import annotations

import gc
import io
import json
import zipfile
from datetime import datetime, timezone
from typing import TYPE_CHECKING, Dict, Iterable, Iterator, Optional, Tuple

from sqlalchemy.orm import Session

if TYPE_CHECKING:
    import pandas as pd

from app.models.analytics_record import AnomalyTransaction, CustomerChurnRecord
from app.models.dataset import Dataset
from app.models.ml_run import MLModelRun
from app.models.monitoring import MonitoringReport
from app.models.prediction import PredictionResult
from app.models.user import User
from app.models.warehouse import (
    DimCustomer,
    DimDate,
    DimProduct,
    DimRegion,
    FactSales,
)
from app.services.analytics_service import get_executive_dashboard
from app.services.tenant_scope import (
    filter_org_scoped_query,
    resolve_scoped_dataset_ids,
    strip_tenant_key_prefix,
)


def _iter_powerbi_star_tables(
    db: Session,
    *,
    organization_id: Optional[int] = None,
    only_synthetic: bool = False,
    dataset_id: Optional[int] = None,
    user: Optional[User] = None,
) -> Iterator[Tuple[str, pd.DataFrame]]:
    """Stream tenant-scoped Star Schema tables one-by-one via scalar column queries to keep RAM flat."""
    import pandas as pd

    sales_ds_ids, is_private = resolve_scoped_dataset_ids(
        db,
        organization_id=organization_id,
        dataset_type="retail_transactions" if dataset_id is None else None,
        dataset_id=dataset_id,
        only_synthetic=only_synthetic,
        user=user,
    )
    churn_ds_ids, _ = resolve_scoped_dataset_ids(
        db,
        organization_id=organization_id,
        dataset_type="customer_churn",
        only_synthetic=only_synthetic,
        user=user,
    )
    anom_ds_ids, _ = resolve_scoped_dataset_ids(
        db,
        organization_id=organization_id,
        dataset_type="anomaly_transactions",
        only_synthetic=only_synthetic,
        user=user,
    )

    sales_q = db.query(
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
    )
    if sales_ds_ids is not None:
        sales_rows = sales_q.filter(FactSales.dataset_id.in_(sales_ds_ids)).all() if sales_ds_ids else []
    else:
        sales_rows = sales_q.all()

    date_keys = {r[3] for r in sales_rows}
    cust_keys = {r[4] for r in sales_rows}
    prod_keys = {r[5] for r in sales_rows}
    reg_keys = {r[6] for r in sales_rows}

    date_q = db.query(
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
    if sales_ds_ids is not None:
        date_rows = date_q.filter(DimDate.date_key.in_(date_keys)).order_by(DimDate.date_key).all() if date_keys else []
    else:
        date_rows = date_q.order_by(DimDate.date_key).all()
    dim_date = pd.DataFrame.from_records(
        [(r[0], r[1].isoformat(), r[2], r[3], r[4], r[5], r[6], r[7], r[8], r[9], r[10], r[11]) for r in date_rows],
        columns=[
            "date_key", "full_date", "year", "quarter", "month", "month_name",
            "week_of_year", "day_of_month", "day_of_week", "day_name", "is_weekend", "is_month_end",
        ],
    )
    del date_rows
    yield "dim_date", dim_date

    reg_q = db.query(DimRegion.region_key, DimRegion.region_name, DimRegion.market_tier)
    if sales_ds_ids is not None:
        reg_rows = reg_q.filter(DimRegion.region_key.in_(reg_keys)).all() if reg_keys else []
    else:
        reg_rows = reg_q.all()
    yield "dim_region", pd.DataFrame.from_records(reg_rows, columns=["region_key", "region_name", "market_tier"])
    del reg_rows

    prod_q = db.query(
        DimProduct.product_key,
        DimProduct.product_id,
        DimProduct.product_name,
        DimProduct.category,
        DimProduct.standard_unit_price,
        DimProduct.standard_unit_cost,
    )
    if sales_ds_ids is not None:
        prod_rows = prod_q.filter(DimProduct.product_key.in_(prod_keys)).all() if prod_keys else []
    else:
        prod_rows = prod_q.all()
    yield "dim_product", pd.DataFrame.from_records(
        [(r[0], strip_tenant_key_prefix(r[1]), r[2], r[3], r[4], r[5]) for r in prod_rows],
        columns=["product_key", "product_id", "product_name", "category", "standard_unit_price", "standard_unit_cost"],
    )
    del prod_rows

    cust_q = db.query(
        DimCustomer.customer_key,
        DimCustomer.customer_id,
        DimCustomer.region_key,
        DimCustomer.plan_tier,
        DimCustomer.contract_type,
        DimCustomer.rfm_segment,
        DimCustomer.churn_risk_tier,
        DimCustomer.is_synthetic,
    )
    if sales_ds_ids is not None:
        cust_rows = cust_q.filter(DimCustomer.customer_key.in_(cust_keys)).all() if cust_keys else []
    else:
        cust_rows = cust_q.all()
    yield "dim_customer", pd.DataFrame.from_records(
        [
            (r[0], strip_tenant_key_prefix(r[1]), r[2], r[3] or "Standard", r[4] or "Standard", r[5] or "Unassigned", r[6] or "Unscored", r[7])
            for r in cust_rows
        ],
        columns=[
            "customer_key", "customer_id", "region_key", "plan_tier",
            "contract_type", "rfm_segment", "churn_risk_tier", "is_synthetic",
        ],
    )
    del cust_rows

    yield "fact_sales", pd.DataFrame.from_records(
        [(r[0], r[1], strip_tenant_key_prefix(r[2]), *r[3:]) for r in sales_rows],
        columns=[
            "sales_key", "dataset_id", "order_id", "date_key", "customer_key", "product_key",
            "region_key", "quantity", "unit_price", "discount_pct", "revenue", "cost",
            "profit", "payment_method", "is_outlier", "is_synthetic",
        ],
    )
    del sales_rows

    churn_q = db.query(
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
    )
    if churn_ds_ids is not None:
        churn_rows = churn_q.filter(CustomerChurnRecord.dataset_id.in_(churn_ds_ids)).all() if churn_ds_ids else []
    else:
        churn_rows = churn_q.all()
    yield "fact_churn_predictions", pd.DataFrame.from_records(
        [(strip_tenant_key_prefix(r[0]), r[1], r[2], r[3], r[4], r[5], r[6], r[7], r[8], r[9], r[10] or "Unscored", r[11]) for r in churn_rows],
        columns=[
            "customer_id", "region", "plan_tier", "contract_type", "payment_method",
            "tenure_months", "monthly_charges", "total_charges", "support_tickets",
            "predicted_churn_prob", "risk_tier", "is_synthetic",
        ],
    )
    del churn_rows

    fc_q = filter_org_scoped_query(
        db,
        db.query(PredictionResult).filter(PredictionResult.task_type == "sales_forecasting"),
        PredictionResult,
        organization_id=organization_id,
        only_synthetic=only_synthetic,
        private_workspace=is_private,
    )
    fc_pred = fc_q.order_by(PredictionResult.created_at.desc()).first()
    yield "fact_sales_forecasts", pd.DataFrame(
        fc_pred.predictions_json.get("future_forecast", []) if fc_pred and fc_pred.predictions_json else []
    )

    seg_q = filter_org_scoped_query(
        db,
        db.query(PredictionResult).filter(PredictionResult.task_type == "customer_segmentation"),
        PredictionResult,
        organization_id=organization_id,
        only_synthetic=only_synthetic,
        private_workspace=is_private,
    )
    seg_pred = seg_q.order_by(PredictionResult.created_at.desc()).first()
    yield "fact_customer_segments", pd.DataFrame(
        seg_pred.predictions_json.get("customer_samples", []) if seg_pred and seg_pred.predictions_json else []
    )

    anom_q = db.query(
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
    )
    if anom_ds_ids is not None:
        anom_rows = anom_q.filter(AnomalyTransaction.dataset_id.in_(anom_ds_ids)).all() if anom_ds_ids else []
    else:
        anom_rows = anom_q.all()
    yield "fact_anomalies", pd.DataFrame.from_records(
        [
            (strip_tenant_key_prefix(r[0]), r[1].isoformat(), strip_tenant_key_prefix(r[2]), r[3], r[4], r[5], r[6], r[7], r[8], r[9])
            for r in anom_rows
        ],
        columns=[
            "transaction_id", "timestamp", "customer_id", "category", "region",
            "amount", "quantity", "anomaly_score", "is_anomaly", "is_synthetic",
        ],
    )
    del anom_rows


def build_powerbi_star_tables(
    db: Session,
    *,
    organization_id: Optional[int] = None,
    only_synthetic: bool = False,
    dataset_id: Optional[int] = None,
    user: Optional[User] = None,
) -> Dict[str, pd.DataFrame]:
    """Assemble Star Schema dimensions, facts, and ML predictions for Power BI Desktop."""
    return dict(
        _iter_powerbi_star_tables(
            db,
            organization_id=organization_id,
            only_synthetic=only_synthetic,
            dataset_id=dataset_id,
            user=user,
        )
    )


def _write_streaming_xlsx(sheets: Iterable[Tuple[str, pd.DataFrame]]) -> bytes:
    """Write Excel sheets via openpyxl write_only streaming to avoid large XML DOM retention."""
    import openpyxl
    import pandas as pd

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


def export_powerbi_bundle(
    db: Session,
    export_format: str = "zip",
    *,
    organization_id: Optional[int] = None,
    only_synthetic: bool = False,
    dataset_id: Optional[int] = None,
    user: Optional[User] = None,
) -> Tuple[bytes, str, str]:
    table_iter = _iter_powerbi_star_tables(
        db,
        organization_id=organization_id,
        only_synthetic=only_synthetic,
        dataset_id=dataset_id,
        user=user,
    )
    if export_format == "xlsx":
        return (
            _write_streaming_xlsx(table_iter),
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            "predictiq_powerbi_star_schema.xlsx",
        )

    zip_buf = io.BytesIO()
    with zipfile.ZipFile(zip_buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for name, df in table_iter:
            zf.writestr(f"{name}.csv", df.to_csv(index=False))
            del df
    raw = zip_buf.getvalue()
    zip_buf.close()
    gc.collect()
    return raw, "application/zip", "predictiq_powerbi_star_schema_csv.zip"


def generate_executive_pdf_report(
    db: Session,
    *,
    organization_id: Optional[int] = None,
    only_synthetic: bool = False,
    dataset_id: Optional[int] = None,
    user: Optional[User] = None,
) -> bytes:
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import letter
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
    from sqlalchemy import or_

    dash = get_executive_dashboard(
        db,
        organization_id=organization_id,
        only_synthetic=only_synthetic,
        dataset_id=dataset_id,
        user=user,
    )
    kpis = dash["kpis"]
    champs = (
        filter_org_scoped_query(
            db,
            db.query(MLModelRun).filter(MLModelRun.is_champion.is_(True), MLModelRun.status == "completed"),
            MLModelRun,
            organization_id=organization_id,
            only_synthetic=only_synthetic,
        )
        .all()
    )
    ds_q = db.query(Dataset)
    if only_synthetic:
        ds_q = ds_q.filter(Dataset.is_synthetic.is_(True))
    elif organization_id is not None:
        _, is_priv = resolve_scoped_dataset_ids(db, organization_id=organization_id)
        if is_priv:
            ds_q = ds_q.filter(Dataset.organization_id == organization_id, Dataset.is_synthetic.is_(False))
        else:
            ds_q = ds_q.filter(
                or_(
                    Dataset.organization_id == organization_id,
                    Dataset.organization_id.is_(None) & Dataset.is_synthetic.is_(True),
                )
            )
    datasets = ds_q.all()
    latest_mon = (
        filter_org_scoped_query(
            db,
            db.query(MonitoringReport),
            MonitoringReport,
            organization_id=organization_id,
            only_synthetic=only_synthetic,
        )
        .order_by(MonitoringReport.created_at.desc())
        .first()
    )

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
    dataset_id: int | None = None,
    user: Optional[User] = None,
) -> Tuple[bytes, str, str]:
    if report_type == "executive_summary" and export_format == "pdf":
        return (
            generate_executive_pdf_report(
                db,
                organization_id=organization_id,
                only_synthetic=only_synthetic,
                dataset_id=dataset_id,
                user=user,
            ),
            "application/pdf",
            "predictiq_executive_report.pdf",
        )

    if report_type == "executive_summary":
        payload = get_executive_dashboard(
            db,
            organization_id=organization_id,
            only_synthetic=only_synthetic,
            dataset_id=dataset_id,
            user=user,
        )
        rows = payload["monthly_sales_trends"]
    elif report_type == "sales_forecast":
        pred = (
            filter_org_scoped_query(
                db,
                db.query(PredictionResult).filter(PredictionResult.task_type == "sales_forecasting"),
                PredictionResult,
                organization_id=organization_id,
                only_synthetic=only_synthetic,
            )
            .order_by(PredictionResult.created_at.desc())
            .first()
        )
        rows = pred.predictions_json.get("future_forecast", []) if pred and pred.predictions_json else []
        payload = rows
    elif report_type == "churn_risk":
        pred = (
            filter_org_scoped_query(
                db,
                db.query(PredictionResult).filter(PredictionResult.task_type == "churn_prediction"),
                PredictionResult,
                organization_id=organization_id,
                only_synthetic=only_synthetic,
            )
            .order_by(PredictionResult.created_at.desc())
            .first()
        )
        raw = pred.predictions_json.get("high_risk_customers", []) if pred and pred.predictions_json else []
        rows = [{k: v for k, v in r.items() if k != "top_shap_drivers"} for r in raw]
        payload = raw
    elif report_type == "anomalies":
        pred = (
            filter_org_scoped_query(
                db,
                db.query(PredictionResult).filter(PredictionResult.task_type == "anomaly_detection"),
                PredictionResult,
                organization_id=organization_id,
                only_synthetic=only_synthetic,
            )
            .order_by(PredictionResult.created_at.desc())
            .first()
        )
        rows = pred.predictions_json.get("flagged_transactions", []) if pred and pred.predictions_json else []
        payload = rows
    elif report_type == "data_quality":
        from sqlalchemy import or_

        ds_q = db.query(Dataset)
        if only_synthetic:
            ds_q = ds_q.filter(Dataset.is_synthetic.is_(True))
        elif organization_id is not None:
            _, is_priv = resolve_scoped_dataset_ids(db, organization_id=organization_id)
            if is_priv:
                ds_q = ds_q.filter(
                    Dataset.organization_id == organization_id, Dataset.is_synthetic.is_(False)
                )
            else:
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
        mon_q = filter_org_scoped_query(
            db,
            db.query(MonitoringReport),
            MonitoringReport,
            organization_id=organization_id,
            only_synthetic=only_synthetic,
        )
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
            for m in mon_q.order_by(MonitoringReport.created_at.desc()).all()
        ]
        payload = rows
    else:  # model_runs
        run_q = filter_org_scoped_query(
            db,
            db.query(MLModelRun),
            MLModelRun,
            organization_id=organization_id,
            only_synthetic=only_synthetic,
        )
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
            for r in run_q.order_by(MLModelRun.created_at.desc()).all()
        ]
        payload = rows

    if export_format == "json":
        return json.dumps(payload, indent=2, default=str).encode("utf-8"), "application/json", f"predictiq_{report_type}.json"

    import pandas as pd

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
