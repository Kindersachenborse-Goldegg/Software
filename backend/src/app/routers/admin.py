from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import AdminUser
from app.models import Voucher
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
