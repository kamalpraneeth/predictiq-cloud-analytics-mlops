"""Verify PredictIQ Power BI Project (.pbip), TMDL semantic model, 5-page report, and theme JSON."""

import json
from pathlib import Path
import re

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
POWERBI_DIR = ROOT / "powerbi"
PBIP_FILE = POWERBI_DIR / "PredictIQ_Enterprise_Analytics.pbip"
SM_DEF_DIR = POWERBI_DIR / "PredictIQ_Enterprise_Analytics.SemanticModel" / "definition"
REPORT_FILE = POWERBI_DIR / "PredictIQ_Enterprise_Analytics.Report" / "report.json"
THEME_FILE = POWERBI_DIR / "themes" / "PredictIQ_Enterprise_Theme.json"
SAMPLE_DATA_DIR = POWERBI_DIR / "sample_data"


def test_powerbi_project_files_and_theme_tokens():
    assert PBIP_FILE.exists()
    pbip = json.loads(PBIP_FILE.read_text(encoding="utf-8"))
    assert pbip["artifacts"][0]["report"]["path"] == "PredictIQ_Enterprise_Analytics.Report"

    assert THEME_FILE.exists()
    theme = json.loads(THEME_FILE.read_text(encoding="utf-8"))
    assert theme["background"] == "#F8FAFC"
    assert theme["foreground"] == "#1E293B"
    assert theme["good"] == "#16A34A"
    assert theme["bad"] == "#DC2626"
    assert "#2563EB" in theme["dataColors"]
    assert "#14B8A6" in theme["dataColors"]


def test_powerbi_tmdl_star_schema_and_date_table():
    tables_dir = SM_DEF_DIR / "tables"
    expected_tables = {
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
    }
    actual_tables = {p.stem for p in tables_dir.glob("*.tmdl")}
    assert expected_tables.issubset(actual_tables)

    dim_date_tmdl = (tables_dir / "dim_date.tmdl").read_text(encoding="utf-8")
    assert "dataCategory: Time" in dim_date_tmdl
    assert re.search(r"column full_date\s+dataType: dateTime\s+formatString: yyyy-MM-dd\s+isKey", dim_date_tmdl)

    rels = (SM_DEF_DIR / "relationships.tmdl").read_text(encoding="utf-8")
    assert "fromColumn: fact_sales.date_key" in rels
    assert "toColumn: dim_date.date_key" in rels
    assert "fromColumn: fact_churn_predictions.customer_id" in rels
    assert "fromColumn: dim_customer.region_key" in rels
    assert "isActive: false" in rels

    # All 10 CSV files must exist and be non-empty
    for tname in expected_tables - {"_Measures"}:
        csv_path = SAMPLE_DATA_DIR / f"{tname}.csv"
        assert csv_path.exists(), f"Missing CSV export: {csv_path}"
        df = pd.read_csv(csv_path)
        assert len(df) > 0, f"Empty CSV export: {csv_path}"


def test_powerbi_report_five_pages_references_and_bounds():
    tables_dir = SM_DEF_DIR / "tables"
    entities = {}
    for f in tables_dir.glob("*.tmdl"):
        txt = f.read_text(encoding="utf-8")
        cols = set(re.findall(r"^\tcolumn\s+([^\s=]+)", txt, re.M))
        meas = set(re.findall(r"^\tmeasure\s+'([^']+)'", txt, re.M))
        entities[f.stem] = {"cols": cols, "meas": meas}

    rp = json.loads(REPORT_FILE.read_text(encoding="utf-8"))
    rcfg = json.loads(rp["config"])
    bookmarks = {b["name"] for b in rcfg["bookmarks"]}
    sec_names = {s["name"] for s in rp["sections"]}

    visible_pages = [
        s for s in rp["sections"] if json.loads(s.get("config", "{}")).get("visibility", 0) == 0
    ]
    assert [s["displayName"] for s in visible_pages] == [
        "Executive Overview",
        "Sales Analytics",
        "Customer Analytics",
        "Regional & Product",
        "Predictive Intelligence",
    ]
    assert "ReportSectionTooltip" in sec_names
    assert "ReportSectionDrillCustomer" in sec_names
    pods = rp.get("pods", [])
    assert any(p.get("boundSection") == "ReportSectionDrillCustomer" and p.get("type") == 1 for p in pods)

    for s in rp["sections"]:
        width, height = s["width"], s["height"]
        content_boxes = []
        for vc in s["visualContainers"]:
            cfg = json.loads(vc["config"])
            name = cfg["name"]
            x, y, w, h = vc["x"], vc["y"], vc["width"], vc["height"]
            assert 0 <= x and 0 <= y and x + w <= width and y + h <= height, f"{s['name']}/{name} out of bounds"

            sv = cfg["singleVisual"]
            pq = sv.get("prototypeQuery", {})
            alias_map = {fr["Name"]: fr["Entity"] for fr in pq.get("From", [])}
            for sel in pq.get("Select", []):
                if "Column" in sel:
                    ent = alias_map[sel["Column"]["Expression"]["SourceRef"]["Source"]]
                    prop = sel["Column"]["Property"]
                    assert prop in entities[ent]["cols"], f"{name}: missing column {ent}.{prop}"
                elif "Measure" in sel:
                    ent = alias_map[sel["Measure"]["Expression"]["SourceRef"]["Source"]]
                    prop = sel["Measure"]["Property"]
                    assert prop in entities[ent]["meas"], f"{name}: missing measure {ent}.{prop}"
                elif "Aggregation" in sel:
                    col_expr = sel["Aggregation"]["Expression"]["Column"]
                    ent = alias_map[col_expr["Expression"]["SourceRef"]["Source"]]
                    prop = col_expr["Property"]
                    assert prop in entities[ent]["cols"], f"{name}: missing agg column {ent}.{prop}"

            for vl in sv.get("vcObjects", {}).get("visualLink", []):
                props = vl.get("properties", {})
                ltype = props.get("type", {}).get("expr", {}).get("Literal", {}).get("Value", "")
                if ltype == "'PageNavigation'":
                    assert props["navigationSection"]["expr"]["Literal"]["Value"].strip("'") in sec_names
                elif ltype == "'Bookmark'":
                    assert props["bookmark"]["expr"]["Literal"]["Value"].strip("'") in bookmarks

            is_chrome_overlay = (
                name.endswith("_rail")
                or name.endswith("_hdr_bg")
                or name.endswith("_bar")
                or "_nav_" in name
                or "_reset_" in name
                or "_back" in name
            )
            if not is_chrome_overlay:
                content_boxes.append((name, x, y, x + w, y + h))

        for i in range(len(content_boxes)):
            n1, x1a, y1a, x1b, y1b = content_boxes[i]
            for j in range(i + 1, len(content_boxes)):
                n2, x2a, y2a, x2b, y2b = content_boxes[j]
                assert not (x1a < x2b and x2a < x1b and y1a < y2b and y2a < y1b), (
                    f"{s['name']} overlap: {n1} vs {n2}"
                )
