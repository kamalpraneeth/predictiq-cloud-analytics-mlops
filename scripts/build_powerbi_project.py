"""Generate PredictIQ Power BI Theme JSON, CSV ML metadata, TMDL Semantic Model (.pbip), and 5-page Report."""

from __future__ import annotations

import argparse
import hashlib
import json
import pathlib
import shutil
import sqlite3
from typing import Any, Dict, List, Optional, Tuple
import uuid

import pandas as pd

ROOT = pathlib.Path(__file__).resolve().parents[1]
POWERBI_DIR = ROOT / "powerbi"
SAMPLE_DATA_DIR = POWERBI_DIR / "sample_data"
THEME_DIR = POWERBI_DIR / "themes"
PBIP_NAME = "PredictIQ_Enterprise_Analytics"

# PredictIQ Design System tokens (from design specification)
NAVY = "#0F172A"
NAVY_SOFT = "#1E293B"
BLUE = "#2563EB"
TEAL = "#14B8A6"
BG_CANVAS = "#F8FAFC"
BG_CARD = "#FFFFFF"
BORDER_SUBTLE = "#E2E8F0"
TEXT_PRIMARY = "#1E293B"
TEXT_SECONDARY = "#64748B"
GREEN = "#16A34A"
RED = "#DC2626"
AMBER = "#F59E0B"
SKY = "#0284C7"

PAGE_SPECS = [
    ("ReportSection001", "Executive Overview"),
    ("ReportSection002", "Sales Analytics"),
    ("ReportSection003", "Customer Analytics"),
    ("ReportSection004", "Regional & Product"),
    ("ReportSection005", "Predictive Intelligence"),
]

TOOLTIP_SECTION = "ReportSectionTooltip"
DRILL_SECTION = "ReportSectionDrillCustomer"
RESET_BOOKMARK_PREFIX = "BookmarkResetPredictIQ_"


def stable_id(seed: str, length: int = 20) -> str:
    return hashlib.sha256(seed.encode("utf-8")).hexdigest()[:length]


def lit(val: Any) -> Dict[str, Any]:
    if isinstance(val, bool):
        return {"expr": {"Literal": {"Value": "true" if val else "false"}}}
    if isinstance(val, (int, float)):
        return {"expr": {"Literal": {"Value": f"{val}D" if isinstance(val, float) else f"{val}L"}}}
    return {"expr": {"Literal": {"Value": f"'{str(val)}'"}}}


def solid_color(hex_color: str) -> Dict[str, Any]:
    return {"solid": {"color": lit(hex_color)}}


def col_select(alias: str, entity: str, prop: str) -> Dict[str, Any]:
    return {
        "Column": {"Expression": {"SourceRef": {"Source": alias}}, "Property": prop},
        "Name": f"{entity}.{prop}",
        "NativeReferenceName": prop,
    }


def meas_select(alias: str, entity: str, prop: str, ref_name: Optional[str] = None) -> Dict[str, Any]:
    return {
        "Measure": {"Expression": {"SourceRef": {"Source": alias}}, "Property": prop},
        "Name": f"{entity}.{prop}",
        "NativeReferenceName": ref_name or prop,
    }


def agg_select(alias: str, entity: str, prop: str, func_id: int = 0) -> Dict[str, Any]:
    # func_id: 0=Sum, 1=Avg, 2=DistinctCount, 5=Count
    return {
        "Aggregation": {
            "Expression": {"Column": {"Expression": {"SourceRef": {"Source": alias}}, "Property": prop}},
            "Function": func_id,
        },
        "Name": f"{entity}.{prop}",
        "NativeReferenceName": prop,
    }


def build_theme_json() -> Dict[str, Any]:
    return {
        "name": "PredictIQ Enterprise Navy & Teal",
        "dataColors": [BLUE, TEAL, SKY, GREEN, AMBER, "#7C3AED", RED, TEXT_SECONDARY],
        "background": BG_CANVAS,
        "foreground": TEXT_PRIMARY,
        "tableAccent": BLUE,
        "good": GREEN,
        "neutral": AMBER,
        "bad": RED,
        "maximum": BLUE,
        "center": TEAL,
        "minimum": "#CBD5E1",
        "textClasses": {
            "title": {"fontFace": "Segoe UI", "fontSize": 12, "color": TEXT_PRIMARY},
            "header": {"fontFace": "Segoe UI", "fontSize": 11, "color": NAVY},
            "callout": {"fontFace": "Segoe UI", "fontSize": 22, "color": NAVY},
            "label": {"fontFace": "Segoe UI", "fontSize": 9, "color": TEXT_SECONDARY},
        },
        "visualStyles": {
            "*": {
                "*": {
                    "background": [{"show": True, "color": solid_color(BG_CARD), "transparency": 0}],
                    "border": [
                        {
                            "show": True,
                            "color": solid_color(BORDER_SUBTLE),
                            "radius": 10,
                            "width": 1,
                        }
                    ],
                    "dropShadow": [{"show": False}],
                    "title": [
                        {
                            "show": True,
                            "fontColor": solid_color(TEXT_PRIMARY),
                            "fontFamily": "Segoe UI",
                            "fontSize": 11,
                            "alignment": "left",
                        }
                    ],
                    "visualHeader": [{"show": True}],
                }
            },
            "page": {
                "*": {
                    "background": [{"color": solid_color(BG_CANVAS), "transparency": 0}],
                    "outspace": [{"color": solid_color(BG_CANVAS), "transparency": 0}],
                }
            },
            "card": {
                "*": {
                    "labels": [
                        {
                            "show": True,
                            "color": solid_color(NAVY),
                            "fontFamily": "Segoe UI",
                            "fontSize": 22,
                        }
                    ],
                    "categoryLabels": [
                        {
                            "show": True,
                            "color": solid_color(TEXT_SECONDARY),
                            "fontFamily": "Segoe UI",
                            "fontSize": 9,
                        }
                    ],
                }
            },
            "slicer": {
                "*": {
                    "header": [
                        {
                            "show": True,
                            "fontColor": solid_color(TEXT_SECONDARY),
                            "fontFamily": "Segoe UI",
                            "fontSize": 9,
                        }
                    ],
                    "items": [
                        {
                            "fontColor": solid_color(TEXT_PRIMARY),
                            "background": solid_color(BG_CARD),
                            "fontFamily": "Segoe UI",
                            "fontSize": 9,
                        }
                    ],
                }
            },
            "tableEx": {
                "*": {
                    "columnHeaders": [
                        {
                            "fontColor": solid_color("#FFFFFF"),
                            "backColor": solid_color(NAVY),
                            "fontFamily": "Segoe UI",
                            "fontSize": 9,
                        }
                    ],
                    "values": [
                        {
                            "fontColorPrimary": solid_color(TEXT_PRIMARY),
                            "backColorPrimary": solid_color(BG_CARD),
                            "fontColorSecondary": solid_color(TEXT_PRIMARY),
                            "backColorSecondary": solid_color(BG_CANVAS),
                            "fontFamily": "Segoe UI",
                            "fontSize": 9,
                        }
                    ],
                    "grid": [
                        {
                            "gridVertical": False,
                            "gridHorizontal": True,
                            "gridHorizontalColor": solid_color(BORDER_SUBTLE),
                            "outlineColor": solid_color(BORDER_SUBTLE),
                        }
                    ],
                }
            },
        },
    }


def export_ml_models_csv() -> int:
    db_path = ROOT / "data" / "predictiq.db"
    fallback_csv = SAMPLE_DATA_DIR / "fact_ml_models.csv"
    if not db_path.exists():
        if fallback_csv.exists():
            return len(pd.read_csv(fallback_csv))
        raise FileNotFoundError(
            f"Missing SQLite database at {db_path} and {fallback_csv}; run scripts/seed_demo_data.py & train_all_models.py first."
        )
    con = sqlite3.connect(str(db_path))
    try:
        sql = """
        SELECT
            r.id AS run_id,
            r.task_type,
            r.algorithm,
            r.model_version,
            r.dataset_version,
            CASE WHEN r.is_champion = 1 THEN 'True' ELSE 'False' END AS is_champion,
            r.primary_metric_name,
            ROUND(r.primary_metric_value, 4) AS primary_metric_value,
            r.mlflow_run_id,
            SUBSTR(r.completed_at, 1, 19) AS completed_at,
            COALESCE(
                (SELECT SUBSTR(MAX(pr.created_at), 1, 19) FROM prediction_results pr WHERE pr.model_run_id = r.id),
                (SELECT SUBSTR(MAX(pr2.created_at), 1, 19) FROM prediction_results pr2 WHERE pr2.task_type = r.task_type),
                SUBSTR(r.completed_at, 1, 19)
            ) AS prediction_timestamp
        FROM ml_model_runs r
        WHERE r.status = 'completed'
        ORDER BY r.task_type, is_champion DESC, r.id
        """
        df = pd.read_sql_query(sql, con)
    finally:
        con.close()
    SAMPLE_DATA_DIR.mkdir(parents=True, exist_ok=True)
    df.to_csv(SAMPLE_DATA_DIR / "fact_ml_models.csv", index=False)
    return len(df)


def m_type_token(dtype: str) -> str:
    return {
        "int64": "Int64.Type",
        "double": "type number",
        "dateTime": "type date",
        "boolean": "type logical",
        "string": "type text",
    }[dtype]


def write_tmdl_table(
    tables_dir: pathlib.Path,
    name: str,
    columns: List[Tuple[str, str, Optional[str], Optional[str]]],
    csv_filename: str,
    extra_block: str = "",
    data_category: Optional[str] = None,
) -> None:
    lines = [f"table {name}"]
    if data_category:
        lines.append(f"\tdataCategory: {data_category}")
    lines.append("")

    for col_name, dtype, fmt, extra in columns:
        lines.append(f"\tcolumn {col_name}")
        lines.append(f"\t\tdataType: {dtype}")
        if fmt:
            lines.append(f"\t\tformatString: {fmt}")
        if extra:
            for ext_line in extra.splitlines():
                lines.append(f"\t\t{ext_line}")
        else:
            lines.append("\t\tsummarizeBy: none" if dtype in ("string", "dateTime", "boolean") else "\t\tsummarizeBy: sum")
        lines.append(f"\t\tsourceColumn: {col_name}")
        lines.append("")

    if extra_block:
        lines.append(extra_block.rstrip())
        lines.append("")

    m_types = ", ".join(f'{{"{c}", {m_type_token(dt)}}}' for c, dt, _, _ in columns)
    m_col_cnt = len(columns)
    lines.extend(
        [
            f"\tpartition {name} = m",
            "\t\tmode: import",
            "\t\tsource =",
            "\t\t\t\tlet",
            f'\t\t\t\t    Source = Csv.Document(File.Contents(ExportFolderPath & "\\{csv_filename}"), [Delimiter=",", Columns={m_col_cnt}, Encoding=65001, QuoteStyle=QuoteStyle.Csv]),',
            "\t\t\t\t    Promoted = Table.PromoteHeaders(Source, [PromoteAllScalars=true]),",
            f"\t\t\t\t    Typed = Table.TransformColumnTypes(Promoted, {{{m_types}}})",
            "\t\t\t\tin",
            "\t\t\t\t    Typed",
            "",
        ]
    )
    (tables_dir / f"{name}.tmdl").write_text("\n".join(lines), encoding="utf-8")


