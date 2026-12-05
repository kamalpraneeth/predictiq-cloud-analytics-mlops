"""Reproducible synthetic business dataset generators with configurable size and seed."""

from datetime import date, datetime, timedelta, timezone
from typing import Callable, Dict, Optional

import numpy as np
import pandas as pd

DEFAULT_REFERENCE_END_DATE = date(2026, 12, 4)
DEFAULT_REFERENCE_UTC = datetime(2026, 12, 4, 12, 0, tzinfo=timezone.utc)

CATEGORIES = [
    "Cloud Infrastructure",
    "Enterprise SaaS",
    "Data Hardware",
    "Analytics Modules",
    "Security Suites",
]

REGIONS = ["North America", "Europe", "Asia Pacific", "Latin America"]

PRODUCT_CATALOG = [
    ("PRD-101", "PredictCloud Compute Node", "Cloud Infrastructure", 1250.0, 710.0),
    ("PRD-102", "EdgeStream Storage Array", "Cloud Infrastructure", 890.0, 480.0),
    ("PRD-103", "Enterprise BI Suite Seat", "Enterprise SaaS", 420.0, 110.0),
    ("PRD-104", "AutoML Pipeline License", "Enterprise SaaS", 680.0, 180.0),
    ("PRD-105", "Neural Accelerator Card", "Data Hardware", 1650.0, 1080.0),
    ("PRD-106", "Telemetry Gateway Appliance", "Data Hardware", 540.0, 310.0),
    ("PRD-107", "ForecastPro Add-on", "Analytics Modules", 310.0, 85.0),
    ("PRD-108", "ChurnGuard Risk Pack", "Analytics Modules", 390.0, 95.0),
    ("PRD-109", "ZeroTrust IAM Shield", "Security Suites", 520.0, 150.0),
    ("PRD-110", "AnomalyWatch SIEM Core", "Security Suites", 760.0, 230.0),
]

PAYMENT_METHODS = ["Corporate Card", "ACH Wire", "Enterprise Invoice", "Cloud Marketplace"]


def generate_retail_transactions(
    n_days: int = 400,
    seed: int = 42,
    inject_dirty_records: bool = True,
    reference_end_date: Optional[date] = None,
) -> pd.DataFrame:
    """Generate reproducible synthetic B2B retail/SaaS order transactions."""
    rng = np.random.default_rng(seed)
    end_date = reference_end_date or DEFAULT_REFERENCE_END_DATE
    start_date = end_date - timedelta(days=n_days - 1)

    rows = []
    tx_counter = 10000
    customer_pool = [f"CUST-{i:04d}" for i in range(1, 261)]

    for day_idx in range(n_days):
        current_date = start_date + timedelta(days=day_idx)
        trend_factor = 1.0 + 0.35 * (day_idx / max(n_days, 1))
        weekday_factor = 1.16 if current_date.weekday() < 5 else 0.72
        month_end_factor = 1.24 if current_date.day >= 25 else 1.0
        expected_orders = 8.5 * trend_factor * weekday_factor * month_end_factor
        daily_orders = max(3, int(rng.poisson(expected_orders)))

        for _ in range(daily_orders):
            tx_counter += 1
            prod_idx = int(
                rng.choice(
                    len(PRODUCT_CATALOG),
                    p=[0.14, 0.10, 0.15, 0.12, 0.08, 0.07, 0.11, 0.09, 0.08, 0.06],
                )
            )
            prod_id, prod_name, category, unit_price, unit_cost = PRODUCT_CATALOG[prod_idx]
            region = str(rng.choice(REGIONS, p=[0.42, 0.28, 0.20, 0.10]))
            customer_id = str(rng.choice(customer_pool))
            quantity = int(rng.choice([1, 2, 3, 4, 5, 8], p=[0.38, 0.25, 0.15, 0.10, 0.07, 0.05]))
            discount_pct = float(rng.choice([0.0, 5.0, 10.0, 15.0], p=[0.55, 0.22, 0.15, 0.08]))
            gross = unit_price * quantity
            revenue = round(gross * (1.0 - discount_pct / 100.0), 2)
            cost = round(unit_cost * quantity, 2)
            profit = round(revenue - cost, 2)
            payment_method = str(rng.choice(PAYMENT_METHODS, p=[0.35, 0.30, 0.25, 0.10]))

            rows.append(
                {
                    "order_id": f"ORD-{tx_counter}",
                    "customer_id": customer_id,
                    "order_date": current_date.isoformat(),
                    "product_id": prod_id,
                    "product": prod_name,
                    "category": category,
                    "region": region,
                    "quantity": quantity,
                    "unit_price": unit_price,
                    "discount_pct": discount_pct,
                    "revenue": revenue,
                    "cost": cost,
                    "profit": profit,
                    "payment_method": payment_method,
                }
            )

    df = pd.DataFrame(rows)

    if inject_dirty_records and len(df) > 100:
        idx_reg = rng.choice(df.index, size=max(5, int(len(df) * 0.01)), replace=False)
        df.loc[idx_reg, "region"] = np.nan

        idx_disc = rng.choice(df.index, size=max(5, int(len(df) * 0.015)), replace=False)
        df.loc[idx_disc, "discount_pct"] = np.nan

        idx_out = rng.choice(df.index, size=max(4, int(len(df) * 0.008)), replace=False)
        df.loc[idx_out, "quantity"] = 32
        df.loc[idx_out, "revenue"] = df.loc[idx_out, "unit_price"] * 32.0
        df.loc[idx_out, "profit"] = df.loc[idx_out, "revenue"] * 0.52

        dup_sample = df.sample(n=max(4, int(len(df) * 0.008)), random_state=seed)
        df = pd.concat([df, dup_sample], ignore_index=True)

    return df


