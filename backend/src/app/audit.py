from sqlalchemy.orm import Session

from app.models import AuditEvent


def record(
    db: Session,
    actor_id: int,
    action: str,
    subject_type: str,
    subject_id: int,
    detail: str,
) -> None:
    db.add(
        AuditEvent(
            actor_id=actor_id,
            action=action,
            subject_type=subject_type,
            subject_id=subject_id,
            detail=detail,
        )
    )