def write_semantic_model(sm_dir: pathlib.Path, export_folder_path: str) -> None:
    def_dir = sm_dir / "definition"
    tables_dir = def_dir / "tables"
    tables_dir.mkdir(parents=True, exist_ok=True)

    (sm_dir / ".platform").write_text(
        json.dumps(
            {
                "$schema": "https://developer.microsoft.com/json-schemas/fabric/gitIntegration/platformProperties/2.0.0/schema.json",
                "metadata": {"type": "SemanticModel", "displayName": PBIP_NAME},
                "config": {"version": "2.0", "logicalId": str(uuid.uuid5(uuid.NAMESPACE_DNS, f"{PBIP_NAME}.SemanticModel"))},
            },
            indent=2,
        ),
        encoding="utf-8",
    )

    (sm_dir / "definition.pbism").write_text(
        json.dumps(
            {
                "$schema": "https://developer.microsoft.com/json-schemas/fabric/item/semanticModel/definitionProperties/1.0.0/schema.json",
                "version": "4.2",
                "settings": {},
            },
            indent=2,
        ),
        encoding="utf-8",
    )

    (def_dir / "database.tmdl").write_text("database\n\tcompatibilityLevel: 1567\n", encoding="utf-8")

    safe_path = export_folder_path.replace('"', '""')
    (def_dir / "expressions.tmdl").write_text(
        f'expression ExportFolderPath = "{safe_path}" meta [IsParameterQuery=true, Type="Text", IsParameterQueryRequired=true]\n',
        encoding="utf-8",
    )

    table_names = [
        "_Measures",
        "dim_date",
        "dim_region",
        "dim_product",
        "dim_customer",
        "fact_sales",
        "fact_churn_predictions",
        "fact_sales_forecasts",
        "fact_customer_segments",
        "fact_anomalies",
        "fact_ml_models",
    ]
    model_lines = [
        "model Model",
        "\tculture: en-US",
        "\tdefaultPowerBIDataSourceVersion: powerBI_V3",
        "\tsourceQueryCulture: en-US",
        "\tdataAccessOptions",
        "\t\tlegacyRedirects",
        "\t\treturnErrorValuesAsNull",
        "",
    ] + [f"ref table {t}" for t in table_names]
    (def_dir / "model.tmdl").write_text("\n".join(model_lines) + "\n", encoding="utf-8")

    # Star-Schema Relationships (exact 1:* single-direction paths; dim_customer->dim_region inactive)
    rels = [
        ("fact_sales", "date_key", "dim_date", "date_key", True),
        ("fact_sales", "region_key", "dim_region", "region_key", True),
        ("fact_sales", "product_key", "dim_product", "product_key", True),
        ("fact_sales", "customer_key", "dim_customer", "customer_key", True),
        ("fact_churn_predictions", "customer_id", "dim_customer", "customer_id", True),
        ("fact_customer_segments", "customer_id", "dim_customer", "customer_id", True),
        ("fact_anomalies", "customer_id", "dim_customer", "customer_id", True),
        ("dim_customer", "region_key", "dim_region", "region_key", False),
    ]
    rel_lines: List[str] = []
    for f_tbl, f_col, t_tbl, t_col, active in rels:
        rid = stable_id(f"{f_tbl}.{f_col}->{t_tbl}.{t_col}", 32)
        rid_fmt = f"{rid[:8]}-{rid[8:12]}-{rid[12:16]}-{rid[16:20]}-{rid[20:32]}"
        rel_lines.append(f"relationship {rid_fmt}")
        rel_lines.append(f"\tfromColumn: {f_tbl}.{f_col}")
        rel_lines.append(f"\ttoColumn: {t_tbl}.{t_col}")
        if not active:
            rel_lines.append("\tisActive: false")
        rel_lines.append("")
    (def_dir / "relationships.tmdl").write_text("\n".join(rel_lines), encoding="utf-8")

    # Dimensions & Facts TMDL (dim_date marked as Date Table via dataCategory: Time + isKey on full_date)
    write_tmdl_table(
        tables_dir,
        "dim_date",
        [
            ("date_key", "int64", "0", "summarizeBy: none"),
            ("full_date", "dateTime", "yyyy-MM-dd", "isKey\nsummarizeBy: none"),
            ("year", "int64", "0", "summarizeBy: none"),
            ("quarter", "int64", "0", "summarizeBy: none"),
            ("month", "int64", "0", "summarizeBy: none"),
            ("month_name", "string", None, "summarizeBy: none"),
            ("week_of_year", "int64", "0", "summarizeBy: none"),
            ("day_of_month", "int64", "0", "summarizeBy: none"),
            ("day_of_week", "int64", "0", "summarizeBy: none"),
            ("day_name", "string", None, "summarizeBy: none"),
            ("is_weekend", "boolean", None, "summarizeBy: none"),
            ("is_month_end", "boolean", None, "summarizeBy: none"),
        ],
        "dim_date.csv",
        extra_block=(
            "\tcolumn YearMonthSort = dim_date[year] * 100 + dim_date[month]\n"
            "\t\tdataType: int64\n\t\tisHidden\n\t\tsummarizeBy: none\n\n"
            "\tcolumn YearQuarterSort = dim_date[year] * 10 + dim_date[quarter]\n"
            "\t\tdataType: int64\n\t\tisHidden\n\t\tsummarizeBy: none\n\n"
            '\tcolumn YearQuarter = "Q" & dim_date[quarter] & "-" & dim_date[year]\n'
            "\t\tdataType: string\n\t\tsortByColumn: YearQuarterSort\n\t\tsummarizeBy: none\n\n"
            '\tcolumn YearMonth = FORMAT(dim_date[full_date], "yyyy-MM")\n'
            "\t\tdataType: string\n\t\tsortByColumn: YearMonthSort\n\t\tsummarizeBy: none\n\n"
            '\tcolumn MonthShort = LEFT(dim_date[month_name], 3) & " " & RIGHT(FORMAT(dim_date[year], "0000"), 2)\n'
            "\t\tdataType: string\n\t\tsortByColumn: YearMonthSort\n\t\tsummarizeBy: none"
        ),
        data_category="Time",
    )

    write_tmdl_table(
        tables_dir,
        "dim_region",
        [
            ("region_key", "int64", "0", "isKey\nsummarizeBy: none"),
            ("region_name", "string", None, "summarizeBy: none"),
            ("market_tier", "string", None, "summarizeBy: none"),
        ],
        "dim_region.csv",
    )

    write_tmdl_table(
        tables_dir,
        "dim_product",
        [
            ("product_key", "int64", "0", "isKey\nsummarizeBy: none"),
            ("product_id", "string", None, "summarizeBy: none"),
            ("product_name", "string", None, "summarizeBy: none"),
            ("category", "string", None, "summarizeBy: none"),
            ("standard_unit_price", "double", "$#,##0.00", None),
            ("standard_unit_cost", "double", "$#,##0.00", None),
        ],
        "dim_product.csv",
    )

    write_tmdl_table(
        tables_dir,
        "dim_customer",
        [
            ("customer_key", "int64", "0", "isKey\nsummarizeBy: none"),
            ("customer_id", "string", None, "summarizeBy: none"),
            ("region_key", "int64", "0", "summarizeBy: none"),
            ("plan_tier", "string", None, "summarizeBy: none"),
            ("contract_type", "string", None, "summarizeBy: none"),
            ("rfm_segment", "string", None, "summarizeBy: none"),
            ("churn_risk_tier", "string", None, "summarizeBy: none"),
            ("is_synthetic", "boolean", None, "summarizeBy: none"),
        ],
        "dim_customer.csv",
    )

    write_tmdl_table(
        tables_dir,
        "fact_sales",
        [
            ("sales_key", "int64", "0", "isKey\nsummarizeBy: none"),
            ("dataset_id", "int64", "0", "summarizeBy: none"),
            ("order_id", "string", None, "summarizeBy: none"),
            ("date_key", "int64", "0", "summarizeBy: none"),
            ("customer_key", "int64", "0", "summarizeBy: none"),
            ("product_key", "int64", "0", "summarizeBy: none"),
            ("region_key", "int64", "0", "summarizeBy: none"),
            ("quantity", "int64", "#,##0", None),
            ("unit_price", "double", "$#,##0.00", None),
            ("discount_pct", "double", "0.00", None),
            ("revenue", "double", "$#,##0.00", None),
            ("cost", "double", "$#,##0.00", None),
            ("profit", "double", "$#,##0.00", None),
            ("payment_method", "string", None, "summarizeBy: none"),
            ("is_outlier", "boolean", None, "summarizeBy: none"),
            ("is_synthetic", "boolean", None, "summarizeBy: none"),
        ],
        "fact_sales.csv",
        extra_block=(
            '\tcolumn NetMarginTier = IF(DIVIDE(fact_sales[profit], fact_sales[revenue], 0) >= 0.45, "High Margin", IF(DIVIDE(fact_sales[profit], fact_sales[revenue], 0) >= 0.25, "Standard", "Low Margin"))\n'
            "\t\tdataType: string\n\t\tsummarizeBy: none"
        ),
    )

    write_tmdl_table(
        tables_dir,
        "fact_churn_predictions",
        [
            ("customer_id", "string", None, "summarizeBy: none"),
            ("region", "string", None, "summarizeBy: none"),
            ("plan_tier", "string", None, "summarizeBy: none"),
            ("contract_type", "string", None, "summarizeBy: none"),
            ("payment_method", "string", None, "summarizeBy: none"),
            ("tenure_months", "int64", "#,##0", None),
            ("monthly_charges", "double", "$#,##0.00", None),
            ("total_charges", "double", "$#,##0.00", None),
            ("support_tickets", "int64", "#,##0", None),
            ("predicted_churn_prob", "double", "0.00%", None),
            ("risk_tier", "string", None, "summarizeBy: none"),
            ("is_synthetic", "boolean", None, "summarizeBy: none"),
        ],
        "fact_churn_predictions.csv",
        extra_block=(
            '\tcolumn RiskActionPriority = SWITCH(fact_churn_predictions[risk_tier], "High", "Immediate Executive Outreach", "Medium", "Proactive Engagement Playbook", "Low", "Standard Nurture", "Unscored")\n'
            "\t\tdataType: string\n\t\tsummarizeBy: none"
        ),
    )

    write_tmdl_table(
        tables_dir,
        "fact_sales_forecasts",
        [
            ("date", "dateTime", "yyyy-MM-dd", "summarizeBy: none"),
            ("predicted_revenue", "double", "$#,##0.00", None),
            ("lower_bound", "double", "$#,##0.00", None),
            ("upper_bound", "double", "$#,##0.00", None),
        ],
        "fact_sales_forecasts.csv",
    )

    write_tmdl_table(
        tables_dir,
        "fact_customer_segments",
        [
            ("customer_id", "string", None, "summarizeBy: none"),
            ("recency_days", "int64", "#,##0", None),
            ("frequency", "int64", "#,##0", None),
            ("monetary", "double", "$#,##0.00", None),
            ("primary_region", "string", None, "summarizeBy: none"),
            ("cluster_id", "int64", "0", "summarizeBy: none"),
            ("segment_name", "string", None, "summarizeBy: none"),
        ],
        "fact_customer_segments.csv",
    )

    write_tmdl_table(
        tables_dir,
        "fact_anomalies",
        [
            ("transaction_id", "string", None, "summarizeBy: none"),
            ("timestamp", "string", None, "summarizeBy: none"),
            ("customer_id", "string", None, "summarizeBy: none"),
            ("category", "string", None, "summarizeBy: none"),
            ("region", "string", None, "summarizeBy: none"),
            ("amount", "double", "$#,##0.00", None),
            ("quantity", "int64", "#,##0", None),
            ("anomaly_score", "double", "0.0000", None),
            ("is_anomaly", "boolean", None, "summarizeBy: none"),
            ("is_synthetic", "boolean", None, "summarizeBy: none"),
        ],
        "fact_anomalies.csv",
        extra_block=(
            '\tcolumn AnomalyStatusLabel = IF(fact_anomalies[is_anomaly] = TRUE(), "Flagged Anomaly", "Normal")\n'
            "\t\tdataType: string\n\t\tsummarizeBy: none"
        ),
    )

    write_tmdl_table(
        tables_dir,
        "fact_ml_models",
        [
            ("run_id", "int64", "0", "summarizeBy: none"),
            ("task_type", "string", None, "summarizeBy: none"),
            ("algorithm", "string", None, "summarizeBy: none"),
            ("model_version", "string", None, "summarizeBy: none"),
            ("dataset_version", "string", None, "summarizeBy: none"),
            ("is_champion", "boolean", None, "summarizeBy: none"),
            ("primary_metric_name", "string", None, "summarizeBy: none"),
            ("primary_metric_value", "double", "0.0000", None),
            ("mlflow_run_id", "string", None, "summarizeBy: none"),
            ("completed_at", "string", None, "summarizeBy: none"),
            ("prediction_timestamp", "string", None, "summarizeBy: none"),
        ],
        "fact_ml_models.csv",
        extra_block=(
            '\tcolumn DatasetScope = "[SYNTHETIC DEMO]"\n'
            "\t\tdataType: string\n\t\tsummarizeBy: none"
        ),
    )

    # _Measures Table with complete enterprise DAX catalog & missing-value guards
    measures: List[Tuple[str, str, Optional[str]]] = [
        ("Total Revenue", "COALESCE(SUM(fact_sales[revenue]), 0)", "$#,##0.00"),
        ("Total Profit", "COALESCE(SUM(fact_sales[profit]), 0)", "$#,##0.00"),
        ("Total Cost", "COALESCE(SUM(fact_sales[cost]), 0)", "$#,##0.00"),
        ("Profit Margin", "DIVIDE([Total Profit], [Total Revenue], 0)", "0.00%"),
        ("Total Orders", "COALESCE(DISTINCTCOUNT(fact_sales[order_id]), 0)", "#,##0"),
        ("Total Customers", "COALESCE(DISTINCTCOUNT(fact_sales[customer_key]), 0)", "#,##0"),
        ("Active Customers", "COALESCE(DISTINCTCOUNT(fact_sales[customer_key]), 0)", "#,##0"),
        ("Registered Customers", "COALESCE(COUNTROWS(dim_customer), 0)", "#,##0"),
        ("Average Order Value", "DIVIDE([Total Revenue], [Total Orders], 0)", "$#,##0.00"),
        ("Total Units Sold", "COALESCE(SUM(fact_sales[quantity]), 0)", "#,##0"),
        ("Average Discount %", "COALESCE(AVERAGE(fact_sales[discount_pct]) / 100, 0)", "0.00%"),
        ("Monthly Revenue", "VAR MTD = DATESMTD(dim_date[full_date]) RETURN CALCULATE(SUM(fact_sales[revenue]), REMOVEFILTERS(dim_date), MTD)", "$#,##0.00"),
        ("Previous Month Revenue", "VAR PrevM = DATEADD(dim_date[full_date], -1, MONTH) RETURN CALCULATE(SUM(fact_sales[revenue]), REMOVEFILTERS(dim_date), PrevM)", "$#,##0.00"),
        ("Revenue Growth", "VAR CurrRev = SUM(fact_sales[revenue]) VAR PrevRev = [Previous Month Revenue] RETURN IF(ISBLANK(PrevRev) || PrevRev = 0, BLANK(), DIVIDE(CurrRev - PrevRev, PrevRev))", "+0.00%;-0.00%;0.00%"),
        (
            "Reporting Cutoff Date",
            "CALCULATE(MAX(dim_date[full_date]), CROSSFILTER(fact_sales[date_key], dim_date[date_key], Both), ALLSELECTED(fact_sales))",
            "yyyy-MM-dd",
        ),
        (
            "Latest Completed Month Revenue",
            "VAR CutoffDt = [Reporting Cutoff Date] VAR CompEnd = IF(CutoffDt = EOMONTH(CutoffDt, 0), CutoffDt, EOMONTH(CutoffDt, -1)) VAR MaxFullYM = YEAR(CompEnd) * 100 + MONTH(CompEnd) RETURN IF(ISBLANK(MaxFullYM), BLANK(), CALCULATE(SUM(fact_sales[revenue]), KEEPFILTERS(dim_date[YearMonthSort] = MaxFullYM)))",
            "$#,##0.00",
        ),
        (
            "Prior Completed Month Revenue",
            "VAR CutoffDt = [Reporting Cutoff Date] VAR CompEnd = IF(CutoffDt = EOMONTH(CutoffDt, 0), CutoffDt, EOMONTH(CutoffDt, -1)) VAR MaxFullYM = YEAR(CompEnd) * 100 + MONTH(CompEnd) VAR PrevCalYM = IF(ISBLANK(MaxFullYM), BLANK(), IF(MOD(MaxFullYM, 100) = 1, MaxFullYM - 89, MaxFullYM - 1)) VAR MinDt = CALCULATE(MIN(dim_date[full_date]), CROSSFILTER(fact_sales[date_key], dim_date[date_key], Both), REMOVEFILTERS(dim_date)) VAR FirstFullYM = IF(DAY(MinDt) = 1, YEAR(MinDt) * 100 + MONTH(MinDt), YEAR(EOMONTH(MinDt, 1)) * 100 + MONTH(EOMONTH(MinDt, 1))) VAR PrevRev = CALCULATE(SUM(fact_sales[revenue]), REMOVEFILTERS(dim_date), dim_date[YearMonthSort] = PrevCalYM) RETURN IF(ISBLANK(PrevCalYM) || PrevCalYM < FirstFullYM || ISBLANK(PrevRev) || PrevRev <= 0, BLANK(), PrevRev)",
            "$#,##0.00",
        ),
        (
            "Completed MoM Growth",
            "VAR CurrM = [Latest Completed Month Revenue] VAR PrevM = [Prior Completed Month Revenue] RETURN IF(ISBLANK(CurrM) || ISBLANK(PrevM) || PrevM <= 0, BLANK(), DIVIDE(CurrM - PrevM, PrevM))",
            "+0.00%;-0.00%;0.00%",
        ),
        ("MoM Revenue Growth", "[Completed MoM Growth]", "+0.00%;-0.00%;0.00%"),
        (
            "Partial Month Revenue (MTD)",
            "VAR CutoffDt = [Reporting Cutoff Date] VAR CutoffYM = YEAR(CutoffDt) * 100 + MONTH(CutoffDt) RETURN IF(ISBLANK(CutoffDt) || CutoffDt = EOMONTH(CutoffDt, 0), BLANK(), CALCULATE(SUM(fact_sales[revenue]), KEEPFILTERS(dim_date[YearMonthSort] = CutoffYM)))",
            "$#,##0.00",
        ),
        (
            "Partial Month vs Completed",
            "VAR PartRev = [Partial Month Revenue (MTD)] VAR CompRev = [Latest Completed Month Revenue] RETURN IF(ISBLANK(PartRev) || ISBLANK(CompRev) || CompRev <= 0, BLANK(), DIVIDE(PartRev - CompRev, CompRev))",
            "+0.00%;-0.00%;0.00%",
        ),
        ("Prior Year Revenue", "VAR PrevY = SAMEPERIODLASTYEAR(dim_date[full_date]) RETURN CALCULATE(SUM(fact_sales[revenue]), REMOVEFILTERS(dim_date), PrevY)", "$#,##0.00"),
        (
            "Year-over-Year Growth",
            "VAR CurrRev = SUM(fact_sales[revenue]) VAR PYRev = [Prior Year Revenue] RETURN IF(ISBLANK(PYRev) || PYRev <= 0, BLANK(), DIVIDE(CurrRev - PYRev, PYRev))",
            "+0.00%;-0.00%;0.00%",
        ),
        (
            "Prior Year Latest Month Rev",
            "VAR CutoffDt = [Reporting Cutoff Date] VAR CompEnd = IF(CutoffDt = EOMONTH(CutoffDt, 0), CutoffDt, EOMONTH(CutoffDt, -1)) VAR MaxFullYM = YEAR(CompEnd) * 100 + MONTH(CompEnd) VAR PriorYM = IF(ISBLANK(MaxFullYM), BLANK(), MaxFullYM - 100) VAR MinDt = CALCULATE(MIN(dim_date[full_date]), CROSSFILTER(fact_sales[date_key], dim_date[date_key], Both), REMOVEFILTERS(dim_date)) VAR FirstFullYM = IF(DAY(MinDt) = 1, YEAR(MinDt) * 100 + MONTH(MinDt), YEAR(EOMONTH(MinDt, 1)) * 100 + MONTH(EOMONTH(MinDt, 1))) VAR PriorRev = CALCULATE(SUM(fact_sales[revenue]), REMOVEFILTERS(dim_date), dim_date[YearMonthSort] = PriorYM) RETURN IF(ISFILTERED(dim_date[YearMonth]) || ISFILTERED(dim_date[MonthShort]) || ISFILTERED(dim_date[quarter]), [Prior Year Revenue], IF(ISBLANK(PriorYM) || PriorYM < FirstFullYM || ISBLANK(PriorRev) || PriorRev <= 0, BLANK(), PriorRev))",
            "$#,##0.00",
        ),
        (
            "Comparable YoY Growth",
            "VAR CurrRev = IF(ISFILTERED(dim_date[YearMonth]) || ISFILTERED(dim_date[MonthShort]) || ISFILTERED(dim_date[quarter]), SUM(fact_sales[revenue]), [Latest Completed Month Revenue]) VAR PrevYRev = [Prior Year Latest Month Rev] RETURN IF(ISBLANK(CurrRev) || ISBLANK(PrevYRev) || PrevYRev <= 0, BLANK(), DIVIDE(CurrRev - PrevYRev, PrevYRev))",
            "+0.00%;-0.00%;0.00%",
        ),
        ("YoY Revenue Growth", "[Comparable YoY Growth]", "+0.00%;-0.00%;0.00%"),
        (
            "Cumulative Revenue",
            "CALCULATE([Total Revenue], FILTER(ALLSELECTED(dim_date[full_date]), dim_date[full_date] <= MAX(dim_date[full_date])))",
            "$#,##0.00",
        ),
        (
            "Product Revenue Rank",
            "RANKX(ALLSELECTED(dim_product), [Total Revenue], , DESC, Dense)",
            "0",
        ),
        ("Customer Churn Rate", "COALESCE(AVERAGE(fact_churn_predictions[predicted_churn_prob]), 0)", "0.00%"),
        ("Customer Retention Rate", "1 - [Customer Churn Rate]", "0.00%"),
        (
            "High Risk Customers",
            'COALESCE(CALCULATE(COUNTROWS(fact_churn_predictions), KEEPFILTERS(fact_churn_predictions[risk_tier] = "High")), 0)',
            "#,##0",
        ),
        ("High-Risk Accounts", "[High Risk Customers]", "#,##0"),
        (
            "Monthly Revenue at Churn Risk",
            'COALESCE(CALCULATE(SUM(fact_churn_predictions[monthly_charges]), KEEPFILTERS(fact_churn_predictions[risk_tier] = "High")), 0)',
            "$#,##0.00",
        ),
        ("MRR at Churn Risk", "[Monthly Revenue at Churn Risk]", "$#,##0.00"),
        (
            "Repeat Customer Rate",
            "VAR Multi = COUNTROWS(FILTER(VALUES(fact_sales[customer_key]), CALCULATE(DISTINCTCOUNT(fact_sales[order_id])) > 1)) RETURN DIVIDE(Multi, [Total Customers], 0)",
            "0.00%",
        ),
        ("Repeat Buyer Rate", "[Repeat Customer Rate]", "0.00%"),
        (
            "Repeat Rate (All Registered)",
            "VAR Multi = COUNTROWS(FILTER(VALUES(fact_sales[customer_key]), CALCULATE(DISTINCTCOUNT(fact_sales[order_id])) > 1)) RETURN DIVIDE(Multi, [Registered Customers], 0)",
            "0.00%",
        ),
        ("Avg Churn Tenure (Mo)", "COALESCE(AVERAGE(fact_churn_predictions[tenure_months]), 0)", "0.0"),
        ("Avg Monthly Charge", "COALESCE(AVERAGE(fact_churn_predictions[monthly_charges]), 0)", "$#,##0.00"),
        ("Segmented Customers", "COALESCE(COUNTROWS(fact_customer_segments), 0)", "#,##0"),
        ("Avg RFM Recency (Days)", "COALESCE(AVERAGE(fact_customer_segments[recency_days]), 0)", "0.0"),
        ("Avg RFM Frequency", "COALESCE(AVERAGE(fact_customer_segments[frequency]), 0)", "0.0"),
        ("Total RFM Monetary", "COALESCE(SUM(fact_customer_segments[monetary]), 0)", "$#,##0.00"),
        ("Tenure (Mo)", "AVERAGE(fact_churn_predictions[tenure_months])", "0"),
        ("Monthly Subscription", "SUM(fact_churn_predictions[monthly_charges])", "$#,##0.00"),
        ("Support Tickets", "SUM(fact_churn_predictions[support_tickets])", "0"),
        ("Churn Prob", "AVERAGE(fact_churn_predictions[predicted_churn_prob])", "0.00%"),
        ("Forecasted 30d Revenue", "COALESCE(SUM(fact_sales_forecasts[predicted_revenue]), 0)", "$#,##0.00"),
        ("Forecast Revenue", "SUM(fact_sales_forecasts[predicted_revenue])", "$#,##0.00"),
        ("Forecast Upper Bound", "SUM(fact_sales_forecasts[upper_bound])", "$#,##0.00"),
        ("Forecast Lower Bound", "SUM(fact_sales_forecasts[lower_bound])", "$#,##0.00"),
        ("Forecasted Daily Avg", "COALESCE(AVERAGE(fact_sales_forecasts[predicted_revenue]), 0)", "$#,##0.00"),
        ("Flagged Anomaly Count", "COALESCE(CALCULATE(COUNTROWS(fact_anomalies), KEEPFILTERS(fact_anomalies[is_anomaly] = TRUE())), 0)", "#,##0"),
        ("Flagged Anomalies", "[Flagged Anomaly Count]", "#,##0"),
        ("Total Telemetry Tx", "COALESCE(COUNTROWS(fact_anomalies), 0)", "#,##0"),
        ("Anomaly Detection Rate", "DIVIDE([Flagged Anomaly Count], [Total Telemetry Tx], 0)", "0.00%"),
        ("Anomaly Amount", "SUM(fact_anomalies[amount])", "$#,##0.00"),
        ("Anomaly Score", "MAX(fact_anomalies[anomaly_score])", "0.0000"),
        (
            "Active Champion Models",
            "COALESCE(CALCULATE(COUNTROWS(fact_ml_models), KEEPFILTERS(fact_ml_models[is_champion] = TRUE())), 0)",
            "0",
        ),
        ("Bench Score", "MAX(fact_ml_models[primary_metric_value])", "0.0000"),
        ("Latest Prediction Run", "COALESCE(LEFT(MAX(fact_ml_models[prediction_timestamp]), 16), \"N/A\")", None),
        (
            "Top Region Label",
            'VAR TopTbl = TOPN(1, SUMMARIZE(dim_region, dim_region[region_name], "Rev", [Total Revenue]), [Rev], DESC) RETURN COALESCE(MAXX(TopTbl, dim_region[region_name]), "N/A")',
            None,
        ),
        (
            "Data Provenance",
            'IF(CALCULATE(COUNTROWS(fact_sales), fact_sales[is_synthetic] = TRUE()) > 0, "[SYNTHETIC DEMO]", "Public / Uploaded")',
            None,
        ),
    ]

    mlines = ["table _Measures", ""]
    for m_name, expr, fmt in measures:
        mlines.append(f"\tmeasure '{m_name}' = {expr}")
        if fmt:
            mlines.append(f"\t\tformatString: {fmt}")
        mlines.append("")
    mlines.extend(
        [
            "\tcolumn _MetricGroup",
            "\t\tdataType: string",
            "\t\tisHidden",
            "\t\tsummarizeBy: none",
            "\t\tsourceColumn: _MetricGroup",
            "",
            "\tpartition _Measures = m",
            "\t\tmode: import",
            "\t\tsource =",
            '\t\t\t\t#table({"_MetricGroup"}, {{"PredictIQ Enterprise KPIs"}})',
            "",
        ]
    )
    (tables_dir / "_Measures.tmdl").write_text("\n".join(mlines), encoding="utf-8")


