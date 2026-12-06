from app.models import Item, List
from app.schemas.seller import PublicItem, SellerList


def seller_list(row: List, max_items: int) -> SellerList:
    ordered = sorted(row.items, key=lambda item: item.id)
    return SellerList(
        id=row.id,
        user_id=row.user_id,
        name=row.name,
        max_item_count=max_items,
        items=[
            _public_item(item, index) for index, item in enumerate(ordered, start=1)
        ],
    )


def _public_item(item: Item, position: int) -> PublicItem:
    barcode = int(item.barcode) if item.barcode and item.barcode.isdigit() else 0
    return PublicItem(
        name=item.name,
        size=item.size or "",
        price=item.price,
        deleted=item.deleted,
        imported=item.imported,
        sold=item.sold_at is not None,
        barcode=barcode,
        position_in_list=position,
    )
