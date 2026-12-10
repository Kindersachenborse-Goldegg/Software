import hashlib
import hmac
import secrets
from html import escape
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Response, status
from fastapi.responses import HTMLResponse
from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload, selectinload

from app.config import Settings, get_settings
from app.db import (
    LOCK_BARCODE,
    LOCK_LIST_ITEMS,
    LOCK_USER_LISTS,
    advisory_lock,
    get_db,
)
from app.models import Item, List
from app.present import seller_list
from app.schemas import ItemCreate, ItemDeleted, ListUpdate, PrintLink, SellerList
from app.security import SellerUser

router = APIRouter(tags=["seller"])

Db = Annotated[Session, Depends(get_db)]
AppSettings = Annotated[Settings, Depends(get_settings)]


def owned_list(db: Session, user_id: int, list_id: int) -> List:
    row = db.scalar(
        select(List).where(List.id == list_id).options(selectinload(List.items))
    )
    if row is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Liste nicht gefunden")
    if row.user_id != user_id:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "nur eigene Listen")
    return row


def _lock_user(db: Session, user_id: int) -> None:
    # one create at a time for this seller, or two can both pass the list cap
    # and pick the same name
    advisory_lock(db, LOCK_USER_LISTS, user_id)


def _list_name(db: Session, user_id: int, nickname: str) -> str:
    names = db.scalars(select(List.name).where(List.user_id == user_id)).all()
    count = sum(name.startswith(nickname) for name in names)
    if count == 0:
        return nickname
    return f"{nickname} {count}"


def _lock_list(db: Session, list_id: int) -> None:
    # one add or restore at a time for this list, or two can both pass the item cap
    advisory_lock(db, LOCK_LIST_ITEMS, list_id)


def _active_count(db: Session, list_id: int) -> int:
    return (
        db.scalar(
            select(func.count()).where(Item.list_id == list_id, Item.deleted.is_(False))
        )
        or 0
    )


def _new_barcode(db: Session) -> str:
    # held until commit, so two creates can't take the same barcode
    advisory_lock(db, LOCK_BARCODE)
    while True:
        code = str(secrets.randbelow(9_000_000_000_000) + 1_000_000_000_000)
        if db.scalar(select(Item.id).where(Item.barcode == code)) is None:
            return code


def _reject_sold(row: Item) -> None:
    if row.sold_at is not None:
        raise HTTPException(
            status.HTTP_403_FORBIDDEN, "verkaufte Artikel können nicht geändert werden"
        )


@router.get("/list")
def get_lists(user: SellerUser, db: Db, settings: AppSettings) -> list[SellerList]:
    rows = db.scalars(
        select(List)
        .where(List.user_id == user.id)
        .order_by(List.id)
        .options(selectinload(List.items))
    ).all()
    return [seller_list(row, settings.max_items_per_list) for row in rows]


@router.post("/list")
def create_list(user: SellerUser, db: Db, settings: AppSettings) -> list[SellerList]:
    _lock_user(db, user.id)
    count = db.scalar(select(func.count()).where(List.user_id == user.id)) or 0
    if count >= settings.max_lists_per_seller:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "keine Listen mehr frei")

    db.add(List(user_id=user.id, name=_list_name(db, user.id, user.username)))
    db.commit()
    return get_lists(user, db, settings)


@router.get("/list/{list_id}")
def get_list(
    list_id: int, user: SellerUser, db: Db, settings: AppSettings
) -> SellerList:
    return seller_list(owned_list(db, user.id, list_id), settings.max_items_per_list)


@router.patch("/list/{list_id}")
def rename_list(
    list_id: int, data: ListUpdate, user: SellerUser, db: Db, settings: AppSettings
) -> SellerList:
    row = owned_list(db, user.id, list_id)
    row.name = data.name
    db.commit()
    db.refresh(row)
    return seller_list(row, settings.max_items_per_list)


@router.delete("/list/{list_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_list(list_id: int, user: SellerUser, db: Db) -> Response:
    row = owned_list(db, user.id, list_id)
    db.delete(row)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


def print_secret(list_id: int) -> str:
    key = get_settings().secret_key
    return hashlib.sha256(f"{key}{list_id}".encode()).hexdigest()


def _secret_matches(given: str, expected: str) -> bool:
    if len(given) != len(expected):
        return False
    return hmac.compare_digest(given, expected)


def _print_html(row: List) -> str:
    lines = []
    for index, item in enumerate(
        sorted(row.items, key=lambda entry: entry.id), start=1
    ):
        if item.deleted:
            continue
        lines.append(
            "<tr>"
            f"<td>{index}</td>"
            f"<td>{escape(item.name)}</td>"
            f"<td>{escape(item.size or '')}</td>"
            f"<td>{item.price:.2f}</td>"
            f"<td>{escape(item.barcode or '')}</td>"
            "</tr>"
        )
    title = escape(row.name)
    body = "\n".join(lines)
    return f"""<!doctype html>
<html lang="de">
<head>
<meta charset="utf-8">
<title>{title}</title>
<style>
body {{ font-family: sans-serif; }}
table {{ border-collapse: collapse; width: 100%; }}
td, th {{ border: 1px solid #222; padding: 4px 8px; text-align: left; }}
</style>
</head>
<body>
<h1>{title}</h1>
<table>
<thead><tr><th>Nr</th><th>Name</th><th>Größe</th><th>Preis</th><th>Barcode</th></tr></thead>
<tbody>
{body}
</tbody>
</table>
</body>
</html>
"""


@router.post("/list/{list_id}/print")
def create_print_link(list_id: int, user: SellerUser, db: Db) -> PrintLink:
    owned_list(db, user.id, list_id)
    secret = print_secret(list_id)
    return PrintLink(unauthenticated_url=f"/api/list/{list_id}/print/{secret}")


@router.get("/list/{list_id}/print/{secret}")
def read_print(list_id: int, secret: str, db: Db) -> HTMLResponse:
    row = db.scalar(
        select(List).where(List.id == list_id).options(selectinload(List.items))
    )
    if row is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Liste nicht gefunden")
    if not _secret_matches(secret, print_secret(list_id)):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "ungültiger Link")
    return HTMLResponse(_print_html(row))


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
        select(Item).where(Item.barcode == str(barcode)).options(joinedload(Item.list))
    )
    if row is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Artikel nicht gefunden")
    if row.list.user_id != user.id:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "nur eigene Listen")
    _reject_sold(row)
    if data.deleted is False and row.deleted:
        _lock_list(db, row.list_id)
        if _active_count(db, row.list_id) >= settings.max_items_per_list:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "keine Artikel mehr frei")
    row.deleted = data.deleted
    list_id = row.list_id
    db.commit()
    return seller_list(owned_list(db, user.id, list_id), settings.max_items_per_list)