# --- PBIR-Legacy Report Visual Builders (1920x1080 Design System) ---

def vc_wrap(x: float, y: float, w: float, h: float, z: int, config: Dict[str, Any], filters: Optional[List[Any]] = None) -> Dict[str, Any]:
    return {
        "config": json.dumps(config),
        "filters": json.dumps(filters or []),
        "height": float(h),
        "width": float(w),
        "x": float(x),
        "y": float(y),
        "z": int(z),
    }


def make_shape(uid: str, x: float, y: float, w: float, h: float, z: int, fill_hex: str, border_hex: Optional[str] = None, radius: int = 0) -> Dict[str, Any]:
    cfg = {
        "name": uid,
        "layouts": [{"id": 0, "position": {"x": x, "y": y, "z": z, "width": w, "height": h, "tabOrder": z}}],
        "singleVisual": {
            "visualType": "shape",
            "drillFilterOtherVisuals": True,
            "objects": {
                "shape": [{"properties": {"tileShape": lit("rectangle"), "roundEdge": lit(radius)}}],
                "fill": [{"properties": {"fillColor": solid_color(fill_hex), "transparency": lit(0)}, "selector": {"id": "default"}}],
                "outline": [
                    {
                        "properties": {
                            "show": lit(border_hex is not None),
                            "lineColor": solid_color(border_hex or fill_hex),
                            "weight": lit(1),
                        },
                        "selector": {"id": "default"},
                    }
                ],
                "rotation": [{"properties": {"angle": lit(0)}}],
            },
            "vcObjects": {
                "background": [{"properties": {"show": lit(False)}}],
                "border": [{"properties": {"show": lit(False)}}],
                "title": [{"properties": {"show": lit(False)}}],
                "visualHeader": [{"properties": {"show": lit(False)}}],
            },
        },
    }
    return vc_wrap(x, y, w, h, z, cfg)


