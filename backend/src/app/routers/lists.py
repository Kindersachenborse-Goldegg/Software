from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session, selectinload

from app.core.config import Settings, get_settings
from app.core.database import get_db
from app.core.deps import SellerUser
from app.models import List
from app.present import seller_list
from app.schemas.list import ListUpdate
from app.schemas.seller import SellerList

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
    db.delete(row)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