def generate_customer_churn(
    n_customers: int = 1200, seed: int = 42, inject_dirty_records: bool = True
) -> pd.DataFrame:
    """Generate reproducible synthetic customer churn cohort."""
    rng = np.random.default_rng(seed)

    customer_ids = [f"CUST-{i:04d}" for i in range(1, n_customers + 1)]
    regions = rng.choice(REGIONS, size=n_customers, p=[0.40, 0.28, 0.22, 0.10])
    plan_tiers = rng.choice(["Starter", "Growth", "Enterprise"], size=n_customers, p=[0.38, 0.40, 0.22])
    contract_types = rng.choice(
        ["Month-to-Month", "One Year", "Two Year"], size=n_customers, p=[0.48, 0.30, 0.22]
    )
    payment_methods = rng.choice(
        ["Electronic Check", "Credit Card", "Bank Transfer", "Auto ACH"],
        size=n_customers,
        p=[0.32, 0.28, 0.22, 0.18],
    )
    tenure_months = rng.integers(1, 61, size=n_customers)

    tier_base = np.where(
        plan_tiers == "Starter",
        49.0,
        np.where(plan_tiers == "Growth", 149.0, 420.0),
    )
    monthly_charges = np.round(tier_base + rng.normal(0, 18.0, size=n_customers), 2)
    monthly_charges = np.clip(monthly_charges, 25.0, 950.0)
    total_charges = np.round(
        monthly_charges * tenure_months * rng.uniform(0.92, 1.05, size=n_customers), 2
    )

    support_tickets = rng.poisson(2.1, size=n_customers)
    login_frequency_30d = np.clip(rng.poisson(14, size=n_customers), 0, 45)
    payment_delay_days = np.clip(rng.exponential(3.2, size=n_customers).astype(int), 0, 45)
    auto_pay = rng.choice([True, False], size=n_customers, p=[0.68, 0.32])

    logit = (
        -1.35
        + np.where(contract_types == "Month-to-Month", 1.25, 0.0)
        + np.where(contract_types == "Two Year", -1.10, 0.0)
        + 0.34 * support_tickets
        - 0.075 * login_frequency_30d
        + 0.09 * payment_delay_days
        - 0.035 * tenure_months
        + 0.0025 * monthly_charges
        + np.where(~auto_pay, 0.55, -0.25)
        + rng.normal(0, 0.35, size=n_customers)
    )
    probs = 1.0 / (1.0 + np.exp(-logit))
    churned = (rng.uniform(0, 1, size=n_customers) < probs).astype(int)

    df = pd.DataFrame(
        {
            "customer_id": customer_ids,
            "region": regions,
            "plan_tier": plan_tiers,
            "contract_type": contract_types,
            "payment_method": payment_methods,
            "tenure_months": tenure_months,
            "monthly_charges": monthly_charges,
            "total_charges": total_charges,
            "support_tickets": support_tickets,
            "login_frequency_30d": login_frequency_30d,
            "payment_delay_days": payment_delay_days,
            "auto_pay": auto_pay,
            "churned": churned,
        }
    )

    if inject_dirty_records and len(df) > 50:
        idx_na = rng.choice(df.index, size=max(5, int(len(df) * 0.015)), replace=False)
        df.loc[idx_na, "total_charges"] = np.nan
        idx_na2 = rng.choice(df.index, size=max(4, int(len(df) * 0.01)), replace=False)
        df.loc[idx_na2, "region"] = np.nan
        dup_sample = df.sample(n=max(3, int(len(df) * 0.008)), random_state=seed)
        df = pd.concat([df, dup_sample], ignore_index=True)

    return df