def make_textbox_rich(
    uid: str,
    x: float,
    y: float,
    w: float,
    h: float,
    z: int,
    paragraphs_runs: List[List[Tuple[str, str, str, bool]]],
    bg_hex: Optional[str] = None,
) -> Dict[str, Any]:
    paragraphs = [
        {
            "textRuns": [
                {
                    "value": txt,
                    "textStyle": {
                        "fontFamily": "Segoe UI",
                        "fontSize": f"{pt}pt",
                        "color": clr,
                        **({"fontWeight": "bold"} if bold else {}),
                    },
                }
                for txt, clr, pt, bold in line_runs
            ]
        }
        for line_runs in paragraphs_runs
    ]
    cfg = {
        "name": uid,
        "layouts": [{"id": 0, "position": {"x": x, "y": y, "z": z, "width": w, "height": h, "tabOrder": z}}],
        "singleVisual": {
            "visualType": "textbox",
            "drillFilterOtherVisuals": True,
            "objects": {"general": [{"properties": {"paragraphs": paragraphs}}]},
            "vcObjects": {
                "background": [
                    {
                        "properties": {
                            "show": lit(bg_hex is not None),
                            **({"color": solid_color(bg_hex)} if bg_hex else {}),
                        }
                    }
                ],
                "border": [{"properties": {"show": lit(False)}}],
                "title": [{"properties": {"show": lit(False)}}],
                "visualHeader": [{"properties": {"show": lit(False)}}],
            },
        },
    }
    return vc_wrap(x, y, w, h, z, cfg)


def make_textbox(
    uid: str,
    x: float,
    y: float,
    w: float,
    h: float,
    z: int,
    runs: List[Tuple[str, str, str, bool]],
    bg_hex: Optional[str] = None,
) -> Dict[str, Any]:
    return make_textbox_rich(uid, x, y, w, h, z, [[r] for r in runs], bg_hex=bg_hex)


def make_action_button(
    uid: str,
    x: float,
    y: float,
    w: float,
    h: float,
    z: int,
    label: str,
    fill_hex: str,
    text_hex: str,
    link_cfg: Dict[str, Any],
    border_hex: Optional[str] = None,
    font_size: int = 10,
) -> Dict[str, Any]:
    cfg = {
        "name": uid,
        "layouts": [{"id": 0, "position": {"x": x, "y": y, "z": z, "width": w, "height": h, "tabOrder": z}}],
        "singleVisual": {
            "visualType": "actionButton",
            "drillFilterOtherVisuals": True,
            "objects": {
                "icon": [
                    {"properties": {"show": lit(False)}},
                    {"properties": {"shapeType": lit("blank"), "lineColor": solid_color(fill_hex), "weight": lit(0), "transparency": lit(100)}, "selector": {"id": "default"}},
                ],
                "outline": [
                    {
                        "properties": {
                            "show": lit(border_hex is not None),
                            **({"lineColor": solid_color(border_hex), "weight": lit(1)} if border_hex else {}),
                        },
                        "selector": {"id": "default"},
                    }
                ],
                "fill": [
                    {
                        "properties": {"show": lit(bool(label)), "fillColor": solid_color(fill_hex), "transparency": lit(0 if label else 100)},
                        "selector": {"id": "default"},
                    }
                ],
                "text": [
                    {
                        "properties": {
                            "show": lit(bool(label)),
                            "text": lit(label),
                            "fontColor": solid_color(text_hex),
                            "fontFamily": lit("Segoe UI"),
                            "fontSize": lit(font_size),
                            "horizontalAlignment": lit("left" if w > 150 else "center"),
                            "verticalAlignment": lit("middle"),
                        },
                        "selector": {"id": "default"},
                    }
                ],
            },
            "vcObjects": {
                "background": [{"properties": {"show": lit(False)}}],
                "border": [{"properties": {"show": lit(False)}}],
                "title": [{"properties": {"show": lit(False)}}],
                "visualHeader": [{"properties": {"show": lit(False)}}],
                "visualLink": [{"properties": {"show": lit(True), **link_cfg}}],
            },
        },
    }
    return vc_wrap(x, y, w, h, z, cfg)


def make_kpi_card(
    uid: str,
    x: float,
    y: float,
    w: float,
    h: float,
    z: int,
    title: str,
    entity: str,
    measure: str,
    accent_hex: str = BLUE,
    font_size: int = 20,
) -> List[Dict[str, Any]]:
    # Top accent bar + real live Power BI card visual
    cfg = {
        "name": uid,
        "layouts": [{"id": 0, "position": {"x": x, "y": y, "z": z, "width": w, "height": h, "tabOrder": z}}],
        "singleVisual": {
            "visualType": "card",
            "projections": {"Values": [{"queryRef": f"{entity}.{measure}"}]},
            "prototypeQuery": {
                "Version": 2,
                "From": [{"Name": "m", "Entity": entity, "Type": 0}],
                "Select": [meas_select("m", entity, measure, title)],
            },
            "columnProperties": {f"{entity}.{measure}": {"displayName": title}},
            "drillFilterOtherVisuals": True,
            "objects": {
                "labels": [{"properties": {"color": solid_color(NAVY), "fontSize": lit(font_size), "fontFamily": lit("Segoe UI")}}],
                "categoryLabels": [{"properties": {"show": lit(True), "color": solid_color(TEXT_SECONDARY), "fontSize": lit(9)}}],
            },
            "vcObjects": {
                "background": [{"properties": {"show": lit(True), "color": solid_color(BG_CARD), "transparency": lit(0)}}],
                "border": [{"properties": {"show": lit(True), "color": solid_color(BORDER_SUBTLE), "radius": lit(10), "width": lit(1)}}],
                "title": [{"properties": {"show": lit(False)}}],
                "visualHeader": [{"properties": {"show": lit(False)}}],
            },
        },
    }
    bar = make_shape(f"{uid}_bar", x + 10, y + 2, w - 20, 4, z + 50, accent_hex, radius=2)
    return [vc_wrap(x, y, w, h, z, cfg), bar]


def make_slicer(
    uid: str,
    x: float,
    y: float,
    w: float,
    h: float,
    z: int,
    header_title: str,
    entity: str,
    col: str,
    mode: str = "Dropdown",
) -> Dict[str, Any]:
    cfg = {
        "name": uid,
        "layouts": [{"id": 0, "position": {"x": x, "y": y, "z": z, "width": w, "height": h, "tabOrder": z}}],
        "singleVisual": {
            "visualType": "slicer",
            "projections": {"Values": [{"queryRef": f"{entity}.{col}", "active": True}]},
            "prototypeQuery": {
                "Version": 2,
                "From": [{"Name": "s", "Entity": entity, "Type": 0}],
                "Select": [col_select("s", entity, col)],
            },
            "drillFilterOtherVisuals": True,
            "objects": {
                "data": [{"properties": {"mode": lit(mode)}}],
                "header": [{"properties": {"show": lit(True), "text": lit(header_title), "fontColor": solid_color(TEXT_SECONDARY), "fontSize": lit(8)}}],
                "selection": [{"properties": {"selectAllCheckboxEnabled": lit(False), "singleSelect": lit(False)}}],
            },
            "vcObjects": {
                "background": [{"properties": {"show": lit(True), "color": solid_color(BG_CARD), "transparency": lit(0)}}],
                "border": [{"properties": {"show": lit(True), "color": solid_color(BORDER_SUBTLE), "radius": lit(8), "width": lit(1)}}],
                "title": [{"properties": {"show": lit(False)}}],
                "visualHeader": [{"properties": {"show": lit(False)}}],
            },
        },
    }
    return vc_wrap(x, y, w, h, z, cfg)


