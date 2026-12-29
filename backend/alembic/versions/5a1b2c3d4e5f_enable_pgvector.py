"""Enable pgvector extension and add embedding column to document_chunks.

Revision ID: 5a1b2c3d4e5f
Revises: 20251229b_nullable_approver_id
Create Date: 2025-12-29

This migration:
1. Creates the pgvector extension if not already installed
2. Adds the embedding column (vector(512)) to document_chunks
3. Creates an IVFFlat index for approximate nearest neighbor search
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from pgvector.sqlalchemy import Vector


# revision identifiers, used by Alembic.
revision: str = "5a1b2c3d4e5f"
down_revision: Union[str, None] = "20251229b"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # 1. 启用 pgvector 扩展
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")

    # 2. 添加 embedding 向量列（512 维，bge-small-zh-v1.5）
    op.add_column("document_chunks",
        sa.Column("embedding", Vector(512), nullable=True, comment="向量嵌入"))

    # 3. 创建 IVFFlat 索引（用于近似近邻检索 ANN）
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_document_chunks_embedding "
        "ON document_chunks "
        "USING ivfflat (embedding vector_cosine_ops) "
        "WITH (lists = 100)"
    )


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS ix_document_chunks_embedding")
    op.drop_column("document_chunks", "embedding")
    # 不删除 vector 扩展，因为其他模块可能也在用