from app.schemas.base import CamelModel, Money


class SettlementRead(CamelModel):
    user_id: int
    nickname: str
    firstname: str
    lastname: str
    sold_count: int
    sold_total: Money
    voucher_total: Money
    owed: Money
