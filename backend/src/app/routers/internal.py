from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import JSONResponse
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload, selectinload

from app.audit import record
from app.core.config import Settings, get_settings
from app.core.database import get_db
from app.core.deps import InternalUser
from app.models import Item, List
from app.schemas.auth import UserRead
from app.schemas.internal import ImportItem, InternalItem, InternalList

router = APIRouter(prefix="/internal", tags=["internal"])

Db = Annotated[Session, Depends(get_db)]
AppSettings = Annotated[Settings, Depends(get_settings)]


def _internal_item(item: Item, sale_list: List, max_items: int) -> InternalItem:
    ordered = sorted(sale_list.items, key=lambda row: row.id)
    position = next(
        index for index, row in enumerate(ordered, start=1) if row.id == item.id
    )
    return InternalItem(
        name=item.name,
        size=item.size or "",
        price=item.price,
        deleted=item.deleted,
        barcode=int(item.barcode or 0),
        position_in_list=position,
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
        record(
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
