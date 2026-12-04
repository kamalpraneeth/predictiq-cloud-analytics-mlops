"""Initialize PredictIQ database schema and safe local demonstration accounts."""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT))

from app.core.database import Base, SessionLocal, engine  # noqa: E402
import app.models  # noqa: E402, F401
from app.services.auth_service import ensure_demo_users  # noqa: E402


def main() -> None:
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        ensure_demo_users(db)
        print("Database initialized and local demo accounts verified.")
    finally:
        db.close()


if __name__ == "__main__":
    main()
