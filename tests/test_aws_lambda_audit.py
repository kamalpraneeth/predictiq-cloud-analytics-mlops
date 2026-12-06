"""Unit tests for the Phase 18 AWS Lambda dataset integrity & quality audit processor."""

from __future__ import annotations

import hashlib
import importlib.util
import io
import json
from pathlib import Path
from types import SimpleNamespace


def _load_lambda_module():
    mod_path = (
        Path(__file__).resolve().parents[1]
        / "infrastructure"
        / "terraform"
        / "lambda"
        / "dataset_audit_processor.py"
    )
    spec = importlib.util.spec_from_file_location("dataset_audit_processor", mod_path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_lambda_audits_s3_csv_computes_sha256_writes_receipt_and_emits_metric(monkeypatch):
    monkeypatch.setenv("AWS_DEFAULT_REGION", "us-east-1")
    mod = _load_lambda_module()
    csv_bytes = (
        b"order_id,region,revenue\n"
        b"O-1,North America,1500.50\n"
        b"O-2,Europe,2499.50\n"
    )
    put_objects: list[dict] = []
    metric_calls: list[dict] = []

    class _FakeS3:
        def get_object(self, Bucket: str, Key: str):
            return {"Body": io.BytesIO(csv_bytes)}

        def put_object(self, **kwargs):
            put_objects.append(kwargs)
            return {}

    class _FakeCW:
        def put_metric_data(self, **kwargs):
            metric_calls.append(kwargs)
            return {}

    monkeypatch.setattr(mod, "s3_client", _FakeS3())
    monkeypatch.setattr(mod, "cw_client", _FakeCW())

    ctx = SimpleNamespace(aws_request_id="req-unit-1")
    resp = mod.handler(
        {
            "bucket": "predictiq-test-bucket",
            "key": "datasets/tenant_a/orders.csv",
            "tenant_id": "tenant_a",
            "write_receipt": True,
        },
        ctx,
    )

    assert resp["statusCode"] == 200
    body = resp["body"]
    assert body["sha256"] == hashlib.sha256(csv_bytes).hexdigest()
    assert body["quality_score"] == 100.0
    assert body["metrics"]["row_count"] == 2
    assert body["metrics"]["revenue_total"] == 4000.0
    assert len(put_objects) == 1
    assert put_objects[0]["ServerSideEncryption"] == "AES256"
    assert put_objects[0]["Key"].startswith("audit-reports/tenant_a/")
    assert len(metric_calls) == 1
    assert metric_calls[0]["Namespace"] == "PredictIQ/Serverless"


def test_lambda_audits_inline_json_payload_without_s3_write(monkeypatch):
    monkeypatch.setenv("AWS_DEFAULT_REGION", "us-east-1")
    mod = _load_lambda_module()
    metric_calls: list[dict] = []

    class _FakeCW:
        def put_metric_data(self, **kwargs):
            metric_calls.append(kwargs)
            return {}

    monkeypatch.setattr(mod, "cw_client", _FakeCW())
    records = [{"id": 1, "score": 0.91}, {"id": 2, "score": 0.87}]
    resp = mod.handler({"records": records, "tenant_id": "tenant_b", "write_receipt": False}, None)

    assert resp["statusCode"] == 200
    body = resp["body"]
    assert body["source"] == "inline_payload"
    assert body["metrics"]["format"] == "json"
    assert body["metrics"]["row_count"] == 2
    assert body["sha256"] == hashlib.sha256(json.dumps(records, sort_keys=True).encode("utf-8")).hexdigest()
    assert "receipt_s3_uri" not in body
    assert len(metric_calls) == 1