def make_chart(
    uid: str,
    visual_type: str,
    x: float,
    y: float,
    w: float,
    h: float,
    z: int,
    title: str,
    from_aliases: List[Tuple[str, str]],
    projections: Dict[str, List[Dict[str, Any]]],
    select_items: List[Dict[str, Any]],
    order_by: Optional[List[Dict[str, Any]]] = None,
    filters: Optional[List[Any]] = None,
    extra_objects: Optional[Dict[str, Any]] = None,
    use_tooltip: bool = False,
    column_properties: Optional[Dict[str, Dict[str, str]]] = None,
) -> Dict[str, Any]:
    proto: Dict[str, Any] = {
        "Version": 2,
        "From": [{"Name": alias, "Entity": ent, "Type": 0} for alias, ent in from_aliases],
        "Select": select_items,
    }
    if order_by:
        proto["OrderBy"] = order_by

    vc_objs: Dict[str, Any] = {
        "background": [{"properties": {"show": lit(True), "color": solid_color(BG_CARD), "transparency": lit(0)}}],
        "border": [{"properties": {"show": lit(True), "color": solid_color(BORDER_SUBTLE), "radius": lit(10), "width": lit(1)}}],
        "title": [{"properties": {"show": lit(True), "text": lit(title), "fontColor": solid_color(NAVY), "fontSize": lit(11), "fontFamily": lit("Segoe UI")}}],
        "visualHeader": [{"properties": {"show": lit(True)}}],
    }
    if use_tooltip:
        vc_objs["visualTooltip"] = [
            {"properties": {"type": lit("ReportPage"), "section": lit(TOOLTIP_SECTION)}}
        ]

    cfg: Dict[str, Any] = {
        "name": uid,
        "layouts": [{"id": 0, "position": {"x": x, "y": y, "z": z, "width": w, "height": h, "tabOrder": z}}],
        "singleVisual": {
            "visualType": visual_type,
            "projections": projections,
            "prototypeQuery": proto,
            "drillFilterOtherVisuals": True,
            "vcObjects": vc_objs,
        },
    }
    if extra_objects:
        cfg["singleVisual"]["objects"] = extra_objects
    if column_properties:
        cfg["singleVisual"]["columnProperties"] = column_properties
    return vc_wrap(x, y, w, h, z, cfg, filters=filters)


def make_table(
    uid: str,
    x: float,
    y: float,
    w: float,
    h: float,
    z: int,
    title: str,
    from_aliases: List[Tuple[str, str]],
    select_items: List[Dict[str, Any]],
    order_by: Optional[List[Dict[str, Any]]] = None,
    filters: Optional[List[Any]] = None,
    show_totals: bool = True,
    column_properties: Optional[Dict[str, Dict[str, str]]] = None,
) -> Dict[str, Any]:
    projections = {"Values": [{"queryRef": s["Name"]} for s in select_items]}
    extra: Dict[str, Any] = {"columnWidth": []}
    if not show_totals:
        extra["total"] = [{"properties": {"totals": lit(False)}}]
    return make_chart(
        uid=uid,
        visual_type="tableEx",
        x=x,
        y=y,
        w=w,
        h=h,
        z=z,
        title=title,
        from_aliases=from_aliases,
        projections=projections,
        select_items=select_items,
        order_by=order_by,
        filters=filters,
        extra_objects=extra,
        column_properties=column_properties,
    )


def add_enterprise_chrome(prefix: str, active_idx: int, page_title: str, page_subtitle: str) -> List[Dict[str, Any]]:
    items: List[Dict[str, Any]] = []
    # Left Dark Navy Navigation Rail (using textbox background ensures exact #0F172A fill across all PBIR versions)
    items.append(make_textbox(f"{prefix}_rail", 0, 0, 236, 1080, 100, [(" ", NAVY, "8", False)], bg_hex=NAVY))
    items.append(
        make_textbox_rich(
            f"{prefix}_brand",
            16,
            20,
            204,
            72,
            110,
            [
                [("Predict", "#FFFFFF", "19", True), ("IQ", TEAL, "19", True)],
                [("BUSINESS INTELLIGENCE", "#94A3B8", "8", True)],
            ],
        )
    )
    items.append(make_shape(f"{prefix}_brand_line", 16, 98, 204, 1, 115, "#334155"))

    # Navigation Buttons matching 5 Pages cleanly (rounded shape + vertically centered textbox + transparent actionButton)
    for idx, (sec_name, disp_name) in enumerate(PAGE_SPECS):
        is_active = idx == active_idx
        fill = BLUE if is_active else NAVY_SOFT
        txt = "#FFFFFF" if is_active else "#CBD5E1"
        y_btn = 122 + idx * 54
        items.append(make_shape(f"{prefix}_nav_bg_{idx}", 14, y_btn, 208, 40, 150 + idx, fill, border_hex=BLUE if is_active else "#334155", radius=8))
        items.append(make_textbox(f"{prefix}_nav_lbl_{idx}", 24, y_btn + 4, 188, 34, 170 + idx, [(disp_name, txt, "10", True)]))
        items.append(
            make_action_button(
                f"{prefix}_nav_{idx}",
                14,
                y_btn,
                208,
                40,
                200 + idx,
                "",
                NAVY,
                txt,
                {"type": lit("PageNavigation"), "navigationSection": lit(sec_name)},
            )
        )

    # Per-page Reset Filters Bookmark Button (stays on active page while clearing slicers)
    reset_bookmark_id = f"{RESET_BOOKMARK_PREFIX}{active_idx}"
    items.append(make_shape(f"{prefix}_reset_bg", 14, 920, 208, 38, 160, NAVY_SOFT, border_hex="#334155", radius=8))
    items.append(make_textbox(f"{prefix}_reset_lbl", 24, 923, 188, 34, 180, [("Reset All Filters", "#FFFFFF", "9", True)]))
    items.append(
        make_action_button(
            f"{prefix}_reset_btn",
            14,
            920,
            208,
            38,
            208,
            "",
            NAVY,
            "#FFFFFF",
            {"type": lit("Bookmark"), "bookmark": lit(reset_bookmark_id)},
        )
    )

    # Provenance badge inside sidebar footer
    items.append(
        make_textbox(
            f"{prefix}_prov",
            16,
            976,
            204,
            82,
            145,
            [
                ("DATA PROVENANCE", TEAL, "8", True),
                ("[SYNTHETIC DEMO] Star Schema", "#E2E8F0", "8", False),
                ("Zero fabricated external metrics", TEXT_SECONDARY, "7", False),
            ],
            bg_hex=NAVY_SOFT,
        )
    )

    # Top White Header Band (using textbox background ensures exact #FFFFFF fill)
    items.append(make_textbox(f"{prefix}_hdr_bg", 236, 0, 1684, 92, 100, [(" ", BG_CARD, "8", False)], bg_hex=BG_CARD))
    items.append(
        make_textbox(
            f"{prefix}_hdr_title",
            258,
            12,
            760,
            70,
            110,
            [
                (page_title, NAVY, "18", True),
                (page_subtitle, TEXT_SECONDARY, "9", False),
            ],
        )
    )
    return items


