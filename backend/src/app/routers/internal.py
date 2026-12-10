from datetime import UTC, datetime
from decimal import Decimal
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import JSONResponse
from sqlalchemy import String, cast, or_, select
from sqlalchemy.orm import Session, joinedload, selectinload

from app.config import Settings, get_settings
from app.db import get_db, record_audit
from app.models import Item, List, Sale, SaleItem, Voucher
from app.schemas import (
    ImportItem,
    InternalItem,
    InternalList,
    ReceiptRead,
    ReceiptRef,
    ReceiptVoucher,
    SaleNoteUpdate,
    ScanBarcode,
    UserRead,
)
from app.security import InternalUser

router = APIRouter(prefix="/internal", tags=["internal"])

Db = Annotated[Session, Depends(get_db)]
AppSettings = Annotated[Settings, Depends(get_settings)]
CENT = Decimal("0.01")


def _internal_item(item: Item, sale_list: List, max_items: int) -> InternalItem:
    ordered = sorted(sale_list.items, key=lambda row: row.id)
    position = next(
        index for index, row in enumerate(ordered, start=1) if row.id == item.id
    )
    sale = item.sale_item.sale if item.sale_item is not None else None
    return InternalItem(
        name=item.name,
        size=item.size or "",
        price=item.price,
        deleted=item.deleted,
        imported=item.imported,
        returned=item.returned,
        barcode=int(item.barcode or 0),
        position_in_list=position,
        receipt=_receipt_ref(sale),
        list=InternalList(
            name=sale_list.name,
            id=sale_list.id,
            item_count=sum(not row.deleted for row in sale_list.items),
            imported_count=sum(bool(row.imported) for row in sale_list.items),
            max_item_count=max_items,
            user=UserRead.model_validate(sale_list.user),
        ),
    )


@router.post("/import")
def import_item(
    data: ImportItem, user: InternalUser, db: Db, settings: AppSettings
) -> JSONResponse:
    if user.role != "internal":
        raise HTTPException(status.HTTP_403_FORBIDDEN, "nur für mitarbeiter")
    item = db.scalar(
        select(Item).where(Item.barcode == str(data.barcode)).with_for_update()
    )
    if item is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Artikel nicht gefunden")

    sale_list = db.scalar(
        select(List)
        .where(List.id == item.list_id)
        .options(selectinload(List.items), joinedload(List.user))
    )
    if item.deleted:
        code = 410
    elif item.imported:
        code = 306
    else:
        item.imported = True
        code = status.HTTP_200_OK
        record_audit(
            db,
            user.id,
            "import",
            "item",
            item.id,
            f"Barcode {item.barcode} angenommen",
        )
    db.commit()
    # reload after commit so the counts see the new imported flag
    sale_list = db.scalar(
        select(List)
        .where(List.id == item.list_id)
        .options(selectinload(List.items), joinedload(List.user))
    )
    item = db.scalar(select(Item).where(Item.id == item.id))
    if sale_list is None or item is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Artikel nicht gefunden")
    body = _internal_item(item, sale_list, settings.max_items_per_list)
    return JSONResponse(
        status_code=code, content=body.model_dump(mode="json", by_alias=True)
    )


@router.get("/search")
def search_items(
    user: InternalUser,
    db: Db,
    settings: AppSettings,
    query: str = "",
) -> list[InternalItem]:
    term = query.strip()
    if not term:
        return []

    pattern = f"%{term}%"
    price_pattern = f"%{term.replace(',', '.')}%"
    rows = db.scalars(
        select(Item)
        .where(
            or_(
                Item.name.ilike(pattern),
                Item.size.ilike(pattern),
                Item.barcode.ilike(pattern),
                cast(Item.price, String).ilike(price_pattern),
            )
        )
        .order_by(Item.id)
        .options(
            joinedload(Item.list).selectinload(List.items),
            joinedload(Item.list).joinedload(List.user),
            joinedload(Item.sale_item).joinedload(SaleItem.sale),
        )
    ).unique()
    return [
        _internal_item(item, item.list, settings.max_items_per_list) for item in rows
    ]


def _money(value: Decimal) -> Decimal:
    return value.quantize(CENT)


def _note(value: str | None) -> str:
    return value or ""


def _receipt_ref(sale: Sale | None) -> ReceiptRef | None:
    if sale is None:
        return None
    return ReceiptRef(id=sale.id, note=_note(sale.note), total=sale.total)


def _receipt_response(db: Session, sale_id: int, max_items: int) -> ReceiptRead:
    sale = db.scalar(
        select(Sale)
        .where(Sale.id == sale_id)
        .options(
            selectinload(Sale.items)
            .joinedload(SaleItem.item)
            .joinedload(Item.list)
            .selectinload(List.items),
            selectinload(Sale.items)
            .joinedload(SaleItem.item)
            .joinedload(Item.list)
            .joinedload(List.user),
            selectinload(Sale.items)
            .joinedload(SaleItem.item)
            .joinedload(Item.sale_item),
            selectinload(Sale.vouchers),
        )
    )
    if sale is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Rechnung nicht gefunden")
    ordered_items = sorted(sale.items, key=lambda line: line.id)
    ordered_vouchers = sorted(sale.vouchers, key=lambda voucher: voucher.id)
    return ReceiptRead(
        id=sale.id,
        note=_note(sale.note),
        total=sale.total,
        discount=sale.discount,
        due=_money(sale.total - sale.discount),
        items=[
            _internal_item(line.item, line.item.list, max_items)
            for line in ordered_items
        ],
        vouchers=[
            ReceiptVoucher(id=row.id, code=row.code, discount=row.value)
            for row in ordered_vouchers
        ],
    )


