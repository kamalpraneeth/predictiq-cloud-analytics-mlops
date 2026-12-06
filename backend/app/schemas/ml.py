"""Pydantic schemas for ML training, registry, rollback, monitoring, assistant, and settings."""

from datetime import datetime
from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field

TaskType = Literal[
    "sales_forecasting",
    "churn_prediction",
    "customer_segmentation",
    "anomaly_detection",
]


class TrainRequest(BaseModel):
    task_type: TaskType
    dataset_id: Optional[int] = None
    horizon_days: int = Field(default=30, ge=7, le=90)
    n_clusters: Optional[int] = Field(default=None, ge=3, le=6)
    contamination: float = Field(default=0.05, ge=0.01, le=0.25)
    high_risk_threshold: float = Field(default=0.65, ge=0.40, le=0.90)
    medium_risk_threshold: float = Field(default=0.35, ge=0.10, le=0.60)
    run_async: bool = False


class MLModelRunOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    job_id: str
    task_type: str
    algorithm: str
    dataset_id: Optional[int] = None
    dataset_version: Optional[str] = None
    status: str
    progress_pct: int
    mlflow_run_id: Optional[str] = None
    mlflow_experiment_id: Optional[str] = None
    artifact_path: Optional[str] = None
    artifact_sha256: Optional[str] = None
    artifact_storage_key: Optional[str] = None
    feature_set_version: Optional[str] = None
    lifecycle_stage: str = "candidate"
    promotion_gate_passed: bool = True
    promotion_gate_json: Optional[Dict[str, Any]] = None
    hpo_summary_json: Optional[Dict[str, Any]] = None
    hyperparameters_json: Optional[Dict[str, Any]] = None
    metrics_json: Optional[Dict[str, Any]] = None
    primary_metric_name: str
    primary_metric_value: Optional[float] = None
    feature_importance_json: Optional[Dict[str, Any]] = None
    extra_payload_json: Optional[Dict[str, Any]] = None
    is_champion: bool
    model_version: Optional[str] = None
    rolled_back_from_id: Optional[int] = None
    training_duration_sec: Optional[float] = None
    error_message: Optional[str] = None
    created_at: datetime
    completed_at: Optional[datetime] = None


class ChampionActionRequest(BaseModel):
    reason: Optional[str] = "Approved after holdout metric evaluation"
    force_override: bool = False


class ConceptDriftSample(BaseModel):
    predicted_prob: float = Field(..., ge=0.0, le=1.0)
    actual_label: int = Field(..., ge=0, le=1)


class ConceptDriftRequest(BaseModel):
    task_type: Literal["churn_prediction"] = "churn_prediction"
    samples: List[ConceptDriftSample] = Field(..., min_length=10, max_length=2000)


class AlertUpdateRequest(BaseModel):
    status: Literal["open", "acknowledged", "resolved"]


class SingleChurnPredictRequest(BaseModel):
    region: str = "North America"
    plan_tier: str = "Growth"
    contract_type: str = "Month-to-Month"
    payment_method: str = "Electronic Check"
    tenure_months: int = Field(..., ge=1, le=120)
    monthly_charges: float = Field(..., gt=0, le=10000)
    total_charges: Optional[float] = None
    support_tickets: int = Field(default=1, ge=0, le=100)
    login_frequency_30d: int = Field(default=12, ge=0, le=100)
    payment_delay_days: int = Field(default=0, ge=0, le=90)
    auto_pay: bool = True


class BatchChurnPredictRequest(BaseModel):
    records: List[SingleChurnPredictRequest] = Field(..., min_length=1, max_length=200)


class MonitoringRunRequest(BaseModel):
    task_type: Literal["retail_transactions", "customer_churn", "anomaly_transactions"] = "customer_churn"
    drift_threshold: Optional[float] = Field(default=None, ge=0.05, le=0.95)
    simulate_shift: bool = False


class MonitoringReportOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    task_type: str
    model_run_id: Optional[int] = None
    reference_rows: int
    current_rows: int
    dataset_drift_detected: bool
    drifted_features_count: int
    total_features_count: int
    drift_share: float
    drift_threshold: float
    avg_psi: float
    retraining_recommended: bool
    recommendation_reason: str
    feature_drift_json: Dict[str, Any]
    prediction_drift_json: Optional[Dict[str, Any]] = None
    performance_summary_json: Optional[Dict[str, Any]] = None
    created_at: datetime


class AssistantQueryRequest(BaseModel):
    question: str = Field(..., min_length=2, max_length=1500)
    use_ollama: bool = True
    conversation_id: Optional[str] = None
    include_sql: bool = True


class AssistantResponse(BaseModel):
    answer: str
    engine: str
    provider: str = "deterministic_fallback"
    model: Optional[str] = None
    is_real_llm: bool = False
    deployment_scope: str = "safe_fallback"
    ollama_available: bool
    conversation_id: Optional[str] = None
    tools_used: List[str]
    citations: List[Dict[str, Any]] = Field(default_factory=list)
    sql_executed: Optional[str] = None
    sql_results: List[Dict[str, Any]] = Field(default_factory=list)
    hallucination_eval: Optional[Dict[str, Any]] = None
    latency_ms: Optional[float] = None
    token_usage: Optional[Dict[str, Any]] = None
    grounded_data: Dict[str, Any]
    suggested_questions: List[str]


class KnowledgeDocumentCreate(BaseModel):
    title: str = Field(..., min_length=2, max_length=200)
    content: str = Field(..., min_length=10, max_length=50000)
    source_type: Literal["upload", "documentation", "kpi_snapshot", "model_card", "drift_report"] = "upload"


class SemanticSearchRequest(BaseModel):
    query: str = Field(..., min_length=2, max_length=500)
    top_k: int = Field(default=5, ge=1, le=20)


class NL2SQLRequest(BaseModel):
    question: str = Field(..., min_length=3, max_length=500)
    custom_sql: Optional[str] = Field(default=None, max_length=2000)


class SettingsUpdateRequest(BaseModel):
    drift_share_threshold: Optional[float] = Field(default=None, ge=0.05, le=0.95)
    psi_threshold: Optional[float] = Field(default=None, ge=0.05, le=1.0)
    performance_drop_threshold: Optional[float] = Field(default=None, ge=0.01, le=0.50)
    ollama_enabled: Optional[bool] = None
    ollama_base_url: Optional[str] = None
    ollama_model: Optional[str] = None
    storage_backend: Optional[Literal["local", "s3"]] = None
    scheduled_etl_interval_minutes: Optional[int] = Field(default=None, ge=0, le=1440)
    scheduled_monitoring_interval_minutes: Optional[int] = Field(default=None, ge=0, le=1440)
