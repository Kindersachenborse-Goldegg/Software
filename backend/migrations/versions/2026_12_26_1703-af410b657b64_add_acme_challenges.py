"""add acme challenges

Revision ID: af410b657b64
Revises: e1b5f4d37a88
Create Date: 2026-12-26 17:03:27.100720

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "af410b657b64"
down_revision: str | Sequence[str] | None = "e1b5f4d37a88"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "acme_challenges",
        sa.Column("token", sa.String(length=255), nullable=False),
        sa.Column("challenge", sa.String(length=512), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("token", name=op.f("pk_acme_challenges")),
    )


def downgrade() -> None:
    op.drop_table("acme_challenges")
