"""Dataset ingestion (CSV/Excel/JSON/REST), versioning, public/synthetic loaders, and exports."""

from __future__ import annotations

import hashlib
import io
import json
import re
import socket
import uuid
from ipaddress import ip_address
from pathlib import Path
from typing import TYPE_CHECKING, Any, Dict, List, Optional, Tuple
from urllib.parse import urlparse

from fastapi import UploadFile
from sqlalchemy.orm import Session

if TYPE_CHECKING:
    import pandas as pd

from app.core.config import get_settings
from app.core.exceptions import NotFoundError, ValidationError
from app.core.storage import (
    assert_tenant_storage_key_access,
    build_tenant_storage_key,
    get_storage_adapter,
)
from app.models.dataset import Dataset
from app.models.user import User
from app.services.activity_service import record_activity

ALLOWED_EXTENSIONS = {".csv", ".xlsx", ".xls", ".json"}
_DANGEROUS_MAGIC_PREFIXES = (
    b"MZ",       # Windows PE executable
    b"\x7fELF",  # Linux ELF binary
    b"#!",       # Shell script shebang
    b"<?php",    # PHP script
    b"<script",  # Raw HTML/JS script
)


def _validate_upload_content_safety(raw_bytes: bytes, ext: str) -> None:
    """Validate magic bytes / binary signatures to prevent polyglot or disguised executable uploads."""
    head = raw_bytes[:64].lstrip()
    head_lower = head.lower()
    for sig in _DANGEROUS_MAGIC_PREFIXES:
        if head.startswith(sig) or head_lower.startswith(sig.lower()):
            raise ValidationError("Uploaded file failed content security inspection (disallowed binary/script header).")
    if ext == ".xlsx":
        if not raw_bytes.startswith(b"PK\x03\x04"):
            raise ValidationError("Invalid .xlsx file signature (expected OOXML ZIP archive header).")
    elif ext == ".xls":
        if not raw_bytes.startswith(b"\xd0\xcf\x11\xe0"):
            raise ValidationError("Invalid .xls file signature (expected OLE2 header).")
    elif ext in (".csv", ".json"):
        if b"\x00" in raw_bytes[:4096]:
            raise ValidationError("Binary NUL bytes detected in text dataset upload.")
        try:
            raw_bytes[:8192].decode("utf-8")
        except UnicodeDecodeError as exc:
            raise ValidationError("Text dataset must be valid UTF-8 encoded.") from exc


def read_dataframe_from_bytes(data: bytes, file_format: str) -> pd.DataFrame:
    import pandas as pd

    buf = io.BytesIO(data)
    if file_format == "csv":
        return pd.read_csv(buf)
    if file_format in ("xlsx", "xls"):
        return pd.read_excel(buf, engine="openpyxl")
    if file_format == "json":
        parsed = json.loads(data.decode("utf-8"))
        if isinstance(parsed, dict) and "records" in parsed:
            parsed = parsed["records"]
        elif isinstance(parsed, dict) and "data" in parsed:
            parsed = parsed["data"]
        return pd.DataFrame(parsed)
    raise ValidationError(f"Unsupported file format: {file_format}")


def _compute_version_and_parent(
    db: Session,
    name: str,
    dataset_type: str,
    organization_id: Optional[int] = None,
) -> Tuple[str, Optional[int]]:
    q = db.query(Dataset).filter(Dataset.name == name, Dataset.dataset_type == dataset_type)
    if organization_id is not None:
        q = q.filter(Dataset.organization_id == organization_id)
    else:
        q = q.filter(Dataset.organization_id.is_(None))
    existing = q.order_by(Dataset.id.desc()).all()
    if not existing:
        return "v1", None
    latest = existing[0]
    next_num = len(existing) + 1
    return f"v{next_num}", latest.id


def _schema_columns(df: pd.DataFrame) -> List[Dict[str, str]]:
    return [{"name": str(c), "dtype": str(df[c].dtype)} for c in df.columns]


