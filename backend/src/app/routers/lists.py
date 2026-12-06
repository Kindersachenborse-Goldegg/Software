import hashlib
import hmac
from html import escape
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Response, status
from fastapi.responses import HTMLResponse
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session, selectinload

from app.core.config import Settings, get_settings
from app.core.database import get_db
from app.core.deps import SellerUser
from app.models import Item, List
from app.present import seller_list
from app.schemas.list import ListUpdate
from app.schemas.seller import PrintLink, SellerList

router = APIRouter(prefix="/list", tags=["lists"])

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
    # and pick the same name. namespace 2 stays off the register lock (key 1).
    db.execute(
        text("SELECT pg_advisory_xact_lock(:namespace, :user_id)"),
        {"namespace": 2, "user_id": user_id},
    )


def _list_name(db: Session, user_id: int, nickname: str) -> str:
    names = db.scalars(select(List.name).where(List.user_id == user_id)).all()
    count = sum(name.startswith(nickname) for name in names)
    if count == 0:
        return nickname
    return f"{nickname} {count}"


@router.get("")
def get_lists(user: SellerUser, db: Db, settings: AppSettings) -> list[SellerList]:
    rows = db.scalars(
        select(List)
        .where(List.user_id == user.id)
        .order_by(List.id)
        .options(selectinload(List.items))
    ).all()
    return [seller_list(row, settings.max_items_per_list) for row in rows]


@router.post("")
def create_list(user: SellerUser, db: Db, settings: AppSettings) -> list[SellerList]:
    _lock_user(db, user.id)
    count = db.scalar(select(func.count()).where(List.user_id == user.id)) or 0
    if count >= settings.max_lists_per_seller:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "keine Listen mehr frei")

    db.add(List(user_id=user.id, name=_list_name(db, user.id, user.username)))
    db.commit()
    return get_lists(user, db, settings)


@router.get("/{list_id}")
def get_list(
    list_id: int, user: SellerUser, db: Db, settings: AppSettings
) -> SellerList:
    return seller_list(owned_list(db, user.id, list_id), settings.max_items_per_list)


@router.patch("/{list_id}")
def rename_list(
    list_id: int, data: ListUpdate, user: SellerUser, db: Db, settings: AppSettings
) -> SellerList:
    row = owned_list(db, user.id, list_id)
    row.name = data.name
    db.commit()
    db.refresh(row)
    return seller_list(row, settings.max_items_per_list)


@router.delete("/{list_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_list(list_id: int, user: SellerUser, db: Db) -> Response:
    row = owned_list(db, user.id, list_id)
    locked = db.scalars(
        select(Item).where(Item.list_id == list_id).order_by(Item.id).with_for_update()
    ).all()
    if any(item.imported or item.sold_at is not None for item in locked):
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            "Listen mit angenommenen oder verkauften Artikeln können nicht gelöscht werden",
        )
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


@router.post("/{list_id}/print")
def create_print_link(list_id: int, user: SellerUser, db: Db) -> PrintLink:
    owned_list(db, user.id, list_id)
    secret = print_secret(list_id)
    return PrintLink(unauthenticated_url=f"/api/list/{list_id}/print/{secret}")


@router.get("/{list_id}/print/{secret}")
def read_print(list_id: int, secret: str, db: Db) -> HTMLResponse:
    row = db.scalar(
        select(List).where(List.id == list_id).options(selectinload(List.items))
    )
    if row is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Liste nicht gefunden")
    if not _secret_matches(secret, print_secret(list_id)):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "ungültiger Link")
    return HTMLResponse(_print_html(row))
