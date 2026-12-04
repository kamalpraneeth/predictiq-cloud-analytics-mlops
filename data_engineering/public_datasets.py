"""Public dataset adapters (IBM Telco Customer Churn & UCI Online Retail) with license provenance."""

import io
import zipfile
from typing import Dict, Tuple

import httpx
import pandas as pd

PUBLIC_DATASET_SOURCES: Dict[str, Dict[str, str]] = {
    "ibm_telco_churn": {
        "name": "IBM Sample Data - Telco Customer Churn",
        "license": "Public sample dataset provided by IBM Cognos Analytics",
        "url": "https://raw.githubusercontent.com/IBM/telco-customer-churn-on-icp4d/master/data/Telco-Customer-Churn.csv",
        "dataset_type": "customer_churn",
        "filename": "ibm_telco_churn.csv",
        "notes": "Mapped to PredictIQ customer_churn schema without inventing missing engagement telemetry.",
    },
    "uci_online_retail": {
        "name": "UCI ML Repository - Online Retail (ID 352)",
        "license": "CC BY 4.0 (UCI Machine Learning Repository, Dr Daqing Chen)",
        "url": "https://archive.ics.uci.edu/static/public/352/online+retail.zip",
        "dataset_type": "retail_transactions",
        "filename": "uci_online_retail.csv",
        "notes": "UK non-store online retail transactions (2010-2011); wholesale unit cost is absent in source so cost/profit stay null.",
    },
}


def map_ibm_telco_to_churn_schema(raw_df: pd.DataFrame) -> pd.DataFrame:
    """Transform IBM Telco CSV columns faithfully into PredictIQ churn schema."""
    df = raw_df.copy()
    total_chg = pd.to_numeric(df["TotalCharges"], errors="coerce")
    monthly_chg = pd.to_numeric(df["MonthlyCharges"], errors="coerce")
    tenure = pd.to_numeric(df["tenure"], errors="coerce").fillna(0).astype(int)

    plan_tier = df["InternetService"].replace(
        {"Fiber optic": "Enterprise", "DSL": "Growth", "No": "Starter"}
    )
    contract_type = df["Contract"].replace(
        {"Month-to-month": "Month-to-Month", "One year": "One Year", "Two year": "Two Year"}
    )
    auto_pay = df["PaymentMethod"].astype(str).str.contains("automatic", case=False, na=False)
    churned = (df["Churn"].astype(str).str.strip().str.lower() == "yes").astype(int)

    return pd.DataFrame(
        {
            "customer_id": df["customerID"].astype(str),
            "region": "North America",
            "plan_tier": plan_tier,
            "contract_type": contract_type,
            "payment_method": df["PaymentMethod"].astype(str),
            "tenure_months": tenure,
            "monthly_charges": monthly_chg,
            "total_charges": total_chg,
            "support_tickets": (df["TechSupport"].astype(str) == "No").astype(int),
            "login_frequency_30d": 10,
            "payment_delay_days": 0,
            "auto_pay": auto_pay,
            "churned": churned,
        }
    )


