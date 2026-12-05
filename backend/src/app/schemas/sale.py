from datetime import datetime

from pydantic import Field, field_validator

from app.schemas.base import CamelModel, Money


class SaleCreate(CamelModel):
    barcodes: list[int] = Field(min_length=1, max_length=100)

    @field_validator("barcodes")
    @classmethod
    def barcodes_are_unique(cls, value: list[int]) -> list[int]:
        if any(code <= 0 for code in value):
            raise ValueError("Barcode ungültig")
        if len(set(value)) != len(value):
            raise ValueError("Barcode doppelt")
        return value


class SaleItemRead(CamelModel):
    barcode: int
    name: str
    price: Money
    discount: Money
    seller_nickname: str


class SaleRead(CamelModel):
    id: int
    created_at: datetime
    total: Money
    discount: Money
    due: Money
    items: list[SaleItemRead]
