"""feedback updates

Revision ID: e1b5f4d37a88
Revises: d9a4e3c26f77
Create Date: 2026-12-07 23:10:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "e1b5f4d37a88"
down_revision: str | Sequence[str] | None = "d9a4e3c26f77"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "users",
        sa.Column("email_verified_at", sa.DateTime(timezone=True), nullable=True),
    )
    # sellers who already have an account must stay able to log in
    op.execute(sa.text("UPDATE users SET email_verified_at = now()"))
    op.drop_column("items", "color")
    op.add_column(
        "items",
        sa.Column("returned", sa.Boolean(), server_default=sa.false(), nullable=False),
    )
    op.drop_column("sales", "voucher_code")
    op.add_column("sales", sa.Column("note", sa.String(length=500), nullable=True))
    op.drop_column("sale_items", "discount")
    op.drop_constraint("uq_vouchers_sale_id", "vouchers", type_="unique")


def downgrade() -> None:
    op.create_unique_constraint("uq_vouchers_sale_id", "vouchers", ["sale_id"])
    op.add_column(
        "sale_items",
        sa.Column(
            "discount",
            sa.Numeric(precision=10, scale=2),
            server_default="0",
            nullable=False,
        ),
    )
    op.drop_column("sales", "note")
    op.add_column(
        "sales", sa.Column("voucher_code", sa.String(length=32), nullable=True)
    )
    op.drop_column("items", "returned")
    op.add_column("items", sa.Column("color", sa.String(length=255), nullable=True))
    op.drop_column("users", "email_verified_at")
