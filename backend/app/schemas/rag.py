"""RAG 相关 Pydantic 模型 — 请求 / 响应模式。"""

import uuid
from datetime import datetime

from pydantic import BaseModel, Field


# ============================================================
#  知识库
# ============================================================

class KnowledgeBaseCreate(BaseModel):
    """创建知识库请求。"""

    name: str = Field(..., min_length=1, max_length=256, description="知识库名称")
    description: str | None = Field(None, max_length=2000, description="描述")
    type: str | None = Field(
        None,
        max_length=64,
        description="类型：product_manual / faq / policy / general",
    )


class KnowledgeBaseResponse(BaseModel):
    """知识库响应。"""

    id: uuid.UUID
    name: str
    description: str | None = None
    type: str | None = None
    document_count: int = 0
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class KnowledgeBaseListResponse(BaseModel):
    """知识库列表响应。"""

    items: list[KnowledgeBaseResponse]
    total: int


# ============================================================
#  文档
# ============================================================

class DocumentResponse(BaseModel):
    """文档响应。"""

    id: uuid.UUID
    knowledge_base_id: uuid.UUID
    title: str
    file_type: str | None = None
    status: str
    chunk_count: int = 0
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class DocumentListResponse(BaseModel):
    """文档列表响应。"""

    items: list[DocumentResponse]
    total: int


# ============================================================
#  分块（检索用）
# ============================================================

class ChunkResponse(BaseModel):
    """文档分块响应。"""

    id: uuid.UUID
    document_id: uuid.UUID
    chunk_index: int
    content: str
    token_count: int

    model_config = {"from_attributes": True}