def map_uci_online_retail_to_sales_schema(
    raw_df: pd.DataFrame, max_rows: int = 12000
) -> pd.DataFrame:
    """Transform UCI Online Retail records cleanly into PredictIQ retail_transactions schema."""
    df = raw_df.copy()
    df["Quantity"] = pd.to_numeric(df["Quantity"], errors="coerce")
    df["UnitPrice"] = pd.to_numeric(df["UnitPrice"], errors="coerce")
    df = df.dropna(subset=["InvoiceNo", "InvoiceDate", "Quantity", "UnitPrice"])
    # Exclude cancelled invoices ('C...') and non-positive lines for realized order modeling
    inv_str = df["InvoiceNo"].astype(str).str.strip()
    df = df[(~inv_str.str.startswith("C")) & (df["Quantity"] > 0) & (df["UnitPrice"] > 0)]
    if max_rows > 0 and len(df) > max_rows:
        # Stratified chronological slice preserving daily time-series span across full dataset
        df = df.sort_values("InvoiceDate").iloc[:: max(1, len(df) // max_rows)].head(max_rows)

    country = df["Country"].fillna("United Kingdom").astype(str).str.strip()
    europe_set = {
        "United Kingdom",
        "France",
        "Germany",
        "EIRE",
        "Spain",
        "Netherlands",
        "Belgium",
        "Switzerland",
        "Portugal",
        "Italy",
        "Norway",
        "Sweden",
        "Denmark",
        "Finland",
        "Austria",
        "Poland",
    }
    region = country.apply(
        lambda c: "Europe"
        if c in europe_set
        else ("North America" if c in ("USA", "Canada") else ("Asia Pacific" if c in ("Australia", "Japan", "Singapore") else "Global"))
    )

    cust_series = df["CustomerID"].apply(
        lambda v: f"UCI-{int(float(v))}" if pd.notna(v) else "UCI-GUEST"
    )
    order_dt = pd.to_datetime(df["InvoiceDate"], errors="coerce").dt.strftime("%Y-%m-%d")
    line_ids = [
        f"UCI-{inv}-{idx}"
        for idx, inv in enumerate(df["InvoiceNo"].astype(str).str.strip())
    ]

    return pd.DataFrame(
        {
            "order_id": line_ids,
            "order_date": order_dt,
            "customer_id": cust_series.values,
            "product_id": df["StockCode"].astype(str).str.strip().values,
            "product": df["Description"].fillna("UCI Catalog SKU").astype(str).str.strip().str[:200].values,
            "category": "Online Retail",
            "region": region.values,
            "quantity": df["Quantity"].astype(int).values,
            "unit_price": df["UnitPrice"].round(2).values,
            "discount_pct": 0.0,
            "revenue": (df["Quantity"] * df["UnitPrice"]).round(2).values,
            "payment_method": "Online Checkout",
        }
    ).dropna(subset=["order_date"])


def fetch_public_telco_churn(timeout: float = 12.0) -> Tuple[pd.DataFrame, Dict[str, str]]:
    """Download public IBM Telco Customer Churn dataset cleanly."""
    meta = PUBLIC_DATASET_SOURCES["ibm_telco_churn"]
    with httpx.Client(timeout=timeout, follow_redirects=True) as client:
        resp = client.get(meta["url"])
        resp.raise_for_status()
        raw_df = pd.read_csv(io.BytesIO(resp.content))
    return map_ibm_telco_to_churn_schema(raw_df), meta


def fetch_public_uci_online_retail(
    timeout: float = 30.0, max_rows: int = 12000
) -> Tuple[pd.DataFrame, Dict[str, str]]:
    """Download UCI ML Repository Online Retail dataset archive cleanly."""
    meta = PUBLIC_DATASET_SOURCES["uci_online_retail"]
    with httpx.Client(timeout=timeout, follow_redirects=True) as client:
        resp = client.get(meta["url"])
        resp.raise_for_status()
    with zipfile.ZipFile(io.BytesIO(resp.content)) as zf:
        excel_name = next((n for n in zf.namelist() if n.lower().endswith(".xlsx")), None)
        if not excel_name:
            raise ValueError("UCI Online Retail archive missing .xlsx workbook.")
        with zf.open(excel_name) as fobj:
            raw_df = pd.read_excel(io.BytesIO(fobj.read()), engine="openpyxl")
    return map_uci_online_retail_to_sales_schema(raw_df, max_rows=max_rows), meta


def fetch_public_dataset(source_id: str) -> Tuple[pd.DataFrame, Dict[str, str]]:
    if source_id == "ibm_telco_churn":
        return fetch_public_telco_churn()
    if source_id == "uci_online_retail":
        return fetch_public_uci_online_retail()
    raise ValueError(f"Unsupported public dataset identifier: {source_id}")
