"""Live verification of Neon Object Storage (predictiq-storage) + Neon PostgreSQL MLflow persistence.

Reads credentials strictly from environment variables (never hardcoded):
  STORAGE_BACKEND=s3
  AWS_S3_BUCKET=predictiq-storage
  AWS_S3_ENDPOINT_URL=https://<branch>.storage.<region>.aws.neon.tech
  AWS_REGION=us-east-2
  AWS_ACCESS_KEY_ID=<scoped neon storage key>
  AWS_SECRET_ACCESS_KEY=<scoped neon storage secret>
  MLFLOW_TRACKING_URI=postgresql+psycopg2://...
  MLFLOW_ARTIFACT_ROOT=s3://predictiq-storage/mlartifacts
"""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import sys
import tempfile
import uuid
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT))

from app.core.config import get_settings  # noqa: E402
from app.core.exceptions import ForbiddenError  # noqa: E402
from app.core.storage import (  # noqa: E402
    assert_tenant_storage_key_access,
    build_tenant_storage_key,
    get_storage_adapter,
    get_storage_health,
)
from mlops.governance import compute_file_sha256, verify_artifact_integrity  # noqa: E402
from mlops.mlflow_tracker import (  # noqa: E402
    list_mlflow_registry_summary,
    log_model_run_to_mlflow,
    set_mlflow_champion_alias,
)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", default=None)
    parser.add_argument("--keep-probe-objects", action="store_true")
    args = parser.parse_args()

    get_settings.cache_clear()
    settings = get_settings()
    storage = get_storage_adapter()
    assert storage.backend_name == "s3", f"Expected S3 storage backend, got {storage.backend_name}"

    probe_id = uuid.uuid4().hex[:10]
    tmp_dir = Path(tempfile.mkdtemp(prefix="predictiq_neon_verify_"))
    created_keys: list[str] = []

    try:
        # 1. Tenant-namespaced dataset upload, cold-cache download & SHA-256 verification
        ds_bytes = (
            "order_id,order_date,customer_id,region,product,quantity,revenue,cost\n"
            f"ORD-{probe_id},2026-12-06,CUST-901,North America,PredictCloud Compute Node,2,2400.00,1100.00\n"
        ).encode("utf-8")
        ds_sha = hashlib.sha256(ds_bytes).hexdigest()
        ds_key = build_tenant_storage_key(101, "raw", f"probe_{probe_id}.csv", is_synthetic=False)
        uri_ds = storage.save_bytes(ds_key, ds_bytes)
        created_keys.append(ds_key)

        # Simulate Render container restart by clearing local S3 cache
        shutil.rmtree(storage.local_cache.base_dir, ignore_errors=True)
        storage.local_cache.base_dir.mkdir(parents=True, exist_ok=True)

        assert storage.exists(ds_key), "Uploaded dataset key missing from Neon Object Storage"
        reloaded_ds = storage.read_bytes(ds_key)
        assert hashlib.sha256(reloaded_ds).hexdigest() == ds_sha, "Dataset SHA-256 mismatch after S3 reload"

        # 2. Tenant-level storage key access authorization verification
        assert_tenant_storage_key_access(101, ds_key)
        cross_tenant_blocked = False
        try:
            assert_tenant_storage_key_access(202, ds_key)
        except ForbiddenError:
            cross_tenant_blocked = True
        assert cross_tenant_blocked, "Cross-tenant storage key access was NOT blocked!"

        anon_blocked = False
        try:
            assert_tenant_storage_key_access(None, ds_key)
        except ForbiddenError:
            anon_blocked = True
        assert anon_blocked, "Anonymous storage key access was NOT blocked!"

        # 3. Model artifact upload, restart cache wipe, S3 restore & SHA-256 integrity verification
        import joblib
        from sklearn.linear_model import LogisticRegression
        import numpy as np

        clf = LogisticRegression(random_state=42)
        clf.fit(np.array([[0.1, 1.0], [1.2, 0.2], [0.2, 1.1], [1.5, 0.1]]), np.array([0, 1, 0, 1]))
        local_model = tmp_dir / f"churn_probe_{probe_id}.joblib"
        joblib.dump(clf, local_model)
        model_sha = compute_file_sha256(local_model)
        assert model_sha

        model_key = build_tenant_storage_key(101, "models/churn_prediction", local_model.name, is_synthetic=False)
        uri_model = storage.save_bytes(model_key, local_model.read_bytes())
        created_keys.append(model_key)

        # Wipe local cache & temp file to simulate cold Render redeploy
        shutil.rmtree(storage.local_cache.base_dir, ignore_errors=True)
        storage.local_cache.base_dir.mkdir(parents=True, exist_ok=True)
        restored_path = storage.resolve_local_path(model_key)
        integrity = verify_artifact_integrity(str(restored_path), model_sha)
        assert integrity["verified"] is True, f"Model SHA-256 verification failed: {integrity}"

        # 4. End-to-end persistent MLflow (Neon Postgres tracking DB + Neon Object Storage artifacts)
        mlflow_meta = log_model_run_to_mlflow(
            task_type="churn_prediction",
            algorithm="LogisticRegression",
            hyperparameters={"C": 1.0, "probe_id": probe_id},
            metrics={"val_roc_auc": 0.8512, "test_roc_auc": 0.8391},
            artifact_path=str(restored_path),
            dataset_id=999,
            dataset_version="v1",
            training_duration_sec=0.42,
            registered_model_name="PredictIQ-Churn-Classifier",
            feature_set_version="fsv1",
            artifact_sha256=model_sha,
            model_card={"probe_id": probe_id, "verified_on": "neon_postgres_and_object_storage"},
        )
        assert mlflow_meta.get("mlflow_run_id"), f"MLflow run failed to persist: {mlflow_meta}"
        set_mlflow_champion_alias("PredictIQ-Churn-Classifier", mlflow_meta.get("model_version"))

        # Fresh read-back from Neon Postgres MLflow registry + verify S3 artifact exists
        registry_summary = list_mlflow_registry_summary()
        assert any(m["name"] == "PredictIQ-Churn-Classifier" for m in registry_summary), (
            f"Registered model missing from persistent Neon MLflow DB: {registry_summary}"
        )
        s3_keys_mlflow = storage.list_keys("mlartifacts/")
        assert any(mlflow_meta["mlflow_run_id"] in k for k in s3_keys_mlflow), (
            f"MLflow S3 artifact for run {mlflow_meta['mlflow_run_id']} not found in predictiq-storage: {s3_keys_mlflow[:10]}"
        )

        # Clean up ephemeral dataset/model probe keys unless asked to keep
        if not args.keep_probe_objects:
            for k in created_keys:
                storage.delete(k)

        report = {
            "verified_at_utc": datetime.now(timezone.utc).isoformat(),
            "storage_health": get_storage_health(),
            "dataset_roundtrip": {
                "uri": uri_ds,
                "sha256": ds_sha,
                "cold_cache_reloaded": True,
                "cross_tenant_blocked": cross_tenant_blocked,
                "anonymous_blocked": anon_blocked,
            },
            "model_artifact_roundtrip": {
                "uri": uri_model,
                "sha256": model_sha,
                "cold_cache_integrity_verified": integrity["verified"],
            },
            "mlflow_persistence": {
                "tracking_backend": "neon_postgresql_16",
                "artifact_root": settings.MLFLOW_ARTIFACT_ROOT,
                "mlflow_run_id": mlflow_meta["mlflow_run_id"],
                "mlflow_experiment_id": mlflow_meta["mlflow_experiment_id"],
                "model_version": mlflow_meta["model_version"],
                "registered_models_count": len(registry_summary),
                "s3_mlartifact_objects_for_run": sum(
                    1 for k in s3_keys_mlflow if mlflow_meta["mlflow_run_id"] in k
                ),
            },
        }
        out = json.dumps(report, indent=2)
        if args.output:
            Path(args.output).write_text(out, encoding="utf-8")
        print(out)
        return 0
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)


if __name__ == "__main__":
    raise SystemExit(main())
