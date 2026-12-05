from datetime import datetime

from pydantic import Field, field_validator

from app.schemas.base import CamelModel, Money


class SaleCreate(CamelModel):
    barcodes: list[int] = Field(min_length=1, max_length=100)
    voucher_code: str | None = None

    @field_validator("barcodes")
    @classmethod
    def barcodes_are_unique(cls, value: list[int]) -> list[int]:
        if any(code <= 0 for code in value):
            raise ValueError("Barcode ungültig")
        if len(set(value)) != len(value):
            raise ValueError("Barcode doppelt")
        return value

    @field_validator("voucher_code", mode="before")
    @classmethod
    def normalize_voucher(cls, value: object) -> object:
        if not isinstance(value, str):
            return value
        cleaned = value.strip().upper()
        return cleaned or None

    @field_validator("voucher_code")
    @classmethod
    def voucher_shape(cls, value: str | None) -> str | None:
        if value is None:
            return None
        if not value.isalnum() or not 4 <= len(value) <= 32:
            raise ValueError("Gutscheincode ungültig")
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
    voucher_code: str | None = None
    items: list[SaleItemRead]