def _persist_raw_dataset(
    db: Session,
    *,
    name: str,
    dataset_type: str,
    source_type: str,
    is_synthetic: bool,
    filename: str,
    file_format: str,
    raw_bytes: bytes,
    df: pd.DataFrame,
    user: Optional[User],
) -> Dataset:
    from data_engineering.validation import evaluate_data_quality

    content_hash = hashlib.sha256(raw_bytes).hexdigest()
    quality_report = evaluate_data_quality(df, dataset_type=dataset_type)
    version, parent_id = _compute_version_and_parent(
        db, name, dataset_type, organization_id=user.organization_id if user else None
    )

    storage = get_storage_adapter()
    prefix = "synthetic" if is_synthetic else "raw"
    storage_key = build_tenant_storage_key(
        user.organization_id if user else None,
        prefix,
        f"{uuid.uuid4().hex}_{Path(filename).name}",
        is_synthetic=is_synthetic,
    )
    storage.save_bytes(storage_key, raw_bytes)

    dataset = Dataset(
        name=name,
        dataset_type=dataset_type,
        source_type=source_type,
        is_synthetic=is_synthetic,
        version=version,
        parent_dataset_id=parent_id,
        content_hash=content_hash,
        original_filename=Path(filename).name,
        file_format=file_format,
        raw_storage_key=storage_key,
        row_count=int(len(df)),
        column_count=int(len(df.columns)),
        file_size_bytes=len(raw_bytes),
        quality_score=quality_report["overall_score"],
        quality_report_json=quality_report,
        schema_columns_json=_schema_columns(df),
        status="validated",
        uploaded_by_id=user.id if user else None,
        organization_id=user.organization_id if user else None,
        workspace_id=user.workspace_id if user else None,
    )
    db.add(dataset)
    db.commit()
    db.refresh(dataset)
    return dataset


async def upload_dataset(
    db: Session,
    *,
    file: UploadFile,
    name: Optional[str],
    dataset_type: str,
    user: User,
) -> Dataset:
    settings = get_settings()
    raw_name = file.filename or "dataset.csv"
    if "\x00" in raw_name or ".." in Path(raw_name).parts:
        raise ValidationError("Invalid uploaded filename.")
    filename = Path(raw_name).name
    ext = Path(filename).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise ValidationError(
            f"Unsupported extension '{ext}'. Allowed: .csv, .xlsx, .xls, .json."
        )

    raw_bytes = await file.read()
    if not raw_bytes:
        raise ValidationError("Uploaded file is empty.")
    if len(raw_bytes) > settings.max_upload_bytes:
        raise ValidationError(
            f"File exceeds {settings.MAX_UPLOAD_SIZE_MB} MB upload limit."
        )
    _validate_upload_content_safety(raw_bytes, ext)

    file_format = ext.lstrip(".")
    try:
        df = read_dataframe_from_bytes(raw_bytes, file_format)
    except Exception as exc:
        raise ValidationError(f"Failed parsing {file_format.upper()} file: {exc}") from exc

    if df.empty or len(df.columns) == 0:
        raise ValidationError("Uploaded dataset contains zero rows or columns.")

    ds = _persist_raw_dataset(
        db,
        name=(name or Path(filename).stem).strip(),
        dataset_type=dataset_type,
        source_type="upload",
        is_synthetic=False,
        filename=filename,
        file_format=file_format,
        raw_bytes=raw_bytes,
        df=df,
        user=user,
    )
    record_activity(
        db,
        action="DATASET_UPLOADED",
        category="dataset",
        description=f"Uploaded '{ds.name}' ({ds.version}, {ds.row_count} rows, quality={ds.quality_score}%)",
        user=user,
        metadata={"dataset_id": ds.id, "version": ds.version},
    )
    return ds


def _validate_public_http_url(url: str) -> None:
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        raise ValidationError("Invalid REST API URL scheme.")

    host = parsed.hostname.strip().lower()
    if host in ("localhost", "169.254.169.254", "metadata.google.internal") or host.endswith(".local") or host.endswith(".internal"):
        raise ValidationError("Internal or metadata hostnames are disallowed for REST ingestion.")

    def _check_ip(raw_ip: str) -> None:
        addr = ip_address(raw_ip)
        if (
            addr.is_private
            or addr.is_loopback
            or addr.is_link_local
            or addr.is_multicast
            or addr.is_reserved
            or addr.is_unspecified
        ):
            raise ValidationError("Private, loopback, or link-local IP targets are disallowed for REST ingestion.")

    try:
        _check_ip(host)
    except ValueError:
        try:
            infos = socket.getaddrinfo(host, None)
        except socket.gaierror as exc:
            raise ValidationError(f"Could not resolve target hostname '{host}'.") from exc
        for info in infos:
            _check_ip(str(info[4][0]))


