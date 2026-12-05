from datetime import UTC, datetime
from decimal import Decimal
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.audit import record
from app.core.database import get_db
from app.core.deps import InternalUser
from app.models import Item, Sale, SaleItem, Voucher
from app.schemas.sale import SaleCreate, SaleItemRead, SaleRead

router = APIRouter(prefix="/internal", tags=["checkout"])

Db = Annotated[Session, Depends(get_db)]
CENT = Decimal("0.01")


def _money(value: Decimal) -> Decimal:
    return value.quantize(CENT)


def _split_discount(prices: list[Decimal], discount: Decimal) -> list[Decimal]:
    # work in cents so the shares add up to the discount exactly
    if discount <= 0 or not prices:
        return [Decimal("0.00")] * len(prices)
    price_cents = [int((_money(price) * 100).to_integral_value()) for price in prices]
    total_cents = sum(price_cents)
    discount_cents = min(int((_money(discount) * 100).to_integral_value()), total_cents)
    shares = [cents * discount_cents // total_cents for cents in price_cents]
    leftover = discount_cents - sum(shares)
    remainders = [cents * discount_cents % total_cents for cents in price_cents]
    order = sorted(
        range(len(prices)),
        key=lambda index: (-remainders[index], -price_cents[index], index),
    )
    for step in range(leftover):
        shares[order[step]] += 1
    return [(Decimal(cents) / 100).quantize(CENT) for cents in shares]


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

    voucher = None
    if data.voucher_code:
        voucher = db.scalar(
            select(Voucher).where(Voucher.code == data.voucher_code).with_for_update()
        )
        if voucher is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Gutschein nicht gefunden")
        if voucher.redeemed_at is not None:
            raise HTTPException(
                status.HTTP_409_CONFLICT, "Gutschein wurde bereits eingelöst"
            )

    sold_at = datetime.now(UTC)
    total = _money(sum((item.price for item in chosen), Decimal(0)))
    discount = (
        _money(min(voucher.value, total)) if voucher is not None else Decimal("0.00")
    )
    shares = _split_discount([item.price for item in chosen], discount)
    sale = Sale(
        actor_id=user.id,
        total=total,
        discount=discount,
        voucher_code=voucher.code if voucher is not None else None,
    )
    db.add(sale)
    db.flush()
    if voucher is not None:
        voucher.redeemed_at = sold_at
        voucher.sale_id = sale.id
    lines: list[SaleItemRead] = []
    for item, share in zip(chosen, shares, strict=True):
        item.sold_at = sold_at
        db.add(
            SaleItem(
                sale_id=sale.id,
                item_id=item.id,
                price=item.price,
                discount=share,
            )
        )
        lines.append(
            SaleItemRead(
                barcode=int(item.barcode or 0),
                name=item.name,
                price=item.price,
                discount=share,
                seller_nickname=item.list.user.username,
            )
        )
    record(
        db,
        user.id,
        "sale",
        "sale",
        sale.id,
        f"Verkauf {sale.id}, {len(chosen)} Artikel, Summe {total}, Abzug {discount}",
    )
    if voucher is not None:
        record(
            db,
            user.id,
            "voucher",
            "voucher",
            voucher.id,
            f"Gutschein {voucher.code} über {voucher.value} bei Verkauf {sale.id}",
        )
    db.commit()
    db.refresh(sale)
    return SaleRead(
        id=sale.id,
        created_at=sale.created_at,
        total=sale.total,
        discount=sale.discount,
        due=_money(sale.total - sale.discount),
        voucher_code=sale.voucher_code,
        items=lines,
    )
