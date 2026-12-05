from datetime import datetime

from pydantic import Field, field_validator

from app.schemas.base import CamelModel, Price


def _normalize_code(value: object) -> object:
    if not isinstance(value, str):
        return value
    cleaned = value.strip().upper()
    return cleaned or None


class VoucherCreate(CamelModel):
    code: str = Field(min_length=4, max_length=32, pattern=r"^[A-Z0-9]+$")
    value: Price

    @field_validator("code", mode="before")
    @classmethod
    def normalize_code(cls, value: object) -> object:
        return _normalize_code(value)


class VoucherRead(CamelModel):
    id: int
    code: str
    value: Price
    redeemed_at: datetime | None
    sale_id: int | None