def ingest_from_rest_api(
    db: Session, *, url: str, name: str, dataset_type: str, user: User
) -> Dataset:
    import httpx

    _validate_public_http_url(url)

    try:
        with httpx.Client(timeout=10.0, follow_redirects=False) as client:
            resp = client.get(url)
            resp.raise_for_status()
            raw_bytes = resp.content
    except Exception as exc:
        raise ValidationError(f"REST API ingestion request failed: {exc}") from exc

    settings = get_settings()
    if len(raw_bytes) > settings.max_upload_bytes:
        raise ValidationError("REST payload exceeds upload limit.")

    try:
        df = read_dataframe_from_bytes(raw_bytes, "json")
    except Exception:
        df = read_dataframe_from_bytes(raw_bytes, "csv")
        file_format = "csv"
    else:
        file_format = "json"

    if df.empty:
        raise ValidationError("REST API returned empty records.")

    ds = _persist_raw_dataset(
        db,
        name=name.strip(),
        dataset_type=dataset_type,
        source_type="api",
        is_synthetic=False,
        filename=f"api_ingest.{file_format}",
        file_format=file_format,
        raw_bytes=raw_bytes,
        df=df,
        user=user,
    )
    record_activity(
        db,
        action="DATASET_REST_INGESTED",
        category="dataset",
        description=f"Ingested REST dataset '{ds.name}' ({ds.row_count} rows)",
        user=user,
        metadata={"dataset_id": ds.id},
    )
    return ds


def create_synthetic_dataset(
    db: Session,
    *,
    dataset_type: str,
    user: Optional[User] = None,
    n_days: int = 400,
    n_customers: int = 1200,
    n_rows: int = 1000,
    seed: int = 42,
) -> Dataset:
    from data_engineering.synthetic_data import (
        generate_anomaly_transactions,
        generate_customer_churn,
        generate_retail_transactions,
    )

    if dataset_type == "retail_transactions":
        df = generate_retail_transactions(n_days=n_days, seed=seed)
        pretty = "[SYNTHETIC DEMO] Enterprise Retail & SaaS Sales"
    elif dataset_type == "customer_churn":
        df = generate_customer_churn(n_customers=n_customers, seed=seed)
        pretty = "[SYNTHETIC DEMO] SaaS Customer Churn Cohort"
    elif dataset_type == "anomaly_transactions":
        df = generate_anomaly_transactions(n_rows=n_rows, seed=seed)
        pretty = "[SYNTHETIC DEMO] Financial Transaction Telemetry"
    else:
        raise ValidationError(f"Unknown synthetic dataset type: {dataset_type}")

    raw_bytes = df.to_csv(index=False).encode("utf-8")
    ds = _persist_raw_dataset(
        db,
        name=pretty,
        dataset_type=dataset_type,
        source_type="synthetic",
        is_synthetic=True,
        filename=f"synthetic_{dataset_type}_seed{seed}.csv",
        file_format="csv",
        raw_bytes=raw_bytes,
        df=df,
        user=user,
    )
    record_activity(
        db,
        action="SYNTHETIC_DATASET_GENERATED",
        category="dataset",
        description=f"Generated {ds.name} ({ds.version}, {ds.row_count} rows, seed={seed})",
        user=user,
        metadata={"dataset_id": ds.id, "is_synthetic": True, "seed": seed},
    )
    return ds


