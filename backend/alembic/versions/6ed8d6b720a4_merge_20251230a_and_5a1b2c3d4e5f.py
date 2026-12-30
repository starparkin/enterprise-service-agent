"""merge 20251230a and 5a1b2c3d4e5f

Revision ID: 6ed8d6b720a4
Revises: 20251230a, 5a1b2c3d4e5f
Create Date: 2025-12-30

"""
from collections.abc import Sequence
from typing import Union

from alembic import op
import sqlalchemy as sa

revision: str = "6ed8d6b720a4"
down_revision: Union[str, tuple[str, ...], None] = ("20251230a", "5a1b2c3d4e5f")
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass