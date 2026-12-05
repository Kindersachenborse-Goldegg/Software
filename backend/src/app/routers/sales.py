from datetime import UTC, datetime
from decimal import Decimal
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import InternalUser
from app.models import Item, Sale, SaleItem
from app.schemas.sale import SaleCreate, SaleItemRead, SaleRead

router = APIRouter(prefix="/internal", tags=["checkout"])

Db = Annotated[Session, Depends(get_db)]
CENT = Decimal("0.01")


def _money(value: Decimal) -> Decimal:
    return value.quantize(CENT)


def _lock_items(db: Session, codes: list[str]) -> list[Item]:
    # lock in id order so two registers cannot deadlock on the same articles
    rows = db.scalars(
        select(Item).where(Item.barcode.in_(codes)).order_by(Item.id).with_for_update()
    ).all()
    return list(rows)


def _check_item(item: Item) -> None:
    if item.deleted:
        raise HTTPException(410, "Artikel wurde vom Verkäufer gelöscht")
    if not item.imported:
        raise HTTPException(
            status.HTTP_409_CONFLICT, "Artikel wurde noch nicht angenommen"
        )
    if item.sold_at is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, "Artikel ist bereits verkauft")


@router.post("/sales", status_code=status.HTTP_201_CREATED)
def create_sale(data: SaleCreate, user: InternalUser, db: Db) -> SaleRead:
    codes = [str(barcode) for barcode in data.barcodes]
    locked = _lock_items(db, codes)
    by_code = {row.barcode: row for row in locked}
    chosen: list[Item] = []
    for code in codes:
        item = by_code.get(code)
        if item is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Artikel nicht gefunden")
        _check_item(item)
        chosen.append(item)

    sold_at = datetime.now(UTC)
    total = _money(sum((item.price for item in chosen), Decimal(0)))
    sale = Sale(actor_id=user.id, total=total, discount=Decimal("0.00"))
    db.add(sale)
    db.flush()
    lines: list[SaleItemRead] = []
    for item in chosen:
        item.sold_at = sold_at
        db.add(
            SaleItem(
                sale_id=sale.id,
                item_id=item.id,
                price=item.price,
                discount=Decimal("0.00"),
            )
        )
        lines.append(
            SaleItemRead(
                barcode=int(item.barcode or 0),
                name=item.name,
                price=item.price,
                discount=Decimal("0.00"),
                seller_nickname=item.list.user.username,
            )
        )
    db.commit()
    db.refresh(sale)
    return SaleRead(
        id=sale.id,
        created_at=sale.created_at,
        total=sale.total,
        discount=sale.discount,
        due=_money(sale.total - sale.discount),
        items=lines,
    )
