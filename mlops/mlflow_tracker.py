"""Database-backed MLflow tracking, model registration, champion selection, and rollback."""

import os
from pathlib import Path
from typing import Any, Dict, List, Optional

from app.core.config import get_settings
from app.core.logging import get_logger

logger = get_logger("predictiq.mlops.mlflow")


def _normalize_tracking_uri(uri: str) -> str:
    if uri.startswith("postgres://"):
        return "postgresql+psycopg2://" + uri[len("postgres://") :]
    if uri.startswith("postgresql://") and "+psycopg2" not in uri:
        return "postgresql+psycopg2://" + uri[len("postgresql://") :]
    return uri


def _configure_mlflow():
    import mlflow

    settings = get_settings()
    if settings.STORAGE_BACKEND.lower() == "s3":
        if settings.storage_endpoint_url:
            os.environ["MLFLOW_S3_ENDPOINT_URL"] = settings.storage_endpoint_url
            os.environ["AWS_ENDPOINT_URL_S3"] = settings.storage_endpoint_url
        if settings.AWS_ACCESS_KEY_ID:
            os.environ["AWS_ACCESS_KEY_ID"] = settings.AWS_ACCESS_KEY_ID
        if settings.AWS_SECRET_ACCESS_KEY:
            os.environ["AWS_SECRET_ACCESS_KEY"] = settings.AWS_SECRET_ACCESS_KEY
        if settings.AWS_REGION:
            os.environ["AWS_DEFAULT_REGION"] = settings.AWS_REGION
        if settings.S3_FORCE_PATH_STYLE:
            os.environ["AWS_S3_ADDRESSING_STYLE"] = "path"

    mlflow.set_tracking_uri(_normalize_tracking_uri(settings.MLFLOW_TRACKING_URI))
    exp = mlflow.get_experiment_by_name(settings.MLFLOW_EXPERIMENT_NAME)
    if exp is None:
        raw_root = settings.MLFLOW_ARTIFACT_ROOT
        if raw_root.startswith(("s3://", "gs://", "http://", "https://", "mlflow-artifacts:")):
            art_loc = raw_root
        else:
            art_loc = Path(raw_root).resolve().as_uri()
        exp_id = mlflow.create_experiment(
            settings.MLFLOW_EXPERIMENT_NAME,
            artifact_location=art_loc,
        )
    else:
        exp_id = exp.experiment_id
    mlflow.set_experiment(settings.MLFLOW_EXPERIMENT_NAME)
    return mlflow, exp_id


