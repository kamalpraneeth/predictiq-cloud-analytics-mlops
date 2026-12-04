"""User activity and system audit logging service."""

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
    metadata: Optional[Dict[str, Any]] = None,
    commit: bool = True,
) -> ActivityLog:
    entry = ActivityLog(
        user_id=user.id if user else None,
        user_email=user.email if user else None,
        action=action,
        category=category,
        description=description,
        metadata_json=metadata,
    )
    db.add(entry)
    if commit:
        db.commit()
        db.refresh(entry)
    return entry
