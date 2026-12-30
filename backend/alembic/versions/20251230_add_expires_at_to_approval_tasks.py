"""add expires_at to approval_tasks

Revision ID: 20251230a
Revises: 20251229b
Create Date: 2025-12-30

"""
from collections.abc import Sequence
from typing import Union

from alembic import op
import sqlalchemy as sa

revision: str = "20251230a"
down_revision: Union[str, None] = "20251229b"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "approval_tasks",
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("approval_tasks", "expires_at")