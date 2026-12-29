from datetime import datetime
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, PlainSerializer, field_validator
from pydantic.alias_generators import to_camel


class CamelModel(BaseModel):
    model_config = ConfigDict(
        alias_generator=to_camel, populate_by_name=True, from_attributes=True
    )


Price = Annotated[
    Decimal,
    Field(gt=0, max_digits=10, decimal_places=2),
    PlainSerializer(float, return_type=float, when_used="json"),
]

Money = Annotated[
    Decimal,
    Field(ge=0, max_digits=10, decimal_places=2),
    PlainSerializer(float, return_type=float, when_used="json"),
]

SignedMoney = Annotated[
    Decimal,
    Field(max_digits=10, decimal_places=2),
    PlainSerializer(float, return_type=float, when_used="json"),
]


def _strip(value: object) -> object:
    if isinstance(value, str):
        return value.strip()
    return value


def _blank_to_none(value: object) -> object:
    if isinstance(value, str):
        stripped = value.strip()
        return stripped or None
    return value


class RegisterRequest(CamelModel):
    firstname: str = Field(min_length=1, max_length=255)
    lastname: str = Field(min_length=1, max_length=255)
    phone: str = Field(min_length=1, max_length=50)
    city: str = Field(min_length=1, max_length=255)
    email: str = Field(min_length=3, max_length=255, pattern=r"^[^@\s]+@[^@\s]+$")
    password: str = Field(min_length=8, max_length=255)
    accept_tnc: Literal[True]

    @field_validator("firstname", "lastname", "phone", "city", mode="before")
    @classmethod
    def strip_text(cls, value: object) -> object:
        # min_length runs after this, so a field of only spaces is rejected
        return _strip(value)


class RegisterResponse(CamelModel):
    nickname: str


class VerifyEmailRequest(CamelModel):
    secret: str = Field(min_length=1)


class LoginRequest(CamelModel):
    username: str = Field(min_length=1)
    password: str = Field(min_length=1)


class TokenResponse(CamelModel):
    token: str


class ResetPasswordRequest(CamelModel):
    email: str = Field(min_length=3, max_length=255)


class SetPasswordRequest(CamelModel):
    secret: str = Field(min_length=1)
    password: str = Field(min_length=8, max_length=255)


class UserRead(CamelModel):
    id: int
    email: str
    nickname: str = Field(validation_alias="username")
    firstname: str
    lastname: str
    phone: str
    city: str
    role: str
    seller_number: int = Field(validation_alias="id")
    # the alias generator would rename this to tncAcceptedAt
    tnc_accepted_at: datetime = Field(serialization_alias="tnc_accepted_at")


class ItemCreate(CamelModel):
    name: str = Field(min_length=1, max_length=255)
    description: str | None = Field(default=None, max_length=255)
    price: Price
    size: str | None = Field(default=None, max_length=255)

    @field_validator("name", mode="before")
    @classmethod
    def strip_name(cls, value: object) -> object:
        # min_length runs after this, so a name of only spaces is rejected
        return _strip(value)

    @field_validator("description", "size", mode="before")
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
    deleted: bool | None = None


class ItemRead(CamelModel):
    id: int
    list_id: int
    name: str
    description: str | None
    price: Price
    size: str | None
    barcode: str | None
    deleted: bool
    sold_at: datetime | None
    created_at: datetime


class ListCreate(CamelModel):
    name: str = Field(min_length=1, max_length=255)

    @field_validator("name", mode="before")
    @classmethod
    def strip_name(cls, value: object) -> object:
        # min_length runs after this, so a name of only spaces is rejected
        return _strip(value)


class ListRead(CamelModel):
    id: int
    user_id: int
    name: str
    created_at: datetime
    items: list[ItemRead]


class PublicItem(CamelModel):
    name: str
    size: str
    price: Price
    deleted: bool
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


def _normalize_code(value: object) -> object:
    if not isinstance(value, str):
        return value
    cleaned = value.strip().upper()
    return cleaned or None


class VoucherCreate(CamelModel):
    code: str | None = Field(
        default=None, min_length=4, max_length=32, pattern=r"^[A-Z0-9]+$"
    )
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


class SettlementRead(CamelModel):
    user_id: int
    nickname: str
    firstname: str
    lastname: str
    sold_count: int
    sold_total: Money
    owed: Money


class ImportItem(CamelModel):
    barcode: int = Field(gt=0)


class InternalListSummary(CamelModel):
    id: int
    user_id: int
    name: str
    max_item_count: int
    item_count: int
    imported_count: int
    returned_count: int
    sold_count: int


class InternalList(InternalListSummary):
    user: UserRead


class InternalSeller(UserRead):
    lists: list[InternalListSummary]


class ReceiptRef(CamelModel):
    id: int
    note: str
    total: Money


class InternalListItem(CamelModel):
    name: str
    size: str
    price: Price
    deleted: bool
    imported: bool
    returned: bool
    barcode: int
    position_in_list: int
    receipt: ReceiptRef | None = None


class InternalItem(InternalListItem):
    list: InternalList


class InternalListDetail(CamelModel):
    id: int
    user_id: int
    name: str
    max_item_count: int
    items: list[InternalListItem]


class ReceiptVoucher(CamelModel):
    id: int
    code: str
    discount: Price


class ScanBarcode(CamelModel):
    barcode: str

    @field_validator("barcode", mode="before")
    @classmethod
    def normalize_barcode(cls, value: object) -> str:
        if isinstance(value, bool):
            raise TypeError("Ungültiger Barcode")
        if isinstance(value, int):
            if value <= 0:
                raise ValueError("Ungültiger Barcode")
            return str(value)
        if isinstance(value, str):
            cleaned = value.strip().upper()
            if not cleaned:
                raise ValueError("Ungültiger Barcode")
            return cleaned
        raise ValueError("Ungültiger Barcode")


class SaleNoteUpdate(CamelModel):
    note: str | None = Field(default=None, max_length=500)

    @field_validator("note", mode="before")
    @classmethod
    def strip_note(cls, value: object) -> object:
        return _blank_to_none(value)


class ReceiptRead(CamelModel):
    id: int
    note: str
    total: Money
    discount: Money
    due: SignedMoney
    items: list[InternalItem]
    vouchers: list[ReceiptVoucher]


class AcmeChallengeCreate(BaseModel):
    challenge: str = Field(min_length=1, max_length=512)
