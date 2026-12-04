from pydantic import Field

from app.schemas.auth import UserRead
from app.schemas.base import CamelModel, Price


class ImportItem(CamelModel):
    barcode: int = Field(gt=0)


class InternalList(CamelModel):
    name: str
    id: int
    item_count: int
    imported_count: int
    max_item_count: int
    user: UserRead


class InternalItem(CamelModel):
    name: str
    size: str | None
    price: Price
    deleted: bool
    barcode: int
    position_in_list: int
    list: InternalList
