"""Model registry, experiment comparison, model cards, explainability, lineage, integrity & rollback."""

from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import assert_tenant_resource_access, get_current_user, require_roles, require_scope
from app.core.database import get_db
from app.core.exceptions import NotFoundError
from app.models.dataset import Dataset
from app.models.ml_run import MLModelRun
from app.models.mlops_governance import FeatureSetVersion
from app.models.user import User
from app.schemas.ml import ChampionActionRequest, MLModelRunOut
from app.services import training_service
from app.services.tenant_scope import filter_org_scoped_query, is_demo_or_viewer

router = APIRouter(prefix="/models", tags=["Model Registry & MLOps Governance"])


def _scope_model_runs(db: Session, q, user: User):
    return filter_org_scoped_query(
        db,
        q,
        MLModelRun,
        organization_id=user.organization_id,
        only_synthetic=is_demo_or_viewer(user),
    )


@router.get("/registry")
def get_model_registry(
    user: User = Depends(require_scope("models:read")),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    runs = (
        _scope_model_runs(db, db.query(MLModelRun).filter(MLModelRun.status == "completed"), user)
        .order_by(MLModelRun.created_at.desc())
        .all()
    )
    from mlops.mlflow_tracker import list_mlflow_registry_summary

    mlflow_summary = list_mlflow_registry_summary()
    if not mlflow_summary and runs:
        by_name: Dict[str, Dict[str, Any]] = {}
        seen_vers: Dict[str, set[str]] = {}
        for r in runs:
            reg_name = training_service.REGISTRY_NAMES.get(r.task_type, f"PredictIQ-{r.task_type}")
            entry = by_name.setdefault(reg_name, {"name": reg_name, "aliases": {}, "versions": []})
            seen = seen_vers.setdefault(reg_name, set())
            ver = str(r.model_version or r.id).lstrip("vV")
            if ver in seen:
                ver = f"{ver}-{r.id}"
            seen.add(ver)
            if r.is_champion and "champion" not in entry["aliases"]:
                entry["aliases"]["champion"] = ver
            entry["versions"].append(
                {
                    "version": ver,
                    "run_id": r.mlflow_run_id or f"db-run-{r.id}",
                    "status": "READY",
                    "source": r.artifact_path or "persisted-postgres-run",
                }
            )
        mlflow_summary = list(by_name.values())
    return {
        "runs": [MLModelRunOut.model_validate(r).model_dump() for r in runs],
        "mlflow_registered_models": mlflow_summary,
    }


@router.get("/compare")
def compare_experiments(
    task_type: Optional[str] = Query(default=None),
    run_ids: Optional[str] = Query(default=None, description="Comma-separated run IDs"),
    user: User = Depends(require_scope("models:read")),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    q = _scope_model_runs(db, db.query(MLModelRun).filter(MLModelRun.status == "completed"), user)
    if run_ids:
        ids = [int(x.strip()) for x in run_ids.split(",") if x.strip().isdigit()]
        if ids:
            q = q.filter(MLModelRun.id.in_(ids))
    elif task_type:
        q = q.filter(MLModelRun.task_type == task_type)
    runs = q.order_by(MLModelRun.created_at.desc()).limit(20).all()
    champion = next((r for r in runs if r.is_champion), None)
    comparisons = []
    for r in runs:
        delta = None
        if champion and champion.task_type == r.task_type and champion.primary_metric_value is not None and r.primary_metric_value is not None:
            delta = round(float(r.primary_metric_value) - float(champion.primary_metric_value), 4)
        comparisons.append(
            {
                "id": r.id,
                "task_type": r.task_type,
                "algorithm": r.algorithm,
                "model_version": r.model_version,
                "dataset_version": r.dataset_version,
                "feature_set_version": r.feature_set_version,
                "lifecycle_stage": r.lifecycle_stage,
                "is_champion": r.is_champion,
                "promotion_gate_passed": r.promotion_gate_passed,
                "primary_metric_name": r.primary_metric_name,
                "primary_metric_value": r.primary_metric_value,
                "delta_vs_champion": delta,
                "metrics": r.metrics_json,
                "hyperparameters": r.hyperparameters_json,
                "hpo_summary": r.hpo_summary_json,
                "artifact_sha256": r.artifact_sha256,
                "created_at": r.created_at.isoformat(),
            }
        )
    return {
        "count": len(comparisons),
        "champion_run_id": champion.id if champion else None,
        "experiments": comparisons,
    }


@router.get("/feature-sets")
def list_feature_set_versions(
    task_type: Optional[str] = Query(default=None),
    user: User = Depends(require_scope("models:read")),
    db: Session = Depends(get_db),
) -> List[Dict[str, Any]]:
    q = filter_org_scoped_query(
        db,
        db.query(FeatureSetVersion),
        FeatureSetVersion,
        organization_id=user.organization_id,
        only_synthetic=is_demo_or_viewer(user),
    )
    if task_type:
        q = q.filter(FeatureSetVersion.task_type == task_type)
    rows = q.order_by(FeatureSetVersion.created_at.desc()).limit(50).all()
    return [
        {
            "id": f.id,
            "task_type": f.task_type,
            "version": f.version,
            "schema_hash": f.schema_hash,
            "features": f.features_json,
            "transformations": f.transformations_json,
            "dataset_id": f.dataset_id,
            "created_at": f.created_at.isoformat(),
        }
        for f in rows
    ]


@router.get("/{run_id}/model-card")
def get_model_card(
    run_id: int,
    user: User = Depends(require_scope("models:read")),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    run = db.query(MLModelRun).filter(MLModelRun.id == run_id).first()
    if not run:
        raise NotFoundError(f"Model run id={run_id} not found.")
    assert_tenant_resource_access(
        user, run.organization_id, is_synthetic=(run.organization_id is None), resource_label="model run"
    )
    if run.model_card_json:
        return run.model_card_json
    from mlops.governance import build_model_card

    ds = db.query(Dataset).filter(Dataset.id == run.dataset_id).first() if run.dataset_id else None
    return build_model_card(
        task_type=run.task_type,
        algorithm=run.algorithm,
        model_version=run.model_version or f"v{run.id}",
        dataset=ds,
        feature_set_version=run.feature_set_version,
        hyperparameters=run.hyperparameters_json or {},
        metrics=run.metrics_json or {},
        promotion_gate=run.promotion_gate_json or {"passed": run.promotion_gate_passed, "checks": []},
        feature_importance=run.feature_importance_json,
        artifact_sha256=run.artifact_sha256,
        hpo_summary=run.hpo_summary_json,
    )


@router.get("/{run_id}/explainability")
def get_explainability_report(
    run_id: int,
    user: User = Depends(require_scope("models:read")),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    run = db.query(MLModelRun).filter(MLModelRun.id == run_id).first()
    if not run:
        raise NotFoundError(f"Model run id={run_id} not found.")
    assert_tenant_resource_access(
        user, run.organization_id, is_synthetic=(run.organization_id is None), resource_label="model run"
    )
    fi = run.feature_importance_json or {}

    return {
        "model_run_id": run.id,
        "task_type": run.task_type,
        "algorithm": run.algorithm,
        "model_version": run.model_version,
        "shap_method": fi.get("shap_method", "unavailable"),
        "note": fi.get("note", ""),
        "global_feature_importance": fi.get("features", []),
        "training_schema_features": (run.training_schema_json or {}).get("feature_columns", []),
    }


@router.get("/{run_id}/lineage")
def get_model_lineage(
    run_id: int,
    user: User = Depends(require_scope("models:read")),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    run = db.query(MLModelRun).filter(MLModelRun.id == run_id).first()
    if not run:
        raise NotFoundError(f"Model run id={run_id} not found.")
    assert_tenant_resource_access(
        user, run.organization_id, is_synthetic=(run.organization_id is None), resource_label="model run"
    )
    from mlops.governance import build_model_lineage

    return build_model_lineage(db, run)


@router.post("/{run_id}/verify-integrity")
def verify_model_artifact(
    run_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    run = db.query(MLModelRun).filter(MLModelRun.id == run_id).first()
    if not run:
        raise NotFoundError(f"Model run id={run_id} not found.")
    assert_tenant_resource_access(
        user, run.organization_id, is_synthetic=(run.organization_id is None), resource_label="model run"
    )
    from mlops.governance import verify_artifact_integrity

    return {
        "model_run_id": run.id,
        "algorithm": run.algorithm,
        **verify_artifact_integrity(run.artifact_path, run.artifact_sha256),
    }


@router.post("/{run_id}/promote", response_model=MLModelRunOut)
def promote_model(
    run_id: int,
    payload: ChampionActionRequest,
    admin: User = Depends(require_roles(["admin"])),
    db: Session = Depends(get_db),
) -> MLModelRunOut:
    run = db.query(MLModelRun).filter(MLModelRun.id == run_id).first()
    if run:
        assert_tenant_resource_access(
            admin, run.organization_id, is_synthetic=(run.organization_id is None), resource_label="model run"
        )
    promoted = training_service.promote_champion_model(
        db,
        model_run_id=run_id,
        actor=admin,
        reason=payload.reason or "Promoted after evaluation",
        is_rollback=False,
        force_override=payload.force_override,
    )
    return MLModelRunOut.model_validate(promoted)


@router.post("/{run_id}/rollback", response_model=MLModelRunOut)
def rollback_model(
    run_id: int,
    payload: ChampionActionRequest,
    admin: User = Depends(require_roles(["admin"])),
    db: Session = Depends(get_db),
) -> MLModelRunOut:
    run = db.query(MLModelRun).filter(MLModelRun.id == run_id).first()
    if run:
        assert_tenant_resource_access(
            admin, run.organization_id, is_synthetic=(run.organization_id is None), resource_label="model run"
        )
    rolled = training_service.promote_champion_model(
        db,
        model_run_id=run_id,
        actor=admin,
        reason=payload.reason or "Manual champion rollback",
        is_rollback=True,
    )
    return MLModelRunOut.model_validate(rolled)
