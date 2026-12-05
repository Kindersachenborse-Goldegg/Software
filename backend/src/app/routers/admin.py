from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import AdminUser
from app.models import AuditEvent, User, Voucher
from app.schemas.base import CamelModel
from app.schemas.voucher import VoucherCreate, VoucherRead

router = APIRouter(prefix="/admin", tags=["admin"])

Db = Annotated[Session, Depends(get_db)]


@router.post("/vouchers", status_code=status.HTTP_201_CREATED)
def create_voucher(data: VoucherCreate, user: AdminUser, db: Db) -> VoucherRead:
    if db.scalar(select(Voucher.id).where(Voucher.code == data.code)):
        raise HTTPException(status.HTTP_409_CONFLICT, "Gutschein existiert bereits")
    row = Voucher(code=data.code, value=data.value, created_by=user.id)
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


class AuditRead(CamelModel):
    id: int
    created_at: datetime
    actor_id: int | None
    actor_nickname: str | None
    action: str
    subject_type: str
    subject_id: int
    detail: str


@router.get("/audit")
def get_audit(
    user: AdminUser,
    db: Db,
    limit: Annotated[int, Query(ge=1, le=500)] = 100,
) -> list[AuditRead]:
    if user.role != "admin":
        raise HTTPException(status.HTTP_403_FORBIDDEN, "nur für admins")
    rows = db.execute(
        select(AuditEvent, User.username)
        .outerjoin(User, User.id == AuditEvent.actor_id)
        .order_by(AuditEvent.id.desc())
        .limit(limit)
    ).all()
    return [
        AuditRead(
            id=event.id,
            created_at=event.created_at,
            actor_id=event.actor_id,
            actor_nickname=nickname,
            action=event.action,
            subject_type=event.subject_type,
            subject_id=event.subject_id,
            detail=event.detail,
        )
        for event, nickname in rows
    ]
