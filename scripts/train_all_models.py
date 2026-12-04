"""Train all 4 ML pipelines, run Evidently drift monitoring, and export Power BI sample tables."""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT))

from app.core.database import SessionLocal  # noqa: E402
from app.models.user import User  # noqa: E402
from app.services.monitoring_service import run_drift_monitoring  # noqa: E402
from app.services.report_service import build_powerbi_star_tables  # noqa: E402
from app.services.training_service import execute_training_sync  # noqa: E402


def main() -> None:
    db = SessionLocal()
    try:
        analyst = db.query(User).filter(User.email == "analyst@predictiq.ai").first()
        for task in (
            "churn_prediction",
            "sales_forecasting",
            "customer_segmentation",
            "anomaly_detection",
        ):
            runs = execute_training_sync(db, task_type=task, user=analyst)
            print(f"=== {task} ===")
            for r in runs:
                print(
                    f"  - {r.algorithm}: {r.primary_metric_name}={r.primary_metric_value} "
                    f"| champion={r.is_champion} | mlflow={r.mlflow_run_id} | metrics={r.metrics_json}"
                )

        rep = run_drift_monitoring(db, task_type="customer_churn", user=analyst)
        print(
            f"=== Evidently Drift ({rep.task_type}) === "
            f"drift_share={rep.drift_share:.2%}, avg_psi={rep.avg_psi}, retrain={rep.retraining_recommended}"
        )

        # Export Power BI sample CSVs & Excel workbook
        pbi_dir = ROOT / "powerbi" / "sample_data"
        pbi_dir.mkdir(parents=True, exist_ok=True)
        tables = build_powerbi_star_tables(db)
        for name, df in tables.items():
            df.to_csv(pbi_dir / f"{name}.csv", index=False)
        import pandas as pd

        with pd.ExcelWriter(pbi_dir / "predictiq_star_schema.xlsx", engine="openpyxl") as writer:
            for name, df in tables.items():
                (df if not df.empty else pd.DataFrame({"status": ["empty"]})).to_excel(
                    writer, sheet_name=name[:31], index=False
                )
        print(f"Exported {len(tables)} Power BI star-schema tables to {pbi_dir}")
    finally:
        db.close()


if __name__ == "__main__":
    main()
