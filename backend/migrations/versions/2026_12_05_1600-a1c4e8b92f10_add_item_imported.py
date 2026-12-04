"""add item imported

Revision ID: a1c4e8b92f10
Revises: 6db1f77c7538
Create Date: 2026-12-05 16:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "a1c4e8b92f10"
down_revision: str | Sequence[str] | None = "6db1f77c7538"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "items",
        sa.Column(
            "imported", sa.Boolean(), server_default=sa.text("false"), nullable=False
        ),
    )


def downgrade() -> None:
    op.drop_column("items", "imported")