def build_pages() -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    sections: List[Dict[str, Any]] = []

    # =========================================================================
    # PAGE 1: EXECUTIVE OVERVIEW (Reference Image 1 + PredictIQ Wireframe)
    # =========================================================================
    v1: List[Dict[str, Any]] = []
    v1.extend(
        add_enterprise_chrome(
            "p1",
            0,
            "Executive Overview",
            "Revenue, profitability, order economics & regional trends [SYNTHETIC DEMO]",
        )
    )
    v1.append(make_slicer("p1_sl_date", 1018, 12, 362, 68, 210, "Order Date Range", "dim_date", "full_date", mode="Between"))
    v1.append(make_slicer("p1_sl_reg", 1396, 12, 240, 68, 211, "Region", "dim_region", "region_name", mode="Dropdown"))
    v1.append(make_slicer("p1_sl_cat", 1652, 12, 244, 68, 212, "Category", "dim_product", "category", mode="Dropdown"))

    kpi1 = [
        ("Total Revenue", "Total Revenue", BLUE),
        ("Total Profit", "Total Profit", TEAL),
        ("Profit Margin", "Profit Margin", GREEN),
        ("Total Orders", "Total Orders", BLUE),
        ("Active Customers", "Active Customers", TEAL),
        ("Avg Order Value", "Average Order Value", BLUE),
        ("Completed MoM Growth", "Completed MoM Growth", GREEN),
    ]
    for idx, (label, meas, acc) in enumerate(kpi1):
        v1.extend(make_kpi_card(f"p1_kpi_{idx}", 258 + idx * 236, 110, 224, 118, 300 + idx * 2, label, "_Measures", meas, acc, font_size=18))

    # Row 2 Charts
    v1.append(
        make_chart(
            "p1_monthly_trend",
            "lineClusteredColumnComboChart",
            258,
            246,
            1060,
            404,
            400,
            "Monthly Revenue & Profit Trend",
            [("d", "dim_date"), ("m", "_Measures")],
            {
                "Category": [{"queryRef": "dim_date.MonthShort", "active": True}],
                "Y": [{"queryRef": "_Measures.Total Revenue"}],
                "Y2": [{"queryRef": "_Measures.Total Profit"}],
            },
            [
                col_select("d", "dim_date", "MonthShort"),
                col_select("d", "dim_date", "YearMonthSort"),
                meas_select("m", "_Measures", "Total Revenue"),
                meas_select("m", "_Measures", "Total Profit"),
            ],
            order_by=[{"Direction": 1, "Expression": {"Column": {"Expression": {"SourceRef": {"Source": "d"}}, "Property": "YearMonthSort"}}}],
            use_tooltip=True,
        )
    )
    v1.append(
        make_chart(
            "p1_reg_bar",
            "clusteredBarChart",
            1334,
            246,
            562,
            404,
            401,
            "Revenue & Profit by Region",
            [("r", "dim_region"), ("m", "_Measures")],
            {
                "Category": [{"queryRef": "dim_region.region_name", "active": True}],
                "Y": [{"queryRef": "_Measures.Total Revenue"}, {"queryRef": "_Measures.Total Profit"}],
            },
            [
                col_select("r", "dim_region", "region_name"),
                meas_select("m", "_Measures", "Total Revenue"),
                meas_select("m", "_Measures", "Total Profit"),
            ],
            order_by=[{"Direction": 2, "Expression": {"Measure": {"Expression": {"SourceRef": {"Source": "m"}}, "Property": "Total Revenue"}}}],
            use_tooltip=True,
        )
    )

    # Row 3 Bottom Charts
    v1.append(
        make_chart(
            "p1_seg_donut",
            "donutChart",
            258,
            668,
            540,
            392,
            402,
            "Active Customer Segment Share",
            [("c", "dim_customer"), ("m", "_Measures")],
            {
                "Category": [{"queryRef": "dim_customer.rfm_segment", "active": True}],
                "Y": [{"queryRef": "_Measures.Total Customers"}],
            },
            [
                col_select("c", "dim_customer", "rfm_segment"),
                meas_select("m", "_Measures", "Total Customers"),
            ],
            filters=[
                {
                    "name": "FilterExcludeUnassignedSeg",
                    "type": "Categorical",
                    "expression": {"Column": {"Expression": {"SourceRef": {"Entity": "dim_customer"}}, "Property": "rfm_segment"}},
                    "filter": {
                        "Version": 2,
                        "From": [{"Name": "c", "Entity": "dim_customer", "Type": 0}],
                        "Where": [
                            {
                                "Condition": {
                                    "Not": {
                                        "Expression": {
                                            "In": {
                                                "Expressions": [{"Column": {"Expression": {"SourceRef": {"Source": "c"}}, "Property": "rfm_segment"}}],
                                                "Values": [[{"Literal": {"Value": "'Unassigned'"}}]],
                                            }
                                        }
                                    }
                                }
                            }
                        ],
                    },
                }
            ],
        )
    )
    v1.append(
        make_chart(
            "p1_top_prods",
            "clusteredBarChart",
            814,
            668,
            1082,
            392,
            403,
            "Top Performing Products (Revenue & Profit)",
            [("p", "dim_product"), ("m", "_Measures")],
            {
                "Category": [{"queryRef": "dim_product.product_name", "active": True}],
                "Y": [{"queryRef": "_Measures.Total Revenue"}, {"queryRef": "_Measures.Total Profit"}],
            },
            [
                col_select("p", "dim_product", "product_name"),
                meas_select("m", "_Measures", "Total Revenue"),
                meas_select("m", "_Measures", "Total Profit"),
            ],
            order_by=[{"Direction": 2, "Expression": {"Measure": {"Expression": {"SourceRef": {"Source": "m"}}, "Property": "Total Revenue"}}}],
            use_tooltip=True,
        )
    )

    sections.append(
        {
            "config": "{}",
            "displayName": PAGE_SPECS[0][1],
            "displayOption": 1,
            "filters": "[]",
            "height": 1080.0,
            "name": PAGE_SPECS[0][0],
            "ordinal": 0,
            "visualContainers": v1,
            "width": 1920.0,
        }
    )

    # =========================================================================
    # PAGE 2: SALES ANALYTICS (Reference Image 2: Left Vertical KPIs + Wide Trend)
    # =========================================================================
    v2: List[Dict[str, Any]] = []
    v2.extend(
        add_enterprise_chrome(
            "p2",
            1,
            "Sales Analytics",
            "Monthly & yearly trajectories, product profitability, payment mix & YoY trends [SYNTHETIC DEMO]",
        )
    )
    v2.append(make_slicer("p2_sl_yr", 1040, 12, 180, 68, 210, "Year", "dim_date", "year"))
    v2.append(make_slicer("p2_sl_qtr", 1234, 12, 180, 68, 211, "Quarter", "dim_date", "quarter"))
    v2.append(make_slicer("p2_sl_cat", 1428, 12, 230, 68, 212, "Category", "dim_product", "category"))
    v2.append(make_slicer("p2_sl_pay", 1672, 12, 224, 68, 213, "Payment Method", "fact_sales", "payment_method"))

    kpi2 = [
        ("Total Revenue", "Total Revenue", BLUE),
        ("Latest Full Month Rev", "Latest Completed Month Revenue", TEAL),
        ("Partial Month Rev (MTD)", "Partial Month Revenue (MTD)", AMBER),
        ("Completed MoM Growth", "Completed MoM Growth", GREEN),
        ("Completed YoY Growth", "YoY Revenue Growth", GREEN),
        ("Total Units Sold", "Total Units Sold", BLUE),
    ]
    for idx, (lbl, meas, acc) in enumerate(kpi2):
        v2.extend(make_kpi_card(f"p2_kpi_{idx}", 258, 110 + idx * 160, 276, 148, 300 + idx * 2, lbl, "_Measures", meas, acc, font_size=17))

    # Top Row Right 3 cards
    v2.append(
        make_chart(
            "p2_cat_bar",
            "clusteredBarChart",
            550,
            110,
            414,
            430,
            400,
            "Revenue & Profit by Category (Drill-Down)",
            [("p", "dim_product"), ("m", "_Measures")],
            {
                "Category": [
                    {"queryRef": "dim_product.category", "active": True},
                    {"queryRef": "dim_product.product_name", "active": False},
                ],
                "Y": [{"queryRef": "_Measures.Total Revenue"}, {"queryRef": "_Measures.Total Profit"}],
            },
            [
                col_select("p", "dim_product", "category"),
                col_select("p", "dim_product", "product_name"),
                meas_select("m", "_Measures", "Total Revenue"),
                meas_select("m", "_Measures", "Total Profit"),
            ],
            order_by=[{"Direction": 2, "Expression": {"Measure": {"Expression": {"SourceRef": {"Source": "m"}}, "Property": "Total Revenue"}}}],
            use_tooltip=True,
        )
    )
    v2.append(
        make_chart(
            "p2_pay_donut",
            "donutChart",
            980,
            110,
            354,
            430,
            401,
            "Revenue by Payment Method",
            [("f", "fact_sales"), ("m", "_Measures")],
            {
                "Category": [{"queryRef": "fact_sales.payment_method", "active": True}],
                "Y": [{"queryRef": "_Measures.Total Revenue"}],
            },
            [
                col_select("f", "fact_sales", "payment_method"),
                meas_select("m", "_Measures", "Total Revenue"),
            ],
        )
    )
    v2.append(
        make_table(
            "p2_prod_tbl",
            1350,
            110,
            546,
            430,
            402,
            "Product Ranking (Top to Bottom)",
            [("p", "dim_product"), ("m", "_Measures")],
            [
                col_select("p", "dim_product", "product_name"),
                meas_select("m", "_Measures", "Total Revenue"),
                meas_select("m", "_Measures", "Total Profit"),
                meas_select("m", "_Measures", "Profit Margin"),
            ],
            order_by=[{"Direction": 2, "Expression": {"Measure": {"Expression": {"SourceRef": {"Source": "m"}}, "Property": "Total Revenue"}}}],
            column_properties={
                "dim_product.product_name": {"displayName": "Product"},
            },
        )
    )

    # Bottom Wide Line Chart (Current vs Prior Month vs Prior Year)
    v2.append(
        make_chart(
            "p2_yoy_line",
            "lineChart",
            550,
            558,
            1346,
            502,
            403,
            "Monthly & Year-over-Year Revenue Comparison",
            [("d", "dim_date"), ("m", "_Measures")],
            {
                "Category": [{"queryRef": "dim_date.MonthShort", "active": True}],
                "Y": [
                    {"queryRef": "_Measures.Total Revenue"},
                    {"queryRef": "_Measures.Previous Month Revenue"},
                    {"queryRef": "_Measures.Prior Year Revenue"},
                ],
            },
            [
                col_select("d", "dim_date", "MonthShort"),
                col_select("d", "dim_date", "YearMonthSort"),
                meas_select("m", "_Measures", "Total Revenue"),
                meas_select("m", "_Measures", "Previous Month Revenue"),
                meas_select("m", "_Measures", "Prior Year Revenue"),
            ],
            order_by=[{"Direction": 1, "Expression": {"Column": {"Expression": {"SourceRef": {"Source": "d"}}, "Property": "YearMonthSort"}}}],
            use_tooltip=True,
        )
    )

    sections.append(
        {
            "config": "{}",
            "displayName": PAGE_SPECS[1][1],
            "displayOption": 1,
            "filters": "[]",
            "height": 1080.0,
            "name": PAGE_SPECS[1][0],
            "ordinal": 1,
            "visualContainers": v2,
            "width": 1920.0,
        }
    )

    # =========================================================================
    # PAGE 3: CUSTOMER ANALYTICS (Reference Image 3: RFM & Churn Behavior)
    # =========================================================================
    v3: List[Dict[str, Any]] = []
    v3.extend(
        add_enterprise_chrome(
            "p3",
            2,
            "Customer Analytics",
            "Churn risk, retention economics, repeat buyer loyalty & RFM cohort behavior [SYNTHETIC DEMO]",
        )
    )
    v3.append(make_slicer("p3_sl_seg", 1120, 12, 240, 68, 210, "RFM Segment", "dim_customer", "rfm_segment"))
    v3.append(make_slicer("p3_sl_plan", 1376, 12, 240, 68, 211, "Plan Tier", "dim_customer", "plan_tier"))
    v3.append(make_slicer("p3_sl_risk", 1632, 12, 264, 68, 212, "Churn Risk Tier", "dim_customer", "churn_risk_tier"))

    kpi3 = [
        ("Customer Churn Rate", "Customer Churn Rate", RED),
        ("Customer Retention Rate", "Customer Retention Rate", GREEN),
        ("Repeat Rate (Active)", "Repeat Customer Rate", TEAL),
        ("Repeat Rate (All Reg.)", "Repeat Rate (All Registered)", BLUE),
        ("High-Risk Accounts", "High-Risk Accounts", RED),
        ("MRR at Churn Risk", "MRR at Churn Risk", AMBER),
    ]
    for idx, (lbl, meas, acc) in enumerate(kpi3):
        v3.extend(make_kpi_card(f"p3_kpi_{idx}", 258 + idx * 275, 110, 263, 118, 300 + idx * 2, lbl, "_Measures", meas, acc, font_size=18))

    # Middle Row
    v3.append(
        make_chart(
            "p3_rfm_col",
            "lineClusteredColumnComboChart",
            258,
            246,
            560,
            390,
            400,
            "RFM Segments: Customer Count & Avg Recency (Days)",
            [("g", "fact_customer_segments"), ("m", "_Measures")],
            {
                "Category": [{"queryRef": "fact_customer_segments.segment_name", "active": True}],
                "Y": [{"queryRef": "_Measures.Segmented Customers"}],
                "Y2": [{"queryRef": "_Measures.Avg RFM Recency (Days)"}],
            },
            [
                col_select("g", "fact_customer_segments", "segment_name"),
                meas_select("m", "_Measures", "Segmented Customers"),
                meas_select("m", "_Measures", "Avg RFM Recency (Days)"),
            ],
            order_by=[{"Direction": 2, "Expression": {"Measure": {"Expression": {"SourceRef": {"Source": "m"}}, "Property": "Segmented Customers"}}}],
            extra_objects={"y2Axis": [{"properties": {"show": lit(True), "title": lit(True)}}]},
        )
    )
    v3.append(
        make_chart(
            "p3_rfm_scatter",
            "scatterChart",
            834,
            246,
            630,
            390,
            401,
            "Purchasing Behavior: Recency (Days) vs Monetary Spend",
            [("g", "fact_customer_segments")],
            {
                "Category": [{"queryRef": "fact_customer_segments.customer_id", "active": True}],
                "Series": [{"queryRef": "fact_customer_segments.segment_name", "active": True}],
                "X": [{"queryRef": "fact_customer_segments.recency_days"}],
                "Y": [{"queryRef": "fact_customer_segments.monetary"}],
                "Size": [{"queryRef": "fact_customer_segments.frequency"}],
            },
            [
                col_select("g", "fact_customer_segments", "customer_id"),
                col_select("g", "fact_customer_segments", "segment_name"),
                agg_select("g", "fact_customer_segments", "recency_days", 1),
                agg_select("g", "fact_customer_segments", "monetary", 0),
                agg_select("g", "fact_customer_segments", "frequency", 0),
            ],
        )
    )
    v3.append(
        make_chart(
            "p3_risk_donut",
            "donutChart",
            1480,
            246,
            416,
            390,
            402,
            "Customer Risk Tier Distribution",
            [("fc", "fact_churn_predictions")],
            {
                "Category": [{"queryRef": "fact_churn_predictions.risk_tier", "active": True}],
                "Y": [{"queryRef": "fact_churn_predictions.customer_id"}],
            },
            [
                col_select("fc", "fact_churn_predictions", "risk_tier"),
                agg_select("fc", "fact_churn_predictions", "customer_id", 2),
            ],
        )
    )

    # Bottom Full Customer Roster Table (Supports Right-Click Drill-Through to Customer Drill-Through)
    v3.append(
        make_table(
            "p3_cust_tbl",
            258,
            654,
            1638,
            406,
            403,
            "Customer Purchasing & Churn Risk Roster (Right-Click Customer ID -> Drill Through)",
            [("c", "dim_customer"), ("fc", "fact_churn_predictions"), ("m", "_Measures")],
            [
                col_select("c", "dim_customer", "customer_id"),
                col_select("c", "dim_customer", "rfm_segment"),
                col_select("fc", "fact_churn_predictions", "contract_type"),
                meas_select("m", "_Measures", "Tenure (Mo)"),
                meas_select("m", "_Measures", "Monthly Subscription"),
                meas_select("m", "_Measures", "Support Tickets"),
                meas_select("m", "_Measures", "Churn Prob"),
                col_select("fc", "fact_churn_predictions", "risk_tier"),
                col_select("fc", "fact_churn_predictions", "RiskActionPriority"),
            ],
            order_by=[{"Direction": 2, "Expression": {"Measure": {"Expression": {"SourceRef": {"Source": "m"}}, "Property": "Churn Prob"}}}],
            show_totals=False,
            column_properties={
                "dim_customer.customer_id": {"displayName": "Customer"},
                "dim_customer.rfm_segment": {"displayName": "RFM Segment"},
                "fact_churn_predictions.contract_type": {"displayName": "Contract"},
                "fact_churn_predictions.risk_tier": {"displayName": "Risk"},
                "fact_churn_predictions.RiskActionPriority": {"displayName": "Recommended Action"},
            },
        )
    )

    sections.append(
        {
            "config": "{}",
            "displayName": PAGE_SPECS[2][1],
            "displayOption": 1,
            "filters": "[]",
            "height": 1080.0,
            "name": PAGE_SPECS[2][0],
            "ordinal": 2,
            "visualContainers": v3,
            "width": 1920.0,
        }
    )

    # =========================================================================
    # PAGE 4: REGIONAL & PRODUCT PERFORMANCE (Reference Image 4)
    # =========================================================================
    v4: List[Dict[str, Any]] = []
    v4.extend(
        add_enterprise_chrome(
            "p4",
            3,
            "Regional & Product Performance",
            "Market territory profitability, category treemap, regional trajectories & product rankings [SYNTHETIC DEMO]",
        )
    )
    v4.append(make_slicer("p4_sl_tier", 1040, 12, 200, 68, 210, "Market Tier", "dim_region", "market_tier"))
    v4.append(make_slicer("p4_sl_reg", 1254, 12, 210, 68, 211, "Region", "dim_region", "region_name"))
    v4.append(make_slicer("p4_sl_cat", 1478, 12, 204, 68, 212, "Category", "dim_product", "category"))
    v4.append(make_slicer("p4_sl_mrg", 1696, 12, 200, 68, 213, "Margin Tier", "fact_sales", "NetMarginTier"))

    # Top Row
    v4.append(
        make_chart(
            "p4_reg_col",
            "clusteredColumnChart",
            258,
            110,
            640,
            420,
            400,
            "Regional Revenue & Profit Comparison",
            [("r", "dim_region"), ("m", "_Measures")],
            {
                "Category": [{"queryRef": "dim_region.region_name", "active": True}],
                "Y": [{"queryRef": "_Measures.Total Revenue"}, {"queryRef": "_Measures.Total Profit"}],
            },
            [
                col_select("r", "dim_region", "region_name"),
                meas_select("m", "_Measures", "Total Revenue"),
                meas_select("m", "_Measures", "Total Profit"),
            ],
            order_by=[{"Direction": 2, "Expression": {"Measure": {"Expression": {"SourceRef": {"Source": "m"}}, "Property": "Total Revenue"}}}],
            use_tooltip=True,
        )
    )
    v4.append(
        make_chart(
            "p4_cat_treemap",
            "treemap",
            914,
            110,
            560,
            420,
            401,
            "Category & Product Revenue Hierarchy",
            [("p", "dim_product"), ("m", "_Measures")],
            {
                "Group": [{"queryRef": "dim_product.category", "active": True}],
                "Details": [{"queryRef": "dim_product.product_name", "active": True}],
                "Values": [{"queryRef": "_Measures.Total Revenue"}],
            },
            [
                col_select("p", "dim_product", "category"),
                col_select("p", "dim_product", "product_name"),
                meas_select("m", "_Measures", "Total Revenue"),
            ],
            use_tooltip=True,
        )
    )
    v4.extend(make_kpi_card("p4_kpi_0", 1490, 110, 406, 118, 300, "Leading Revenue Region", "_Measures", "Top Region Label", BLUE))
    v4.extend(make_kpi_card("p4_kpi_1", 1490, 240, 406, 118, 302, "Portfolio Profit Margin", "_Measures", "Profit Margin", TEAL))
    v4.append(
        make_textbox(
            "p4_geo_note",
            1490,
            370,
            406,
            160,
            304,
            [
                ("REGIONAL DATA SCOPE NOTE", NAVY, "9", True),
                ("Territories represent business market regions (North America, Europe, Asia Pacific, Latin America) without ISO city/country coordinates; comparative financial views are displayed without synthetic geocoding.", TEXT_SECONDARY, "8.5", False),
            ],
            bg_hex=BG_CARD,
        )
    )

    # Bottom Row
    v4.append(
        make_chart(
            "p4_reg_line",
            "lineChart",
            258,
            548,
            710,
            512,
            402,
            "Regional Monthly Revenue Growth Trajectory",
            [("d", "dim_date"), ("r", "dim_region"), ("m", "_Measures")],
            {
                "Category": [{"queryRef": "dim_date.MonthShort", "active": True}],
                "Series": [{"queryRef": "dim_region.region_name", "active": True}],
                "Y": [{"queryRef": "_Measures.Total Revenue"}],
            },
            [
                col_select("d", "dim_date", "MonthShort"),
                col_select("d", "dim_date", "YearMonthSort"),
                col_select("r", "dim_region", "region_name"),
                meas_select("m", "_Measures", "Total Revenue"),
            ],
            order_by=[{"Direction": 1, "Expression": {"Column": {"Expression": {"SourceRef": {"Source": "d"}}, "Property": "YearMonthSort"}}}],
            use_tooltip=True,
        )
    )
    v4.append(
        make_table(
            "p4_prod_rank_tbl",
            984,
            548,
            912,
            512,
            403,
            "Product Performance & Margin Rankings",
            [("p", "dim_product"), ("m", "_Measures")],
            [
                meas_select("m", "_Measures", "Product Revenue Rank"),
                col_select("p", "dim_product", "product_name"),
                col_select("p", "dim_product", "category"),
                meas_select("m", "_Measures", "Total Units Sold"),
                meas_select("m", "_Measures", "Total Revenue"),
                meas_select("m", "_Measures", "Total Profit"),
                meas_select("m", "_Measures", "Profit Margin"),
                meas_select("m", "_Measures", "Average Discount %"),
                meas_select("m", "_Measures", "Total Orders"),
            ],
            order_by=[{"Direction": 1, "Expression": {"Measure": {"Expression": {"SourceRef": {"Source": "m"}}, "Property": "Product Revenue Rank"}}}],
        )
    )

    sections.append(
        {
            "config": "{}",
            "displayName": PAGE_SPECS[3][1],
            "displayOption": 1,
            "filters": "[]",
            "height": 1080.0,
            "name": PAGE_SPECS[3][0],
            "ordinal": 3,
            "visualContainers": v4,
            "width": 1920.0,
        }
    )

    # =========================================================================
    # PAGE 5: PREDICTIVE INTELLIGENCE (Reference Image 5 + Forecasting + Seg + Anomalies + MLOps)
    # =========================================================================
    v5: List[Dict[str, Any]] = []
    v5.extend(
        add_enterprise_chrome(
            "p5",
            4,
            "Predictive Intelligence & MLOps",
            "30-day revenue forecast, churn drivers, RFM clusters, Isolation Forest anomalies & MLflow versions [SYNTHETIC DEMO]",
        )
    )
    v5.append(make_slicer("p5_sl_risk", 1040, 12, 198, 68, 210, "Churn Risk Tier", "dim_customer", "churn_risk_tier"))
    v5.append(make_slicer("p5_sl_seg", 1252, 12, 208, 68, 211, "RFM Segment", "dim_customer", "rfm_segment"))
    v5.append(make_slicer("p5_sl_anom", 1474, 12, 208, 68, 212, "Telemetry Status", "fact_anomalies", "AnomalyStatusLabel"))
    v5.append(make_slicer("p5_sl_task", 1696, 12, 200, 68, 213, "ML Pipeline Task", "fact_ml_models", "task_type"))

    kpi5 = [
        ("Forecasted 30d Revenue", "Forecasted 30d Revenue", BLUE, 20),
        ("Customer Churn Rate", "Customer Churn Rate", RED, 20),
        ("Flagged Anomalies", "Flagged Anomalies", AMBER, 20),
        ("Active Champion Models", "Active Champion Models", TEAL, 20),
        ("Latest Prediction Run", "Latest Prediction Run", GREEN, 14),
    ]
    for idx, (lbl, meas, acc, fsz) in enumerate(kpi5):
        v5.extend(make_kpi_card(f"p5_kpi_{idx}", 258 + idx * 330, 110, 314, 118, 300 + idx * 2, lbl, "_Measures", meas, acc, font_size=fsz))

    # Middle Row: Forecast CI Chart | Churn Risk by Contract Type | Customer Segmentation (RFM K-Means)
    v5.append(
        make_chart(
            "p5_forecast_line",
            "lineChart",
            258,
            246,
            612,
            382,
            400,
            "30-Day Revenue Forecast (Approx. 95% Normal Residual CI)",
            [("ff", "fact_sales_forecasts"), ("m", "_Measures")],
            {
                "Category": [{"queryRef": "fact_sales_forecasts.date", "active": True}],
                "Y": [
                    {"queryRef": "_Measures.Forecast Revenue"},
                    {"queryRef": "_Measures.Forecast Upper Bound"},
                    {"queryRef": "_Measures.Forecast Lower Bound"},
                ],
            },
            [
                col_select("ff", "fact_sales_forecasts", "date"),
                meas_select("m", "_Measures", "Forecast Revenue"),
                meas_select("m", "_Measures", "Forecast Upper Bound"),
                meas_select("m", "_Measures", "Forecast Lower Bound"),
            ],
            order_by=[{"Direction": 1, "Expression": {"Column": {"Expression": {"SourceRef": {"Source": "ff"}}, "Property": "date"}}}],
        )
    )
    v5.append(
        make_chart(
            "p5_churn_contract_bar",
            "lineClusteredColumnComboChart",
            886,
            246,
            516,
            382,
            401,
            "High-Risk Volume & Churn Rate by Contract",
            [("fc", "fact_churn_predictions"), ("m", "_Measures")],
            {
                "Category": [{"queryRef": "fact_churn_predictions.contract_type", "active": True}],
                "Y": [{"queryRef": "_Measures.High Risk Customers"}],
                "Y2": [{"queryRef": "_Measures.Customer Churn Rate"}],
            },
            [
                col_select("fc", "fact_churn_predictions", "contract_type"),
                meas_select("m", "_Measures", "High Risk Customers"),
                meas_select("m", "_Measures", "Customer Churn Rate"),
            ],
            order_by=[{"Direction": 2, "Expression": {"Measure": {"Expression": {"SourceRef": {"Source": "m"}}, "Property": "High Risk Customers"}}}],
            extra_objects={"y2Axis": [{"properties": {"show": lit(True), "title": lit(True)}}]},
        )
    )
    v5.append(
        make_chart(
            "p5_seg_bar",
            "clusteredBarChart",
            1418,
            246,
            478,
            382,
            402,
            "Customer Segmentation (RFM K-Means Clusters)",
            [("g", "fact_customer_segments"), ("m", "_Measures")],
            {
                "Category": [{"queryRef": "fact_customer_segments.segment_name", "active": True}],
                "Y": [{"queryRef": "_Measures.Total RFM Monetary"}],
            },
            [
                col_select("g", "fact_customer_segments", "segment_name"),
                meas_select("m", "_Measures", "Total RFM Monetary"),
            ],
            order_by=[{"Direction": 2, "Expression": {"Measure": {"Expression": {"SourceRef": {"Source": "m"}}, "Property": "Total RFM Monetary"}}}],
        )
    )

    # Bottom Row: High-Risk Accounts (Drill-Through Enabled) | Flagged Anomalies | MLflow Model Versions & Timestamps
    v5.append(
        make_table(
            "p5_high_risk_tbl",
            258,
            644,
            456,
            416,
            403,
            "High-Risk Churn Accounts (Right-Click -> Drill Through)",
            [("c", "dim_customer"), ("fc", "fact_churn_predictions"), ("m", "_Measures")],
            [
                col_select("c", "dim_customer", "customer_id"),
                col_select("fc", "fact_churn_predictions", "contract_type"),
                meas_select("m", "_Measures", "Monthly Subscription"),
                meas_select("m", "_Measures", "Churn Prob"),
                col_select("fc", "fact_churn_predictions", "risk_tier"),
            ],
            order_by=[{"Direction": 2, "Expression": {"Measure": {"Expression": {"SourceRef": {"Source": "m"}}, "Property": "Churn Prob"}}}],
            show_totals=False,
            column_properties={
                "dim_customer.customer_id": {"displayName": "Customer"},
                "fact_churn_predictions.contract_type": {"displayName": "Contract"},
                "_Measures.Monthly Subscription": {"displayName": "MRR"},
                "fact_churn_predictions.risk_tier": {"displayName": "Risk"},
            },
        )
    )
    v5.append(
        make_table(
            "p5_anom_tbl",
            730,
            644,
            534,
            416,
            404,
            "Anomaly Telemetry (Statistical Deviations, Not Fraud)",
            [("fa", "fact_anomalies"), ("m", "_Measures")],
            [
                col_select("fa", "fact_anomalies", "transaction_id"),
                col_select("fa", "fact_anomalies", "category"),
                meas_select("m", "_Measures", "Anomaly Amount"),
                meas_select("m", "_Measures", "Anomaly Score"),
                col_select("fa", "fact_anomalies", "AnomalyStatusLabel"),
            ],
            order_by=[{"Direction": 2, "Expression": {"Measure": {"Expression": {"SourceRef": {"Source": "m"}}, "Property": "Anomaly Score"}}}],
            show_totals=False,
            column_properties={
                "fact_anomalies.transaction_id": {"displayName": "Tx ID"},
                "fact_anomalies.category": {"displayName": "Category"},
                "_Measures.Anomaly Amount": {"displayName": "Amount"},
                "_Measures.Anomaly Score": {"displayName": "Score"},
                "fact_anomalies.AnomalyStatusLabel": {"displayName": "Status"},
            },
        )
    )
    v5.append(
        make_table(
            "p5_mlops_tbl",
            1280,
            644,
            616,
            416,
            405,
            "MLflow Registry, Versions & Timestamps [SYNTHETIC DEMO]",
            [("ml", "fact_ml_models"), ("m", "_Measures")],
            [
                col_select("ml", "fact_ml_models", "task_type"),
                col_select("ml", "fact_ml_models", "algorithm"),
                col_select("ml", "fact_ml_models", "model_version"),
                col_select("ml", "fact_ml_models", "is_champion"),
                col_select("ml", "fact_ml_models", "primary_metric_name"),
                meas_select("m", "_Measures", "Bench Score"),
                col_select("ml", "fact_ml_models", "prediction_timestamp"),
            ],
            order_by=[{"Direction": 2, "Expression": {"Column": {"Expression": {"SourceRef": {"Source": "ml"}}, "Property": "is_champion"}}}],
            show_totals=False,
            column_properties={
                "fact_ml_models.task_type": {"displayName": "Task"},
                "fact_ml_models.algorithm": {"displayName": "Algorithm"},
                "fact_ml_models.model_version": {"displayName": "Ver"},
                "fact_ml_models.is_champion": {"displayName": "Champ"},
                "fact_ml_models.primary_metric_name": {"displayName": "Metric"},
                "_Measures.Bench Score": {"displayName": "Val"},
                "fact_ml_models.prediction_timestamp": {"displayName": "Run Time"},
            },
        )
    )

    sections.append(
        {
            "config": "{}",
            "displayName": PAGE_SPECS[4][1],
            "displayOption": 1,
            "filters": "[]",
            "height": 1080.0,
            "name": PAGE_SPECS[4][0],
            "ordinal": 4,
            "visualContainers": v5,
            "width": 1920.0,
        }
    )

    # =========================================================================
    # HIDDEN TOOLTIP PAGE (380x240, visibility: 1)
    # =========================================================================
    vt: List[Dict[str, Any]] = [
        make_textbox("tt_hdr", 12, 10, 356, 40, 100, [("PredictIQ Performance Summary", NAVY, "11", True)], bg_hex=BG_CANVAS),
    ]
    vt.extend(make_kpi_card("tt_rev", 12, 56, 172, 82, 200, "Revenue", "_Measures", "Total Revenue", BLUE))
    vt.extend(make_kpi_card("tt_prof", 196, 56, 172, 82, 202, "Profit", "_Measures", "Total Profit", TEAL))
    vt.extend(make_kpi_card("tt_marg", 12, 146, 172, 82, 204, "Margin", "_Measures", "Profit Margin", GREEN))
    vt.extend(make_kpi_card("tt_ord", 196, 146, 172, 82, 206, "Orders", "_Measures", "Total Orders", BLUE))

    sections.append(
        {
            "config": json.dumps({"visibility": 1, "type": 1, "displayOption": 3}),
            "displayName": "PredictIQ Tooltip",
            "displayOption": 3,
            "filters": "[]",
            "height": 240.0,
            "name": TOOLTIP_SECTION,
            "ordinal": 5,
            "visualContainers": vt,
            "width": 380.0,
        }
    )

    # =========================================================================
    # HIDDEN CUSTOMER DRILL-THROUGH PAGE (visibility: 1)
    # =========================================================================
    vd: List[Dict[str, Any]] = []
    vd.extend(add_enterprise_chrome("pd", 2, "Customer 360 Drill-Through", "Single-customer financial, churn & anomaly audit view"))
    vd.append(make_shape("pd_back_bg", 1750, 24, 136, 40, 240, NAVY, border_hex="#334155", radius=8))
    vd.append(make_textbox("pd_back_lbl", 1758, 28, 120, 34, 245, [("← Back", "#FFFFFF", "10", True)]))
    vd.append(
        make_action_button(
            "pd_back",
            1750,
            24,
            136,
            40,
            250,
            "",
            NAVY,
            "#FFFFFF",
            {"type": lit("Back")},
            font_size=10,
        )
    )
    vd.extend(make_kpi_card("pd_k0", 258, 110, 314, 118, 300, "Customer Revenue", "_Measures", "Total Revenue", BLUE))
    vd.extend(make_kpi_card("pd_k1", 588, 110, 314, 118, 302, "Customer Orders", "_Measures", "Total Orders", TEAL))
    vd.extend(make_kpi_card("pd_k2", 918, 110, 314, 118, 304, "Churn Probability", "_Measures", "Customer Churn Rate", RED))
    vd.extend(make_kpi_card("pd_k3", 1248, 110, 314, 118, 306, "MRR at Risk", "_Measures", "Monthly Revenue at Churn Risk", AMBER))
    vd.extend(make_kpi_card("pd_k4", 1578, 110, 318, 118, 308, "Flagged Anomalies", "_Measures", "Flagged Anomaly Count", RED))
    vd.append(
        make_table(
            "pd_orders_tbl",
            258,
            248,
            1638,
            810,
            400,
            "Customer Order & Profitability History",
            [("f", "fact_sales"), ("p", "dim_product"), ("d", "dim_date")],
            [
                col_select("f", "fact_sales", "order_id"),
                col_select("d", "dim_date", "full_date"),
                col_select("p", "dim_product", "product_name"),
                col_select("p", "dim_product", "category"),
                col_select("f", "fact_sales", "payment_method"),
                agg_select("f", "fact_sales", "quantity", 0),
                agg_select("f", "fact_sales", "revenue", 0),
                agg_select("f", "fact_sales", "profit", 0),
            ],
        )
    )

    drill_filter = [
        {
            "name": stable_id("drill_customer_id", 20),
            "expression": {"Column": {"Expression": {"SourceRef": {"Entity": "dim_customer"}}, "Property": "customer_id"}},
            "type": "Categorical",
            "howCreated": 5,
        }
    ]
    sections.append(
        {
            "config": json.dumps({"visibility": 1}),
            "displayName": "Customer Drill-Through",
            "displayOption": 1,
            "filters": json.dumps(drill_filter),
            "height": 1080.0,
            "name": DRILL_SECTION,
            "ordinal": 6,
            "visualContainers": vd,
            "width": 1920.0,
        }
    )

    # Per-page reset bookmarks capturing default cleared slicers per section
    slicers_by_sec = {
        PAGE_SPECS[0][0]: ["p1_sl_date", "p1_sl_reg", "p1_sl_cat"],
        PAGE_SPECS[1][0]: ["p2_sl_yr", "p2_sl_qtr", "p2_sl_cat", "p2_sl_pay"],
        PAGE_SPECS[2][0]: ["p3_sl_seg", "p3_sl_plan", "p3_sl_risk"],
        PAGE_SPECS[3][0]: ["p4_sl_tier", "p4_sl_reg", "p4_sl_cat", "p4_sl_mrg"],
        PAGE_SPECS[4][0]: ["p5_sl_risk", "p5_sl_seg", "p5_sl_anom", "p5_sl_task"],
    }
    bookmarks = [
        {
            "displayName": f"Reset Filters ({disp_name})",
            "name": f"{RESET_BOOKMARK_PREFIX}{idx}",
            "explorationState": {
                "version": "1.3",
                "activeSection": sec_name,
                "sections": {
                    sec_name: {
                        "visualContainers": {
                            sl: {"singleVisual": {"visualType": "slicer", "objects": {}}}
                            for sl in slicers_by_sec[sec_name]
                        }
                    }
                },
            },
            "options": {"applyOnlyToTargetVisuals": False},
        }
        for idx, (sec_name, disp_name) in enumerate(PAGE_SPECS)
    ]
    return sections, bookmarks


