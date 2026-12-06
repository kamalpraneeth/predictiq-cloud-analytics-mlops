"""SQLAlchemy 2.0 engine, session factory, and declarative base."""

from pathlib import Path
from typing import Generator

from sqlalchemy import create_engine, event
from sqlalchemy.engine import Engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.core.config import get_settings


class Base(DeclarativeBase):
    """Declarative base for transactional and star-schema ORM models."""


def normalize_database_url(database_url: str) -> str:
    if database_url.startswith("postgres://"):
        return "postgresql://" + database_url[len("postgres://") :]
    return database_url


def _build_engine(database_url: str) -> Engine:
    database_url = normalize_database_url(database_url)
    is_sqlite = database_url.startswith("sqlite")
    if is_sqlite:
        if ":///" in database_url and ":memory:" not in database_url:
            db_path = Path(database_url.split(":///", 1)[1])
            db_path.parent.mkdir(parents=True, exist_ok=True)
        engine = create_engine(
            database_url,
            connect_args={"check_same_thread": False},
            pool_pre_ping=True,
        )

        @event.listens_for(engine, "connect")
        def _set_sqlite_pragmas(dbapi_connection, _connection_record):
            cursor = dbapi_connection.cursor()
            cursor.execute("PRAGMA foreign_keys=ON;")
            cursor.execute("PRAGMA journal_mode=WAL;")
            cursor.close()

        return engine

    kwargs = {
        "pool_pre_ping": True,
        "pool_recycle": 300,
        "pool_size": 5,
        "max_overflow": 10,
        "pool_timeout": 30,
        "connect_args": {"connect_timeout": 15},
    }
    if "+psycopg" not in database_url:
        # psycopg2 defaults to values_only; values_plus_batch accelerates batch UPDATEs over WAN
        kwargs["executemany_mode"] = "values_plus_batch"
        kwargs["executemany_batch_page_size"] = 500
    return create_engine(database_url, **kwargs)


def verify_database_connection_with_retry(max_attempts: int = 4, delay_sec: float = 1.5) -> bool:
    """Resilient cold-start DB check (handles Neon scale-to-zero compute wakeup cleanly)."""
    import time
    from sqlalchemy import text

    for attempt in range(1, max_attempts + 1):
        try:
            with engine.connect() as conn:
                conn.execute(text("SELECT 1"))
            return True
        except Exception:
            if attempt == max_attempts:
                return False
            time.sleep(delay_sec * attempt)
    return False


_settings = get_settings()
engine = _build_engine(_settings.DATABASE_URL)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