def import_public_dataset(
    db: Session, *, source_id: str = "ibm_telco_churn", user: Optional[User] = None
) -> Dataset:
    from data_engineering.public_datasets import PUBLIC_DATASET_SOURCES, fetch_public_dataset

    if source_id not in PUBLIC_DATASET_SOURCES:
        raise ValidationError(f"Unsupported public dataset identifier: {source_id}")
    df, meta = fetch_public_dataset(source_id)
    raw_bytes = df.to_csv(index=False).encode("utf-8")
    ds = _persist_raw_dataset(
        db,
        name=f"[PUBLIC] {meta['name']}",
        dataset_type=meta["dataset_type"],
        source_type="public",
        is_synthetic=False,
        filename=meta["filename"],
        file_format="csv",
        raw_bytes=raw_bytes,
        df=df,
        user=user,
    )
    record_activity(
        db,
        action="PUBLIC_DATASET_IMPORTED",
        category="dataset",
        description=f"Imported public dataset '{ds.name}' ({ds.row_count} rows)",
        user=user,
        metadata={"dataset_id": ds.id, "source_id": source_id, "license": meta["license"]},
    )
    return ds


def get_dataset_or_404(db: Session, dataset_id: int) -> Dataset:
    ds = db.query(Dataset).filter(Dataset.id == dataset_id).first()
    if not ds:
        raise NotFoundError(f"Dataset id={dataset_id} not found.")
    return ds


def _materialize_synthetic_cache(dataset: Dataset, storage) -> Tuple[pd.DataFrame, Optional[pd.DataFrame]]:
    """Re-generate deterministic seed=42 synthetic CSVs on ephemeral cloud disks when DB outlives local files."""
    from data_engineering.etl import run_etl_pipeline
    from data_engineering.synthetic_data import (
        generate_anomaly_transactions,
        generate_customer_churn,
        generate_retail_transactions,
    )

    m = re.search(r"_seed(\d+)\.", dataset.raw_storage_key or "")
    seed = int(m.group(1)) if m else 42
    if dataset.dataset_type == "retail_transactions":
        raw_df = generate_retail_transactions(seed=seed)
    elif dataset.dataset_type == "customer_churn":
        raw_df = generate_customer_churn(seed=seed)
    elif dataset.dataset_type == "anomaly_transactions":
        raw_df = generate_anomaly_transactions(seed=seed)
    else:
        raise NotFoundError(f"Dataset file for '{dataset.name}' is not present on ephemeral storage.")

    if dataset.raw_storage_key:
        storage.save_bytes(dataset.raw_storage_key, raw_df.to_csv(index=False).encode("utf-8"))

    cleaned_df: Optional[pd.DataFrame] = None
    if dataset.cleaned_storage_key:
        cleaned_df, _ = run_etl_pipeline(raw_df, dataset.dataset_type)
        storage.save_bytes(dataset.cleaned_storage_key, cleaned_df.to_csv(index=False).encode("utf-8"))
    return raw_df, cleaned_df


def load_dataset_dataframe(
    dataset: Dataset, *, prefer_cleaned: bool = True
) -> Tuple[pd.DataFrame, str]:
    storage = get_storage_adapter()
    if prefer_cleaned and dataset.cleaned_storage_key and storage.exists(dataset.cleaned_storage_key):
        raw_bytes = storage.read_bytes(dataset.cleaned_storage_key)
        return read_dataframe_from_bytes(raw_bytes, "csv"), "cleaned"
    if dataset.raw_storage_key and storage.exists(dataset.raw_storage_key):
        raw_bytes = storage.read_bytes(dataset.raw_storage_key)
        return read_dataframe_from_bytes(raw_bytes, dataset.file_format), "raw"
    if dataset.is_synthetic:
        raw_df, cleaned_df = _materialize_synthetic_cache(dataset, storage)
        if prefer_cleaned and cleaned_df is not None:
            return cleaned_df, "cleaned"
        return raw_df, "raw"
    raise NotFoundError(
        f"Source file for dataset '{dataset.name}' is unavailable on this ephemeral host."
    )


def preview_dataset(
    db: Session, dataset_id: int, limit: int = 50, version: str = "auto"
) -> Dict[str, Any]:
    import pandas as pd

    ds = get_dataset_or_404(db, dataset_id)
    prefer_cleaned = version != "raw"
    df, resolved = load_dataset_dataframe(ds, prefer_cleaned=prefer_cleaned)
    preview_df = df.head(limit).copy()
    preview_df = preview_df.astype(object).where(pd.notna(preview_df), None)
    return {
        "dataset_id": ds.id,
        "name": ds.name,
        "version_tag": ds.version,
        "is_synthetic": ds.is_synthetic,
        "version": resolved,
        "columns": [str(c) for c in preview_df.columns],
        "rows": preview_df.to_dict(orient="records"),
        "total_rows": int(len(df)),
    }


