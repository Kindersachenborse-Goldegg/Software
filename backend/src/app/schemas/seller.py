from pydantic import Field

from app.schemas.base import CamelModel, Price


class PublicItem(CamelModel):
    name: str
    size: str
    price: Price
    deleted: bool
    imported: bool
    sold: bool
    barcode: int
    position_in_list: int


class SellerList(CamelModel):
    id: int
    user_id: int
    name: str
    max_item_count: int
    items: list[PublicItem]


class PrintLink(CamelModel):
    unauthenticated_url: str = Field(min_length=1)
