"""Seed reproducible [SYNTHETIC DEMO] datasets and execute ETL into the Star Schema."""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT))

from app.core.database import Base, SessionLocal, engine  # noqa: E402
import app.models  # noqa: E402, F401
from app.models.dataset import Dataset  # noqa: E402
from app.models.user import User  # noqa: E402
from app.services.auth_service import ensure_demo_users  # noqa: E402
from app.services.dataset_service import create_synthetic_dataset  # noqa: E402
from app.services.etl_service import execute_etl_for_dataset  # noqa: E402


def main() -> None:
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        ensure_demo_users(db)
        analyst = db.query(User).filter(User.email == "analyst@predictiq.ai").first()
        for dtype in ("retail_transactions", "customer_churn", "anomaly_transactions"):
            existing = (
                db.query(Dataset)
                .filter(Dataset.dataset_type == dtype, Dataset.status == "cleaned")
                .first()
            )
            if existing:
                print(f"Skipping {dtype}: cleaned dataset #{existing.id} already exists.")
                continue
            ds = create_synthetic_dataset(db, dataset_type=dtype, user=analyst, seed=42)
            run = execute_etl_for_dataset(db, ds.id, user=analyst)
            print(
                f"Seeded {ds.name} (id={ds.id}): {run.rows_in}->{run.rows_out} rows, "
                f"quality {run.quality_score_before}%->{run.quality_score_after}%"
            )
    finally:
        db.close()


if __name__ == "__main__":
    main()