def generate_anomaly_transactions(
    n_rows: int = 1000,
    seed: int = 42,
    inject_dirty_records: bool = True,
    reference_utc: Optional[datetime] = None,
) -> pd.DataFrame:
    """Generate reproducible synthetic transaction telemetry with labeled evaluation anomalies."""
    rng = np.random.default_rng(seed)
    now = reference_utc or DEFAULT_REFERENCE_UTC

    n_anomalies = max(25, int(n_rows * 0.045))
    is_anom = np.array([0] * (n_rows - n_anomalies) + [1] * n_anomalies)
    rng.shuffle(is_anom)

    amounts = np.where(
        is_anom == 0,
        np.round(rng.lognormal(mean=5.8, sigma=0.55, size=n_rows), 2),
        np.round(rng.uniform(4200.0, 14500.0, size=n_rows), 2),
    )
    quantities = np.where(
        is_anom == 0,
        rng.integers(1, 7, size=n_rows),
        rng.integers(12, 48, size=n_rows),
    )
    hours = np.where(
        is_anom == 0,
        rng.integers(8, 21, size=n_rows),
        rng.choice([0, 1, 2, 3, 4, 23], size=n_rows),
    )
    velocity_24h = np.where(
        is_anom == 0,
        rng.poisson(1.4, size=n_rows) + 1,
        rng.integers(7, 22, size=n_rows),
    )
    distance_km = np.where(
        is_anom == 0,
        np.round(rng.exponential(22.0, size=n_rows), 2),
        np.round(rng.uniform(850.0, 4800.0, size=n_rows), 2),
    )

    timestamps = [
        (now - timedelta(hours=int(rng.integers(1, 24 * 60))))
        .replace(hour=int(hours[i]), minute=int(rng.integers(0, 60)), second=0, microsecond=0)
        .isoformat()
        for i in range(n_rows)
    ]

    df = pd.DataFrame(
        {
            "transaction_id": [f"ANM-{10000 + i}" for i in range(n_rows)],
            "timestamp": timestamps,
            "customer_id": [f"CUST-{int(rng.integers(1, 261)):04d}" for _ in range(n_rows)],
            "category": rng.choice(CATEGORIES, size=n_rows),
            "region": rng.choice(REGIONS, size=n_rows),
            "amount": amounts,
            "quantity": quantities,
            "hour_of_day": hours,
            "velocity_24h": velocity_24h,
            "distance_from_home_km": distance_km,
            "ground_truth_anomaly": is_anom,
        }
    )

    if inject_dirty_records and len(df) > 50:
        idx_na = rng.choice(df.index, size=max(4, int(len(df) * 0.01)), replace=False)
        df.loc[idx_na, "distance_from_home_km"] = np.nan

    return df


SYNTHETIC_GENERATORS: Dict[str, Callable[..., pd.DataFrame]] = {
    "retail_transactions": generate_retail_transactions,
    "customer_churn": generate_customer_churn,
    "anomaly_transactions": generate_anomaly_transactions,
}
