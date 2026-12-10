from collections.abc import Iterator

from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session, sessionmaker

from app.config import get_settings
from app.models import AuditEvent

LOCK_REGISTER = 1
LOCK_USER_LISTS = 2
LOCK_BARCODE = 3
LOCK_LIST_ITEMS = 4

engine = create_engine(get_settings().database_url, pool_pre_ping=True)

SessionLocal = sessionmaker(bind=engine, autoflush=False)


def get_db() -> Iterator[Session]:
    with SessionLocal() as db:
        yield db


def advisory_lock(db: Session, key: int, subkey: int | None = None) -> None:
    if subkey is None:
        db.execute(text("SELECT pg_advisory_xact_lock(:key)"), {"key": key})
    else:
        db.execute(
            text("SELECT pg_advisory_xact_lock(:key, :subkey)"),
            {"key": key, "subkey": subkey},
        )


def record_audit(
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
