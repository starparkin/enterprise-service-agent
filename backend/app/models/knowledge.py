"""
知识库 & RAG 文档模型

字段对齐 docs/DATABASE.md §3.5 知识库。
embedding 列启用 pgvector 后使用 Vector(1536)。
"""

import uuid
from sqlalchemy import String, Text, Integer, ForeignKey, Index
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from pgvector.sqlalchemy import Vector

from app.models.base import BaseModel


class KnowledgeBase(BaseModel):
    """知识库 — 一个知识库包含多篇文档。"""

    __tablename__ = "knowledge_bases"

    name: Mapped[str] = mapped_column(
        String(256), nullable=False, comment="知识库名称"
    )
    description: Mapped[str | None] = mapped_column(
        Text, comment="描述"
    )
    type: Mapped[str | None] = mapped_column(
        String(64), comment="类型：product_manual / faq / policy / general"
    )

    # ---- 关系 ----
    documents: Mapped[list["Document"]] = relationship("Document", back_populates="knowledge_base")

    def __repr__(self) -> str:
        return f"<KnowledgeBase(name={self.name!r})>"


class Document(BaseModel):
    """文档 — 上传到知识库的文件。"""

    __tablename__ = "documents"

    knowledge_base_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("knowledge_bases.id"), nullable=False, comment="所属知识库"
    )
    title: Mapped[str] = mapped_column(
        String(256), nullable=False, comment="文档标题"
    )
    file_path: Mapped[str | None] = mapped_column(
        String(512), comment="文件路径"
    )
    file_type: Mapped[str | None] = mapped_column(
        String(32), comment="文件类型：pdf / docx / txt / md"
    )
    content: Mapped[str | None] = mapped_column(
        Text, comment="原始文本内容"
    )
    status: Mapped[str] = mapped_column(
        String(32), default="pending", comment="处理状态"
    )
    chunk_count: Mapped[int] = mapped_column(
        Integer, default=0, comment="分块数量"
    )

    # ---- 关系 ----
    knowledge_base: Mapped["KnowledgeBase"] = relationship("KnowledgeBase", back_populates="documents")
    chunks: Mapped[list["DocumentChunk"]] = relationship("DocumentChunk", back_populates="document")

    def __repr__(self) -> str:
        return f"<Document(title={self.title!r})>"


class DocumentChunk(BaseModel):
    """
    文档分块 — 一段文本 + 其向量嵌入。

    embedding 列当前预留；安装 pgvector 后替换为 Vector(1536)。
    """

    __tablename__ = "document_chunks"

    document_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("documents.id"), nullable=False, comment="所属文档"
    )
    content: Mapped[str] = mapped_column(
        Text, nullable=False, comment="分块文本"
    )
    embedding: Mapped[list[float] | None] = mapped_column(
        Vector(512), nullable=True, comment="向量嵌入"
    )
    chunk_index: Mapped[int] = mapped_column(
        Integer, nullable=False, comment="分块序号"
    )
    token_count: Mapped[int] = mapped_column(
        Integer, default=0, comment="Token 数量"
    )
    metadata_: Mapped[dict | None] = mapped_column(
        "metadata", JSONB, default=dict, comment="元数据"
    )

    # ---- 关系 ----
    document: Mapped["Document"] = relationship("Document", back_populates="chunks")

    # 向量索引（IVFFlat 用于 ANN 近似近邻检索）
    __table_args__ = (
        Index(
            "ix_document_chunks_embedding",
            "embedding",
            postgresql_using="ivfflat",
            postgresql_ops={"embedding": "vector_cosine_ops"},
            postgresql_with={"lists": 100},
        ),
    )

    def __repr__(self) -> str:
        return f"<DocumentChunk(index={self.chunk_index!r})>"