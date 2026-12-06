import secrets
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session, joinedload

from app.core.config import Settings, get_settings
from app.core.database import get_db
from app.core.deps import SellerUser
from app.models import Item
from app.present import seller_list
from app.routers.lists import owned_list
from app.schemas.item import ItemCreate, ItemDeleted
from app.schemas.seller import SellerList

router = APIRouter(tags=["items"])

Db = Annotated[Session, Depends(get_db)]
AppSettings = Annotated[Settings, Depends(get_settings)]


def _lock_list(db: Session, list_id: int) -> None:
    # one add or restore at a time for this list, or two can both pass the item cap.
    # namespace 4 stays off the register lock (1) and the list-cap lock (2, user).
    db.execute(
        text("SELECT pg_advisory_xact_lock(:namespace, :list_id)"),
        {"namespace": 4, "list_id": list_id},
    )


def _active_count(db: Session, list_id: int) -> int:
    return (
        db.scalar(
            select(func.count()).where(Item.list_id == list_id, Item.deleted.is_(False))
        )
        or 0
    )


def _new_barcode(db: Session) -> str:
    # lock 3 is held until commit, so two creates can't take the same barcode.
    db.execute(text("SELECT pg_advisory_xact_lock(3)"))
    while True:
        code = str(secrets.randbelow(9_000_000_000_000) + 1_000_000_000_000)
        if db.scalar(select(Item.id).where(Item.barcode == code)) is None:
            return code


def _reject_locked(row: Item) -> None:
    if row.sold_at is not None:
        raise HTTPException(
            status.HTTP_403_FORBIDDEN, "verkaufte Artikel können nicht geändert werden"
        )
    if row.imported:
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            "angenommene Artikel können nicht geändert werden",
        )


@router.post("/list/{list_id}")
def add_item(
    list_id: int, data: ItemCreate, user: SellerUser, db: Db, settings: AppSettings
) -> SellerList:
    owned_list(db, user.id, list_id)
    _lock_list(db, list_id)
    if _active_count(db, list_id) >= settings.max_items_per_list:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "keine Artikel mehr frei")

    db.add(
        Item(
            list_id=list_id,
            name=data.name,
            description=data.description,
            price=data.price,
            size=data.size,
            color=data.color,
            barcode=_new_barcode(db),
        )
    )
    db.commit()
    return seller_list(owned_list(db, user.id, list_id), settings.max_items_per_list)


@router.post("/item/{barcode}")
def set_item_deleted(
    barcode: int, data: ItemDeleted, user: SellerUser, db: Db, settings: AppSettings
) -> SellerList:
    row = db.scalar(
        select(Item)
        .where(Item.barcode == str(barcode))
        .options(joinedload(Item.list))
        .with_for_update(of=Item)
    )
    if row is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Artikel nicht gefunden")
    if row.list.user_id != user.id:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "nur eigene Listen")
    _reject_locked(row)
    if data.deleted is False and row.deleted:
        _lock_list(db, row.list_id)
        if _active_count(db, row.list_id) >= settings.max_items_per_list:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "keine Artikel mehr frei")
    row.deleted = data.deleted
    list_id = row.list_id
    db.commit()
    return seller_list(owned_list(db, user.id, list_id), settings.max_items_per_list)
