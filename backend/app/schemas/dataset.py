"""Dataset ingestion, versioning, and ETL pipeline schemas."""

from datetime import datetime
from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, HttpUrl

DatasetType = Literal[
    "retail_transactions",
    "customer_churn",
    "anomaly_transactions",
    "custom",
]


class DatasetOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    dataset_type: str
    source_type: str
    is_synthetic: bool
    version: str
    parent_dataset_id: Optional[int] = None
    original_filename: str
    file_format: str
    row_count: int
    column_count: int
    file_size_bytes: int
    quality_score: Optional[float] = None
    quality_report_json: Optional[Dict[str, Any]] = None
    schema_columns_json: Optional[List[Dict[str, Any]]] = None
    status: str
    created_at: datetime
    updated_at: datetime


class DatasetPreviewOut(BaseModel):
    dataset_id: int
    name: str
    version_tag: str
    is_synthetic: bool
    version: str
    columns: List[str]
    rows: List[Dict[str, Any]]
    total_rows: int


class SyntheticGenerateRequest(BaseModel):
    dataset_type: Literal["retail_transactions", "customer_churn", "anomaly_transactions"]
    n_days: int = Field(default=400, ge=60, le=730)
    n_customers: int = Field(default=1200, ge=100, le=10000)
    n_rows: int = Field(default=1000, ge=100, le=10000)
    seed: int = Field(default=42, ge=0, le=999999)
    run_etl: bool = True


class RestApiIngestRequest(BaseModel):
    url: HttpUrl
    name: str = Field(..., min_length=2, max_length=120)
    dataset_type: DatasetType = "retail_transactions"
    run_etl: bool = True


class ETLRunOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    dataset_id: int
    dataset_name: Optional[str] = None
    trigger_mode: str
    load_mode: str
    status: str
    rows_in: int
    rows_out: int
    rows_inserted: int
    duplicates_removed: int
    missing_imputed: int
    outliers_flagged: int
    retry_count: int
    features_engineered: Optional[List[str]] = None
    quality_score_before: Optional[float] = None
    quality_score_after: Optional[float] = None
    duration_ms: Optional[float] = None
    lineage_json: Optional[Dict[str, Any]] = None
    steps_log_json: Optional[List[Dict[str, Any]]] = None
    error_message: Optional[str] = None
    started_at: datetime
    completed_at: Optional[datetime] = None


class ETLTriggerRequest(BaseModel):
    dataset_id: int = Field(..., gt=0)
    load_mode: Literal["incremental", "full"] = "incremental"
