"""make approval_tasks.approver_id nullable

Revision ID: 20251229b
Revises: 20251229a
Create Date: 2025-12-29

"""
from collections.abc import Sequence
from typing import Union

from alembic import op
import sqlalchemy as sa

revision: str = "20251229b"
down_revision: Union[str, None] = "20251229a"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.alter_column("approval_tasks", "approver_id", nullable=True)


def downgrade() -> None:
    op.alter_column("approval_tasks", "approver_id", nullable=False)