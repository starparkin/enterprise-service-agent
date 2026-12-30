"""add idempotency_key to refund_requests

Revision ID: 20251229a
Revises: 3a1b2c3d4e5f
Create Date: 2025-12-29

"""
from collections.abc import Sequence
from typing import Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = "20251229a"
down_revision: Union[str, None] = "3a1b2c3d4e5f"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "refund_requests",
        sa.Column("idempotency_key", sa.String(64), nullable=True),
    )
    # Populate existing rows with unique values (if any exist)
    op.execute(
        "UPDATE refund_requests SET idempotency_key = 'IDMP-' || REPLACE(gen_random_uuid()::text, '-', '') "
        "WHERE idempotency_key IS NULL"
    )
    op.alter_column("refund_requests", "idempotency_key", nullable=False)
    op.create_unique_constraint(
        "uq_refund_requests_idempotency_key", "refund_requests", ["idempotency_key"]
    )


def downgrade() -> None:
    op.drop_constraint("uq_refund_requests_idempotency_key", "refund_requests", type_="unique")
    op.drop_column("refund_requests", "idempotency_key")