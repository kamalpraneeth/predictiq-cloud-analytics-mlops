"""Unified multi-tenant dataset, warehouse, ML, RAG, and report scoping utilities."""

from __future__ import annotations

import re
from typing import List, Optional, Tuple

from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.api.deps import assert_tenant_resource_access
from app.core.exceptions import NotFoundError
from app.models.dataset import Dataset
from app.models.user import User

_TENANT_KEY_RE = re.compile(r"^ORG\d+::(?:DS\d+::)?")


def is_demo_or_viewer(user: Optional[User]) -> bool:
    """Return True when the session must be restricted strictly to read-only synthetic demo data."""
    return bool(user and (user.email == "demo@predictiq.ai" or user.role == "viewer"))


def make_tenant_key(
    organization_id: Optional[int],
    raw_value: str,
    *,
    is_synthetic: bool,
    dataset_id: Optional[int] = None,
) -> str:
    """Namespace natural keys for tenant-owned non-synthetic records so distinct orgs never collide."""
    clean = str(raw_value).strip()
    if is_synthetic or organization_id is None:
        return clean
    if dataset_id is not None:
        return f"ORG{organization_id}::DS{dataset_id}::{clean}"
    return f"ORG{organization_id}::{clean}"


def strip_tenant_key_prefix(value: Optional[str]) -> str:
    """Strip internal multi-tenant namespace prefix before displaying IDs in API responses or exports."""
    if value is None:
        return ""
    return _TENANT_KEY_RE.sub("", str(value), count=1)


def org_has_cleaned_private_datasets(
    db: Session,
    organization_id: Optional[int],
    *,
    dataset_type: Optional[str] = None,
) -> bool:
    """Return True if an organization owns at least one ETL-cleaned non-synthetic dataset."""
    if organization_id is None:
        return False
    q = db.query(Dataset.id).filter(
        Dataset.organization_id == organization_id,
        Dataset.is_synthetic.is_(False),
        Dataset.status == "cleaned",
    )
    if dataset_type:
        q = q.filter(Dataset.dataset_type == dataset_type)
    return q.first() is not None


def resolve_scoped_dataset_ids(
    db: Session,
    *,
    organization_id: Optional[int] = None,
    dataset_type: Optional[str] = None,
    dataset_id: Optional[int] = None,
    only_synthetic: bool = False,
    user: Optional[User] = None,
) -> Tuple[Optional[List[int]], bool]:
    """Resolve accessible dataset IDs and whether the caller is in private tenant workspace mode.

    Returns ``(dataset_ids, using_private_workspace)``:
    - ``dataset_ids is None`` means unscoped internal call (no organization context provided).
    - ``using_private_workspace == True`` means the organization owns cleaned private datasets
      (or explicitly selected one), so synthetic demo records MUST NOT bleed into calculations.
    """
    if user is not None:
        if organization_id is None:
            organization_id = user.organization_id
        if is_demo_or_viewer(user):
            only_synthetic = True

    if dataset_id is not None:
        ds = db.query(Dataset).filter(Dataset.id == dataset_id).first()
        if not ds:
            raise NotFoundError(f"Dataset id={dataset_id} not found.")
        if user is not None:
            assert_tenant_resource_access(
                user,
                ds.organization_id,
                is_synthetic=ds.is_synthetic,
                resource_label="dataset",
            )
        elif only_synthetic and not ds.is_synthetic:
            raise NotFoundError(f"Dataset id={dataset_id} not found.")
        elif (
            organization_id is not None
            and ds.organization_id is not None
            and ds.organization_id != organization_id
        ):
            raise NotFoundError(f"Dataset id={dataset_id} not found.")
        return [ds.id], not bool(ds.is_synthetic)

    if only_synthetic:
        q = db.query(Dataset.id).filter(Dataset.is_synthetic.is_(True))
        if dataset_type:
            q = q.filter(Dataset.dataset_type == dataset_type)
        return [int(r[0]) for r in q.all()], False

    if organization_id is None:
        return None, False

    has_private = org_has_cleaned_private_datasets(db, organization_id)
    if has_private:
        q = db.query(Dataset.id).filter(
            Dataset.organization_id == organization_id,
            Dataset.is_synthetic.is_(False),
            Dataset.status == "cleaned",
        )
        if dataset_type:
            q = q.filter(Dataset.dataset_type == dataset_type)
        return [int(r[0]) for r in q.all()], True

    # Organization has no cleaned private datasets yet -> fall back cleanly to synthetic demo data
    q = db.query(Dataset.id).filter(
        Dataset.is_synthetic.is_(True),
        or_(Dataset.organization_id == organization_id, Dataset.organization_id.is_(None)),
    )
    if dataset_type:
        q = q.filter(Dataset.dataset_type == dataset_type)
    ids = [int(r[0]) for r in q.all()]
    if not ids:
        # Also cover seeded synthetic datasets owned by the default demo organization
        q_any_syn = db.query(Dataset.id).filter(Dataset.is_synthetic.is_(True))
        if dataset_type:
            q_any_syn = q_any_syn.filter(Dataset.dataset_type == dataset_type)
        ids = [int(r[0]) for r in q_any_syn.all()]
    return ids, False


def filter_org_scoped_query(
    db: Session,
    query,
    model_cls,
    *,
    organization_id: Optional[int] = None,
    only_synthetic: bool = False,
    private_workspace: Optional[bool] = None,
):
    """Apply strict tenant scoping to MLModelRun / PredictionResult / MonitoringReport queries."""
    if only_synthetic:
        if hasattr(model_cls, "dataset_id"):
            syn_ds_ids = [
                int(r[0]) for r in db.query(Dataset.id).filter(Dataset.is_synthetic.is_(True)).all()
            ]
            return query.filter(
                or_(
                    model_cls.dataset_id.in_(syn_ds_ids) if syn_ds_ids else False,
                    model_cls.dataset_id.is_(None) & model_cls.organization_id.is_(None),
                )
            )
        if organization_id is not None:
            return query.filter(
                or_(
                    model_cls.organization_id == organization_id,
                    model_cls.organization_id.is_(None),
                )
            )
        return query

    if organization_id is None:
        return query

    is_priv = (
        private_workspace
        if private_workspace is not None
        else org_has_cleaned_private_datasets(db, organization_id)
    )
    if is_priv:
        return query.filter(model_cls.organization_id == organization_id)

    return query.filter(
        or_(
            model_cls.organization_id == organization_id,
            model_cls.organization_id.is_(None),
        )
    )
