"""drop seller number

Revision ID: b7e2c4a91d08
Revises: 6db1f77c7538
Create Date: 2026-11-28 16:20:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "b7e2c4a91d08"
down_revision: str | Sequence[str] | None = "6db1f77c7538"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.drop_constraint("uq_users_seller_number", "users", type_="unique")
    op.drop_column("users", "seller_number")


def downgrade() -> None:
    op.add_column("users", sa.Column("seller_number", sa.Integer(), nullable=True))
    op.execute("UPDATE users SET seller_number = id")
    op.create_unique_constraint("uq_users_seller_number", "users", ["seller_number"])
