"""Patient-data audit trail for File 1.

Records WHO did WHAT to WHICH record. Metadata only — never the sensitive values
themselves. Audit failures must NOT break the user's action (fail-open): if the
write fails we log it and move on, so a logging fault can never block patient care.
"""
import logging
from typing import Optional
from fastapi import Request
from sqlalchemy.orm import Session
from app.models.db_models import AuditLog, User

logger = logging.getLogger("clinic.audit")


def record_audit(
    db: Session,
    actor: Optional[User],
    action: str,
    target_type: Optional[str] = None,
    target_id: Optional[str] = None,
    request: Optional[Request] = None,
) -> None:
    """Write one audit row. Commits its own entry so it survives even if the
    surrounding request later rolls back. Never raises to the caller.

    action: dotted verb, e.g. "patient.view", "patient.update", "assessment.create".
    """
    try:
        ip = None
        if request is not None and request.client is not None:
            ip = request.client.host
        entry = AuditLog(
            actor_id=actor.id if actor else None,
            actor_role=actor.role if actor else None,
            action=action,
            target_type=target_type,
            target_id=target_id,
            ip_address=ip,
        )
        db.add(entry)
        db.commit()
    except Exception:
        # Fail-open: never let an audit problem break the user's request.
        logger.exception("Failed to write audit entry: %s", action)
        try:
            db.rollback()
        except Exception:
            pass