def _sell_item(
    db: Session, sale: Sale, item: Item, actor_id: int, now: datetime
) -> None:
    if item.deleted:
        raise HTTPException(
            status.HTTP_409_CONFLICT, "Artikel wurde vom Verkäufer gelöscht"
        )
    if not item.imported:
        raise HTTPException(
            status.HTTP_409_CONFLICT, "Artikel wurde noch nicht angenommen"
        )
    if item.sold_at is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, "Artikel ist bereits verkauft")
    item.sold_at = now
    db.add(SaleItem(sale_id=sale.id, item_id=item.id, price=item.price))
    sale.total = _money(sale.total + item.price)
    record_audit(
        db,
        actor_id,
        "sale",
        "sale",
        sale.id,
        f"Verkauf {sale.id}, Artikel {item.barcode} ({item.price})",
    )


def _redeem_voucher(
    db: Session, sale: Sale, barcode: str, actor_id: int, now: datetime
) -> None:
    voucher = db.scalar(
        select(Voucher).where(Voucher.code == barcode).with_for_update()
    )
    if voucher is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Barcode nicht gefunden")
    if voucher.redeemed_at is not None:
        raise HTTPException(
            status.HTTP_409_CONFLICT, "Gutschein wurde bereits eingelöst"
        )
    voucher.redeemed_at = now
    voucher.sale_id = sale.id
    sale.discount = _money(sale.discount + voucher.value)
    record_audit(
        db,
        actor_id,
        "voucher",
        "voucher",
        voucher.id,
        f"Gutschein {voucher.code} über {voucher.value} bei Verkauf {sale.id}",
    )


def _unsell_item(db: Session, sale: Sale, item: Item, actor_id: int) -> None:
    line = db.scalar(
        select(SaleItem)
        .where(SaleItem.sale_id == sale.id, SaleItem.item_id == item.id)
        .with_for_update()
    )
    if line is None:
        raise HTTPException(
            status.HTTP_409_CONFLICT, "Artikel nicht in dieser Rechnung enthalten"
        )
    item.sold_at = None
    sale.total = _money(sale.total - line.price)
    db.delete(line)
    record_audit(
        db,
        actor_id,
        "sale",
        "sale",
        sale.id,
        f"Verkauf {sale.id}, Artikel {item.barcode} storniert ({line.price})",
    )


def _unredeem_voucher(db: Session, sale: Sale, barcode: str, actor_id: int) -> None:
    voucher = db.scalar(
        select(Voucher).where(Voucher.code == barcode).with_for_update()
    )
    if voucher is None or voucher.sale_id != sale.id:
        raise HTTPException(
            status.HTTP_409_CONFLICT, "Artikel nicht in dieser Rechnung enthalten"
        )
    sale.discount = _money(sale.discount - voucher.value)
    voucher.redeemed_at = None
    voucher.sale_id = None
    record_audit(
        db,
        actor_id,
        "voucher",
        "voucher",
        voucher.id,
        f"Gutschein {voucher.code} von Verkauf {sale.id} storniert",
    )


@router.post("/receipt", status_code=status.HTTP_201_CREATED)
def create_sale(user: InternalUser, db: Db, settings: AppSettings) -> ReceiptRead:
    sale = Sale(actor_id=user.id, total=Decimal("0.00"), discount=Decimal("0.00"))
    db.add(sale)
    db.commit()
    return _receipt_response(db, sale.id, settings.max_items_per_list)


@router.get("/receipt/{sale_id}")
def get_sale(
    sale_id: int, user: InternalUser, db: Db, settings: AppSettings
) -> ReceiptRead:
    return _receipt_response(db, sale_id, settings.max_items_per_list)


@router.patch("/receipt/{sale_id}")
def update_sale_note(
    sale_id: int,
    data: SaleNoteUpdate,
    user: InternalUser,
    db: Db,
    settings: AppSettings,
) -> ReceiptRead:
    sale = db.get(Sale, sale_id)
    if sale is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Rechnung nicht gefunden")
    sale.note = data.note
    db.commit()
    return _receipt_response(db, sale_id, settings.max_items_per_list)


@router.post("/receipt/{sale_id}")
def scan_into_sale(
    sale_id: int,
    data: ScanBarcode,
    user: InternalUser,
    db: Db,
    settings: AppSettings,
) -> ReceiptRead:
    sale = db.scalar(select(Sale).where(Sale.id == sale_id).with_for_update())
    if sale is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Rechnung nicht gefunden")

    now = datetime.now(UTC)
    item = db.scalar(select(Item).where(Item.barcode == data.barcode).with_for_update())
    if item is not None:
        _sell_item(db, sale, item, user.id, now)
    else:
        _redeem_voucher(db, sale, data.barcode, user.id, now)

    db.commit()
    return _receipt_response(db, sale.id, settings.max_items_per_list)


@router.delete("/receipt/{sale_id}/{barcode}")
def remove_from_sale(
    sale_id: int,
    barcode: str,
    user: InternalUser,
    db: Db,
    settings: AppSettings,
) -> ReceiptRead:
    # a scan commits sold_at immediately, so a wrong beep has to be reversible
    cleaned = barcode.strip().upper()
    if not cleaned:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Barcode ungültig")

    sale = db.scalar(select(Sale).where(Sale.id == sale_id).with_for_update())
    if sale is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Rechnung nicht gefunden")

    item = db.scalar(select(Item).where(Item.barcode == cleaned).with_for_update())
    if item is not None:
        _unsell_item(db, sale, item, user.id)
    else:
        _unredeem_voucher(db, sale, cleaned, user.id)

    db.commit()
    return _receipt_response(db, sale.id, settings.max_items_per_list)
