from __future__ import annotations

from collections.abc import Mapping
from sqlalchemy.orm import Session

from app.models import BehaviorEvent, User


def record_event(db: Session, user: User | None, event_type: str, *, query_text: str = "",
                 result_count: int = 0, success: bool = True, duration_ms: int = 0,
                 doc_id: str = "", chunk_id: str = "", project_id: str = "",
                 category: str = "", metadata: Mapping | None = None) -> None:
    """Best-effort append-only telemetry; never breaks the user operation."""
    try:
        db.add(BehaviorEvent(tenant_id=user.tenant_id if user else "default",
            user_id=user.id if user else None, username=user.username if user else "anonymous",
            event_type=event_type, query_text=query_text[:4000], result_count=result_count,
            success=success, duration_ms=duration_ms, doc_id=doc_id, chunk_id=chunk_id,
            project_id=project_id, category=category, metadata_json=dict(metadata or {})))
        db.commit()
    except Exception:
        db.rollback()