def export_cleaned_dataset_bytes(
    db: Session, dataset_id: int, export_format: str = "csv"
) -> Tuple[bytes, str, str]:
    ds = get_dataset_or_404(db, dataset_id)
    df, version = load_dataset_dataframe(ds, prefer_cleaned=True)
    stem = Path(ds.original_filename).stem
    if export_format == "xlsx":
        buf = io.BytesIO()
        df.to_excel(buf, index=False, engine="openpyxl")
        return (
            buf.getvalue(),
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            f"{stem}_{version}.xlsx",
        )
    if export_format == "json":
        return (
            df.to_json(orient="records", indent=2).encode("utf-8"),
            "application/json",
            f"{stem}_{version}.json",
        )
    return df.to_csv(index=False).encode("utf-8"), "text/csv", f"{stem}_{version}.csv"


def delete_dataset(db: Session, dataset_id: int, user: User) -> None:
    from app.models.analytics_record import AnomalyTransaction, CustomerChurnRecord
    from app.models.etl_run import ETLRun
    from app.models.ml_run import MLModelRun
    from app.models.mlops_governance import FeatureSetVersion, InferenceLog, ModelAlert
    from app.models.monitoring import MonitoringReport
    from app.models.prediction import PredictionResult
    from app.models.warehouse import FactSales
    from app.services.analytics_service import invalidate_analytics_cache

    ds = get_dataset_or_404(db, dataset_id)
    assert_tenant_storage_key_access(user.organization_id, ds.raw_storage_key)
    storage = get_storage_adapter()
    storage.delete(ds.raw_storage_key)
    if ds.cleaned_storage_key:
        assert_tenant_storage_key_access(user.organization_id, ds.cleaned_storage_key)
        storage.delete(ds.cleaned_storage_key)
    name = ds.name

    # Explicitly cascade-delete operational warehouse & ML records (safe across SQLite & Postgres)
    db.query(FactSales).filter(FactSales.dataset_id == dataset_id).delete(synchronize_session=False)
    db.query(CustomerChurnRecord).filter(CustomerChurnRecord.dataset_id == dataset_id).delete(
        synchronize_session=False
    )
    db.query(AnomalyTransaction).filter(AnomalyTransaction.dataset_id == dataset_id).delete(
        synchronize_session=False
    )
    db.query(PredictionResult).filter(PredictionResult.dataset_id == dataset_id).delete(
        synchronize_session=False
    )
    db.query(ETLRun).filter(ETLRun.dataset_id == dataset_id).delete(synchronize_session=False)
    db.query(FeatureSetVersion).filter(FeatureSetVersion.dataset_id == dataset_id).delete(
        synchronize_session=False
    )
    run_ids = [
        int(r[0]) for r in db.query(MLModelRun.id).filter(MLModelRun.dataset_id == dataset_id).all()
    ]
    if run_ids:
        db.query(InferenceLog).filter(InferenceLog.model_run_id.in_(run_ids)).update(
            {"model_run_id": None}, synchronize_session=False
        )
        db.query(ModelAlert).filter(ModelAlert.model_run_id.in_(run_ids)).update(
            {"model_run_id": None}, synchronize_session=False
        )
        db.query(MonitoringReport).filter(MonitoringReport.model_run_id.in_(run_ids)).update(
            {"model_run_id": None}, synchronize_session=False
        )
        db.query(MLModelRun).filter(MLModelRun.id.in_(run_ids)).delete(synchronize_session=False)
    db.query(Dataset).filter(Dataset.parent_dataset_id == dataset_id).update(
        {"parent_dataset_id": None}, synchronize_session=False
    )
    db.delete(ds)
    db.commit()
    invalidate_analytics_cache()
    record_activity(
        db,
        action="DATASET_DELETED",
        category="dataset",
        description=f"Deleted dataset '{name}' (id={dataset_id})",
        user=user,
    )
