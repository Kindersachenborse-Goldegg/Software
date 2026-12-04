from datetime import datetime

from pydantic import Field, field_validator

from app.schemas.base import CamelModel, Price


def _strip(value: object) -> object:
    if isinstance(value, str):
        return value.strip()
    return value


def _blank_to_none(value: object) -> object:
    if isinstance(value, str):
        stripped = value.strip()
        return stripped or None
    return value


class ItemCreate(CamelModel):
    name: str = Field(min_length=1, max_length=255)
    description: str | None = Field(default=None, max_length=255)
    price: Price
    size: str | None = Field(default=None, max_length=255)
    color: str | None = Field(default=None, max_length=255)

    @field_validator("name", mode="before")
    @classmethod
    def strip_name(cls, value: object) -> object:
        # min_length runs after this, so a name of only spaces is rejected
        return _strip(value)

    @field_validator("description", "size", "color", mode="before")
    @classmethod
    def strip_optional(cls, value: object) -> object:
        return _blank_to_none(value)


class ItemDeleted(CamelModel):
    deleted: bool


class ItemUpdate(CamelModel):
    name: str | None = Field(default=None, min_length=1, max_length=255)
    description: str | None = Field(default=None, max_length=255)
    price: Price | None = None
    size: str | None = Field(default=None, max_length=255)
    color: str | None = Field(default=None, max_length=255)
    deleted: bool | None = None


class ItemRead(CamelModel):
    id: int
    list_id: int
    name: str
    description: str | None
    price: Price
    size: str | None
    color: str | None
    barcode: str | None
    deleted: bool
    sold_at: datetime | None
    created_at: datetime