def log_model_run_to_mlflow(
    *,
    task_type: str,
    algorithm: str,
    hyperparameters: Dict[str, Any],
    metrics: Dict[str, Any],
    artifact_path: Optional[str],
    dataset_id: Optional[int],
    dataset_version: Optional[str],
    training_duration_sec: float,
    registered_model_name: str,
    feature_set_version: Optional[str] = None,
    artifact_sha256: Optional[str] = None,
    model_card: Optional[Dict[str, Any]] = None,
    extra_tags: Optional[Dict[str, str]] = None,
    register_via_artifact_only: bool = False,
) -> Dict[str, Optional[str]]:
    try:
        mlflow, exp_id = _configure_mlflow()
        from mlflow.tracking import MlflowClient

        with mlflow.start_run(run_name=f"{task_type}__{algorithm}") as run:
            tags = {
                "task_type": task_type,
                "algorithm": algorithm,
                "dataset_id": str(dataset_id or "auto"),
                "dataset_version": str(dataset_version or "v1"),
                "feature_set_version": str(feature_set_version or "fsv1"),
                "artifact_sha256": str(artifact_sha256 or "uncomputed"),
                "source_type": "validated_trained_model",
                "platform": "PredictIQ",
            }
            if extra_tags:
                tags.update({str(k): str(v) for k, v in extra_tags.items()})
            mlflow.set_tags(tags)
            if model_card:
                try:
                    mlflow.log_dict(model_card, "governance/model_card.json")
                except Exception:
                    pass
            mlflow.log_params({k: str(v)[:250] for k, v in (hyperparameters or {}).items()})
            numeric_metrics = {
                k: float(v)
                for k, v in (metrics or {}).items()
                if isinstance(v, (int, float)) and v is not None
            }
            numeric_metrics["training_duration_sec"] = round(float(training_duration_sec), 3)
            mlflow.log_metrics(numeric_metrics)

            model_version: Optional[str] = None
            if artifact_path and Path(artifact_path).exists():
                mlflow.log_artifact(artifact_path, artifact_path="model_artifacts")
                if register_via_artifact_only:
                    client = MlflowClient()
                    try:
                        client.create_registered_model(registered_model_name)
                    except Exception:
                        pass
                    mv = client.create_model_version(
                        name=registered_model_name,
                        source=f"runs:/{run.info.run_id}/model_artifacts",
                        run_id=run.info.run_id,
                    )
                    model_version = str(mv.version)
                else:
                    try:
                        import joblib

                        loaded = joblib.load(artifact_path)
                        if not isinstance(loaded, dict):
                            model_info = mlflow.sklearn.log_model(
                                loaded,
                                name="sklearn_model",
                                serialization_format="cloudpickle",
                            )
                            mv = mlflow.register_model(
                                model_uri=getattr(model_info, "model_uri", f"runs:/{run.info.run_id}/sklearn_model"),
                                name=registered_model_name,
                            )
                            model_version = str(mv.version)
                        else:
                            client = MlflowClient()
                            try:
                                client.create_registered_model(registered_model_name)
                            except Exception:
                                pass
                            mv = client.create_model_version(
                                name=registered_model_name,
                                source=f"runs:/{run.info.run_id}/model_artifacts",
                                run_id=run.info.run_id,
                            )
                            model_version = str(mv.version)
                    except Exception as reg_exc:
                        logger.warning("MLflow sklearn register fallback: %s", reg_exc)
                        client = MlflowClient()
                        try:
                            try:
                                client.create_registered_model(registered_model_name)
                            except Exception:
                                pass
                            mv = client.create_model_version(
                                name=registered_model_name,
                                source=f"runs:/{run.info.run_id}/model_artifacts",
                                run_id=run.info.run_id,
                            )
                            model_version = str(mv.version)
                        except Exception:
                            pass

            return {
                "mlflow_run_id": run.info.run_id,
                "mlflow_experiment_id": str(exp_id),
                "model_version": model_version,
            }
    except Exception as exc:
        logger.warning("MLflow tracking warning: %s", exc)
        return {"mlflow_run_id": None, "mlflow_experiment_id": None, "model_version": None}


def set_mlflow_champion_alias(registered_model_name: str, model_version: Optional[str]) -> None:
    if not model_version:
        return
    try:
        _mlflow, _ = _configure_mlflow()
        from mlflow.tracking import MlflowClient

        MlflowClient().set_registered_model_alias(
            name=registered_model_name, alias="champion", version=str(model_version)
        )
    except Exception as exc:
        logger.warning("MLflow champion alias warning: %s", exc)


def list_mlflow_registry_summary() -> List[Dict[str, Any]]:
    settings = get_settings()
    tracking_uri = _normalize_tracking_uri(settings.MLFLOW_TRACKING_URI)
    # Defer importing MLflow / creating an empty local SQLite tracking DB until a run is actually logged
    if tracking_uri.startswith("sqlite:///"):
        sqlite_path = Path(tracking_uri[len("sqlite:///") :])
        if not sqlite_path.exists() or sqlite_path.stat().st_size == 0:
            return []
    try:
        _mlflow, _ = _configure_mlflow()
        from mlflow.tracking import MlflowClient

        client = MlflowClient()
        models = client.search_registered_models()
        summary = []
        for rm in models:
            versions = client.search_model_versions(f"name='{rm.name}'")
            summary.append(
                {
                    "name": rm.name,
                    "aliases": dict(getattr(rm, "aliases", {}) or {}),
                    "versions": [
                        {
                            "version": v.version,
                            "run_id": v.run_id,
                            "status": v.status,
                            "source": v.source,
                        }
                        for v in sorted(versions, key=lambda x: int(x.version), reverse=True)
                    ],
                }
            )
        return summary
    except Exception as exc:
        logger.warning("Failed listing MLflow registry: %s", exc)
        return []
