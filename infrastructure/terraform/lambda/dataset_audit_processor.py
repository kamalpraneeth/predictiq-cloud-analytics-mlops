"""PredictIQ Serverless Dataset Integrity & Quality Audit Processor (AWS Lambda).

Validates CSV/JSON datasets stored in the private PredictIQ S3 bucket (or inline JSON
telemetry payloads), computes SHA-256 cryptographic integrity digests and data-quality
scores, publishes a scoped CloudWatch metric under `PredictIQ/Serverless`, and optionally
writes an immutable JSON audit receipt under `audit-reports/` in S3.
"""

from __future__ import annotations

import csv
import hashlib
import io
import json
import os
from datetime import datetime, timezone
from typing import Any

import boto3

s3_client = boto3.client("s3")
cw_client = boto3.client("cloudwatch")

ARTIFACTS_BUCKET = os.environ.get("ARTIFACTS_BUCKET", "")
ENVIRONMENT = os.environ.get("ENVIRONMENT", "verify")


def _audit_csv_bytes(raw_bytes: bytes) -> dict[str, Any]:
    text = raw_bytes.decode("utf-8", errors="replace")
    reader = csv.DictReader(io.StringIO(text))
    columns = list(reader.fieldnames or [])
    row_count = 0
    null_cells = 0
    total_cells = 0
    revenue_sum = 0.0
    for row in reader:
        row_count += 1
        for col in columns:
            val = (row.get(col) or "").strip()
            total_cells += 1
            if not val or val.lower() in {"null", "none", "nan"}:
                null_cells += 1
            elif col.lower() in {"revenue", "amount", "net_revenue", "total_amount"}:
                try:
                    revenue_sum += float(val)
                except ValueError:
                    pass
    completeness = round(1.0 - (null_cells / total_cells), 4) if total_cells > 0 else 1.0
    return {
        "format": "csv",
        "columns": columns,
        "row_count": row_count,
        "null_cells": null_cells,
        "completeness_score": completeness,
        "revenue_total": round(revenue_sum, 2),
    }


def _audit_json_bytes(raw_bytes: bytes) -> dict[str, Any]:
    parsed = json.loads(raw_bytes.decode("utf-8"))
    if isinstance(parsed, list):
        row_count = len(parsed)
        columns = sorted({k for item in parsed[:50] if isinstance(item, dict) for k in item.keys()})
    elif isinstance(parsed, dict):
        row_count = 1
        columns = sorted(parsed.keys())
    else:
        row_count = 1
        columns = []
    return {
        "format": "json",
        "columns": columns,
        "row_count": row_count,
        "null_cells": 0,
        "completeness_score": 1.0,
    }


def handler(event: dict[str, Any], context: Any) -> dict[str, Any]:
    """AWS Lambda entrypoint."""
    now_iso = datetime.now(timezone.utc).isoformat()
    tenant_id = str(event.get("tenant_id", "tenant_demo"))
    bucket = str(event.get("bucket") or ARTIFACTS_BUCKET)
    key = str(event.get("key") or "")

    if key and bucket:
        obj = s3_client.get_object(Bucket=bucket, Key=key)
        raw_bytes = obj["Body"].read()
        source = f"s3://{bucket}/{key}"
    else:
        inline_records = event.get("records", [])
        raw_bytes = json.dumps(inline_records, sort_keys=True).encode("utf-8")
        source = "inline_payload"

    sha256_hex = hashlib.sha256(raw_bytes).hexdigest()
    if key.lower().endswith(".csv") or event.get("format") == "csv":
        metrics = _audit_csv_bytes(raw_bytes)
    else:
        metrics = _audit_json_bytes(raw_bytes)

    quality_score = round(metrics["completeness_score"] * 100.0, 2)
    audit_report = {
        "service": "predictiq-dataset-audit-processor",
        "environment": ENVIRONMENT,
        "tenant_id": tenant_id,
        "source": source,
        "size_bytes": len(raw_bytes),
        "sha256": sha256_hex,
        "quality_score": quality_score,
        "metrics": metrics,
        "audited_at_utc": now_iso,
        "request_id": getattr(context, "aws_request_id", "local"),
    }

    receipt_key = None
    if bucket and event.get("write_receipt", True):
        safe_tenant = "".join(c for c in tenant_id if c.isalnum() or c in {"-", "_"}) or "tenant"
        receipt_key = f"audit-reports/{safe_tenant}/{sha256_hex[:12]}.json"
        s3_client.put_object(
            Bucket=bucket,
            Key=receipt_key,
            Body=json.dumps(audit_report, indent=2).encode("utf-8"),
            ContentType="application/json",
            ServerSideEncryption="AES256",
        )
        audit_report["receipt_s3_uri"] = f"s3://{bucket}/{receipt_key}"

    cw_client.put_metric_data(
        Namespace="PredictIQ/Serverless",
        MetricData=[
            {
                "MetricName": "DatasetsAudited",
                "Dimensions": [{"Name": "Environment", "Value": ENVIRONMENT}],
                "Value": 1.0,
                "Unit": "Count",
            },
            {
                "MetricName": "DataQualityScore",
                "Dimensions": [{"Name": "Environment", "Value": ENVIRONMENT}],
                "Value": quality_score,
                "Unit": "Percent",
            },
        ],
    )

    print(json.dumps({"event": "dataset_audit_completed", "tenant_id": tenant_id, "sha256": sha256_hex, "quality_score": quality_score}))
    return {"statusCode": 200, "body": audit_report}