def write_report(rp_dir: pathlib.Path, theme: Dict[str, Any]) -> None:
    res_dir = rp_dir / "StaticResources" / "RegisteredResources"
    res_dir.mkdir(parents=True, exist_ok=True)
    theme_filename = "PredictIQ_Enterprise_Theme.json"
    (res_dir / theme_filename).write_text(json.dumps(theme, indent=2), encoding="utf-8")

    (rp_dir / ".platform").write_text(
        json.dumps(
            {
                "$schema": "https://developer.microsoft.com/json-schemas/fabric/gitIntegration/platformProperties/2.0.0/schema.json",
                "metadata": {"type": "Report", "displayName": PBIP_NAME},
                "config": {"version": "2.0", "logicalId": str(uuid.uuid5(uuid.NAMESPACE_DNS, f"{PBIP_NAME}.Report"))},
            },
            indent=2,
        ),
        encoding="utf-8",
    )

    (rp_dir / "definition.pbir").write_text(
        json.dumps(
            {
                "version": "1.0",
                "datasetReference": {"byPath": {"path": f"../{PBIP_NAME}.SemanticModel"}, "byConnection": None},
            },
            indent=2,
        ),
        encoding="utf-8",
    )

    sections, bookmarks = build_pages()
    drill_filter_id = stable_id("drill_customer_id", 20)
    report_obj = {
        "config": json.dumps(
            {
                "version": "5.59",
                "themeCollection": {
                    "baseTheme": {"name": "CY24SU10", "version": "5.59", "type": 2},
                    "customTheme": {"name": theme_filename, "version": "5.59", "type": 1},
                },
                "activeSectionIndex": 0,
                "bookmarks": bookmarks,
                "outspacePane": [{"properties": {"expanded": lit(False)}}],
            }
        ),
        "layoutOptimization": 0,
        "pods": [
            {
                "name": stable_id("pod_drill_customer", 20),
                "boundSection": DRILL_SECTION,
                "type": 1,
                "parameters": json.dumps(
                    [
                        {
                            "name": f"Param_{drill_filter_id}",
                            "boundFilter": drill_filter_id,
                            "fieldExpr": {
                                "Column": {
                                    "Expression": {"SourceRef": {"Entity": "dim_customer"}},
                                    "Property": "customer_id",
                                }
                            },
                        }
                    ]
                ),
            }
        ],
        "resourcePackages": [
            {
                "resourcePackage": {
                    "disabled": False,
                    "items": [{"name": theme_filename, "path": theme_filename, "type": 202}],
                    "name": "RegisteredResources",
                    "type": 1,
                }
            }
        ],
        "sections": sections,
    }
    (rp_dir / "report.json").write_text(json.dumps(report_obj, indent=2), encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--export-folder-path",
        default=str(SAMPLE_DATA_DIR),
        help="Path parameter written into expressions.tmdl ExportFolderPath",
    )
    args = parser.parse_args()

    ml_rows = export_ml_models_csv()
    theme = build_theme_json()
    THEME_DIR.mkdir(parents=True, exist_ok=True)
    (THEME_DIR / "PredictIQ_Enterprise_Theme.json").write_text(json.dumps(theme, indent=2), encoding="utf-8")

    (POWERBI_DIR / f"{PBIP_NAME}.pbip").write_text(
        json.dumps(
            {
                "$schema": "https://developer.microsoft.com/json-schemas/fabric/pbip/pbipProperties/1.0.0/schema.json",
                "version": "1.0",
                "artifacts": [{"report": {"path": f"{PBIP_NAME}.Report"}}],
                "settings": {"enableAutoRecovery": True},
            },
            indent=2,
        ),
        encoding="utf-8",
    )

    sm_dir = POWERBI_DIR / f"{PBIP_NAME}.SemanticModel"
    rp_dir = POWERBI_DIR / f"{PBIP_NAME}.Report"
    if sm_dir.exists():
        shutil.rmtree(sm_dir)
    if rp_dir.exists():
        shutil.rmtree(rp_dir)

    write_semantic_model(sm_dir, args.export_folder_path)
    write_report(rp_dir, theme)
    print(f"Generated {PBIP_NAME}.pbip (+ SemanticModel, Report, Theme, fact_ml_models={ml_rows} rows) at {POWERBI_DIR}")


if __name__ == "__main__":
    main()
