from datetime import datetime

from pydantic import Field, field_validator

from app.schemas.base import CamelModel
from app.schemas.item import ItemRead


def _strip_name(value: object) -> object:
    if isinstance(value, str):
        return value.strip()
    return value


class ListCreate(CamelModel):
    name: str = Field(min_length=1, max_length=255)

    @field_validator("name", mode="before")
    @classmethod
    def strip_name(cls, value: object) -> object:
        # min_length runs after this, so a name of only spaces is rejected
        return _strip_name(value)


class ListUpdate(CamelModel):
    name: str = Field(min_length=1, max_length=255)

    @field_validator("name", mode="before")
    @classmethod
    def strip_name(cls, value: object) -> object:
        return _strip_name(value)


class ListRead(CamelModel):
    id: int
    user_id: int
    name: str
    created_at: datetime
    items: list[ItemRead]
