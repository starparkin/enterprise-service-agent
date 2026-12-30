"""Update return_policies & products to align with DATABASE.md

Revision ID: 3a1b2c3d4e5f
Revises: 3407685d1ea9
Create Date: 2026-12-28
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "3a1b2c3d4e5f"
down_revision: Union[str, None] = "3407685d1ea9"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # ---- return_policies: rename max_days → return_window_days ----
    op.alter_column(
        "return_policies",
        "max_days",
        new_column_name="return_window_days",
        existing_type=sa.Integer(),
        existing_nullable=False,
    )

    # ---- return_policies: add missing columns from DATABASE.md ----
    op.add_column("return_policies", sa.Column(
        "category", sa.String(64), nullable=False, server_default="general",
        comment="适用商品类别"
    ))
    op.add_column("return_policies", sa.Column(
        "requires_unopened", sa.Boolean(), nullable=False, server_default=sa.text("false"),
        comment="是否需未拆封"
    ))
    op.add_column("return_policies", sa.Column(
        "refund_type", sa.String(32), nullable=False, server_default="full",
        comment="退款类型：full / partial / exchange_only"
    ))
    op.add_column("return_policies", sa.Column(
        "priority", sa.Integer(), nullable=False, server_default=sa.text("0"),
        comment="匹配优先级，数字越大越优先"
    ))

    # ---- products: add is_active ----
    op.add_column("products", sa.Column(
        "is_active", sa.Boolean(), nullable=False, server_default=sa.text("true"),
        comment="是否上架"
    ))


def downgrade() -> None:
    # ---- products ----
    op.drop_column("products", "is_active")

    # ---- return_policies ----
    op.drop_column("return_policies", "priority")
    op.drop_column("return_policies", "refund_type")
    op.drop_column("return_policies", "requires_unopened")
    op.drop_column("return_policies", "category")

    op.alter_column(
        "return_policies",
        "return_window_days",
        new_column_name="max_days",
        existing_type=sa.Integer(),
        existing_nullable=False,
    )