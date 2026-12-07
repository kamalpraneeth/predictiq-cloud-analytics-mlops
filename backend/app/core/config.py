"""Centralized runtime settings loaded from environment variables."""

import os
from datetime import date
from functools import lru_cache
from pathlib import Path
from typing import List, Optional

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


def _detect_project_root() -> Path:
    here = Path(__file__).resolve()
    candidate = here.parents[3]
    if (candidate / "backend").exists() or (candidate / ".env.example").exists():
        return candidate
    return Path.cwd()


PROJECT_ROOT = _detect_project_root()


_DEFAULT_DEV_SECRET = "predictiq-local-dev-secret-key-change-in-production-32chars"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(PROJECT_ROOT / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    APP_NAME: str = "PredictIQ"
    APP_ENV: str = "development"
    DEBUG: bool = True
    API_V1_PREFIX: str = "/api/v1"
    LOG_LEVEL: str = "INFO"

    # Security & Rate Limiting
    SECRET_KEY: str = Field(default=_DEFAULT_DEV_SECRET)
    ENABLE_DEMO_ACCOUNTS: bool = True
    ENABLE_PUBLIC_DEMO: bool = True
    ALLOW_PUBLIC_REGISTRATION: bool = False
    REQUIRE_EMAIL_VERIFICATION: bool = False
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7
    MAX_FAILED_LOGIN_ATTEMPTS: int = 5
    ACCOUNT_LOCKOUT_MINUTES: int = 15
    AUTH_RATE_LIMIT_MAX_ATTEMPTS: int = 20
    AUTH_RATE_LIMIT_WINDOW_SECONDS: int = 60
    INFERENCE_RATE_LIMIT_MAX_ATTEMPTS: int = 60
    ASSISTANT_RATE_LIMIT_MAX_ATTEMPTS: int = 12
    DEMO_ASSISTANT_RATE_LIMIT_MAX_ATTEMPTS: int = 8
    DEMO_ASSISTANT_HOURLY_LIMIT: int = 40
    MAX_CONCURRENT_HEAVY_REQUESTS: int = 4
    REPORTING_CUTOFF_DATE: Optional[str] = None
    TRUSTED_HOSTS: str = "*"
    SERVE_FRONTEND_SPA: bool = False
    APP_VERSION: str = "2.0.1"

    # Optional Free Email Delivery (SMTP or Resend Free Tier)
    SMTP_HOST: str = ""
    SMTP_PORT: int = 587
    SMTP_USER: str = ""
    SMTP_PASSWORD: str = ""
    SMTP_FROM_EMAIL: str = "no-reply@predictiq.ai"
    RESEND_API_KEY: str = ""
    PUBLIC_APP_URL: str = "https://predictiq-cloud-analytics.onrender.com"

    # Database (Pooled URL for app traffic; optional DIRECT_URL for Alembic/DDL on Neon)
    DATABASE_URL: str = f"sqlite:///{(PROJECT_ROOT / 'data' / 'predictiq.db').as_posix()}"
    DIRECT_URL: Optional[str] = None

    # CORS
    CORS_ORIGINS: str = (
        "http://localhost:5173,http://127.0.0.1:5173,"
        "http://localhost:3000,http://127.0.0.1:3000"
    )

    # Storage
    STORAGE_BACKEND: str = "local"
    LOCAL_DATA_DIR: str = str(PROJECT_ROOT / "data")
    MAX_UPLOAD_SIZE_MB: int = 25

    # Optional AWS S3 / S3-Compatible (Neon Object Storage, LocalStack, MinIO)
    AWS_REGION: str = "us-east-2"
    AWS_S3_BUCKET: str = ""
    AWS_S3_ENDPOINT_URL: str = ""
    AWS_ENDPOINT_URL_S3: str = ""
    AWS_ACCESS_KEY_ID: str = ""
    AWS_SECRET_ACCESS_KEY: str = ""
    S3_FORCE_PATH_STYLE: bool = True

    # MLOps - MLflow
    MLFLOW_TRACKING_URI: str = (
        f"sqlite:///{(PROJECT_ROOT / 'data' / 'mlflow.db').as_posix()}"
    )
    MLFLOW_ARTIFACT_ROOT: str = str(PROJECT_ROOT / "mlartifacts")
    MLFLOW_EXPERIMENT_NAME: str = "PredictIQ-Enterprise-Models"

    # Monitoring
    DRIFT_SHARE_THRESHOLD: float = 0.30
    PSI_THRESHOLD: float = 0.20
    PERFORMANCE_DROP_THRESHOLD: float = 0.05

    # Scheduler
    SCHEDULER_ENABLED: bool = True
    SCHEDULED_ETL_INTERVAL_MINUTES: int = 0
    SCHEDULED_MONITORING_INTERVAL_MINUTES: int = 0

    # Generative AI & RAG Provider Abstraction
    LLM_PROVIDER: str = "auto"  # auto | ollama | openai_compatible | fallback
    LLM_BASE_URL: str = ""
    LLM_API_KEY: str = ""
    LLM_MODEL: str = ""
    LLM_EMBEDDING_MODEL: str = ""
    LLM_TIMEOUT_SECONDS: int = 20
    OLLAMA_ENABLED: bool = True
    OLLAMA_BASE_URL: str = "http://localhost:11434"
    OLLAMA_MODEL: str = "llama3.2:1b"
    OLLAMA_EMBEDDING_MODEL: str = "nomic-embed-text"
    OLLAMA_TIMEOUT_SECONDS: int = 20

    # OpenTelemetry Observability
    OTEL_ENABLED: bool = False
    OTEL_SERVICE_NAME: str = "predictiq-api"
    OTEL_EXPORTER_OTLP_ENDPOINT: str = ""

    @model_validator(mode="after")
    def _validate_production_security(self) -> "Settings":
        if self.APP_ENV.lower() == "production":
            if self.SECRET_KEY == _DEFAULT_DEV_SECRET or len(self.SECRET_KEY.strip()) < 32:
                raise ValueError(
                    "Production APP_ENV requires overriding SECRET_KEY with a strong >=32-character secret."
                )
        return self

    @property
    def demo_accounts_enabled(self) -> bool:
        return self.APP_ENV.lower() in ("development", "local", "test") and self.ENABLE_DEMO_ACCOUNTS

    @property
    def public_demo_enabled(self) -> bool:
        return bool(self.ENABLE_PUBLIC_DEMO)

    @property
    def self_registration_enabled(self) -> bool:
        return (
            self.APP_ENV.lower() in ("development", "local", "test")
            or bool(self.ALLOW_PUBLIC_REGISTRATION)
        )

    @property
    def reporting_cutoff_date_parsed(self) -> Optional[date]:
        if not self.REPORTING_CUTOFF_DATE or not str(self.REPORTING_CUTOFF_DATE).strip():
            return None
        return date.fromisoformat(str(self.REPORTING_CUTOFF_DATE).strip())

    @property
    def cors_origins_list(self) -> List[str]:
        origins = [o.strip() for o in self.CORS_ORIGINS.split(",") if o.strip()]
        render_url = os.getenv("RENDER_EXTERNAL_URL", "").strip().rstrip("/")
        if render_url.startswith("https://") and render_url not in origins:
            origins.append(render_url)
        return origins

    @property
    def data_dir_path(self) -> Path:
        p = Path(self.LOCAL_DATA_DIR)
        if not p.is_absolute():
            p = PROJECT_ROOT / p
        return p

    @property
    def storage_endpoint_url(self) -> str:
        return (self.AWS_S3_ENDPOINT_URL or self.AWS_ENDPOINT_URL_S3 or "").strip()

    @property
    def max_upload_bytes(self) -> int:
        return self.MAX_UPLOAD_SIZE_MB * 1024 * 1024


@lru_cache
def get_settings() -> Settings:
    settings = Settings()
    for sub in ("raw", "processed", "synthetic", "models", "exports"):
        (settings.data_dir_path / sub).mkdir(parents=True, exist_ok=True)
    if not settings.MLFLOW_ARTIFACT_ROOT.startswith(("s3://", "gs://", "http://", "https://")):
        Path(settings.MLFLOW_ARTIFACT_ROOT).mkdir(parents=True, exist_ok=True)
    return settings
