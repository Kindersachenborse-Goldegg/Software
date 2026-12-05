from datetime import datetime
from decimal import Decimal
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import AdminUser
from app.models import AuditEvent, Item, List, SaleItem, User, Voucher
from app.schemas.base import CamelModel
from app.schemas.settlement import SettlementRead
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


def _as_decimal(value: object) -> Decimal:
    return Decimal(0) if value is None else Decimal(value)


@router.get("/settlements")
def get_settlements(user: AdminUser, db: Db) -> list[SettlementRead]:
    if user.role != "admin":
        raise HTTPException(status.HTTP_403_FORBIDDEN, "nur für admins")
    sellers = db.scalars(
        # id is the seller number
        select(User).where(User.role == "seller").order_by(User.id)
    ).all()
    grouped = db.execute(
        select(
            List.user_id,
            func.count(SaleItem.id),
            func.coalesce(func.sum(SaleItem.price), 0),
            func.coalesce(func.sum(SaleItem.discount), 0),
        )
        .join(Item, SaleItem.item_id == Item.id)
        .join(List, Item.list_id == List.id)
        .group_by(List.user_id)
    ).all()
    totals = {
        user_id: (count, sold, discount) for user_id, count, sold, discount in grouped
    }
    rows = []
    for seller in sellers:
        count, sold, discount = totals.get(seller.id, (0, 0, 0))
        sold_total = _as_decimal(sold)
        voucher_total = _as_decimal(discount)
        rows.append(
            SettlementRead(
                user_id=seller.id,
                nickname=seller.username,
                firstname=seller.firstname,
                lastname=seller.lastname,
                sold_count=int(count),
                sold_total=sold_total,
                voucher_total=voucher_total,
                owed=sold_total - voucher_total,
            )
        )
    return rows
