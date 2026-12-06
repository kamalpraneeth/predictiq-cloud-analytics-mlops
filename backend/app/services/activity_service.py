"""Tenant-aware user activity and security audit logging service."""

from typing import Any, Dict, Optional

from sqlalchemy.orm import Session

from app.models.activity_log import ActivityLog
from app.models.user import User


def record_activity(
    db: Session,
    *,
    action: str,
    category: str,
    description: str,
    user: Optional[User] = None,
    organization_id: Optional[int] = None,
    resource_type: Optional[str] = None,
    resource_id: Optional[str] = None,
    ip_address: Optional[str] = None,
    status: str = "success",
    metadata: Optional[Dict[str, Any]] = None,
    commit: bool = True,
) -> ActivityLog:
    resolved_org = organization_id if organization_id is not None else (user.organization_id if user else None)
    entry = ActivityLog(
        user_id=user.id if user else None,
        organization_id=resolved_org,
        user_email=user.email if user else None,
        action=action,
        category=category,
        resource_type=resource_type,
        resource_id=str(resource_id) if resource_id is not None else None,
        ip_address=ip_address,
        status=status,
        description=description,
        metadata_json=metadata,
    )
    db.add(entry)
    if commit:
        db.commit()
        db.refresh(entry)
    return entry
