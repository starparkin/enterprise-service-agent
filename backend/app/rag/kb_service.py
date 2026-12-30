"""知识库服务 — CRUD 操作。

所有数据库操作通过 SQLAlchemy 异步 Session 执行。
"""

import uuid

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.knowledge import KnowledgeBase, Document


# ============================================================
#  知识库 CRUD
# ============================================================

async def create_kb(
    db: AsyncSession,
    name: str,
    description: str | None = None,
    type_: str | None = None,
) -> KnowledgeBase:
    """创建知识库。"""
    kb = KnowledgeBase(name=name, description=description, type=type_)
    db.add(kb)
    await db.flush()
    await db.refresh(kb)
    return kb


async def get_kb(db: AsyncSession, kb_id: uuid.UUID) -> KnowledgeBase | None:
    """根据 ID 获取知识库。"""
    return await db.get(KnowledgeBase, kb_id)


async def list_kbs(db: AsyncSession) -> list[KnowledgeBase]:
    """列出所有知识库（附带文档数量）。"""
    result = await db.execute(
        select(KnowledgeBase)
        .where(KnowledgeBase.is_deleted == False)  # noqa: E712
        .order_by(KnowledgeBase.created_at.desc())
    )
    return list(result.scalars().all())


async def delete_kb(db: AsyncSession, kb_id: uuid.UUID) -> bool:
    """软删除知识库及其下所有文档。"""
    kb = await get_kb(db, kb_id)
    if kb is None:
        return False
    kb.is_deleted = True
    # 同时删除关联文档
    docs = await db.execute(
        select(Document).where(Document.knowledge_base_id == kb_id)
    )
    for doc in docs.scalars():
        doc.is_deleted = True
    await db.flush()

    # 重建 BM25 索引
    from app.rag.hybrid import refresh_bm25_index
    await refresh_bm25_index(db)

    return True


async def get_document_count(db: AsyncSession, kb_id: uuid.UUID) -> int:
    """获取知识库下的文档数量。"""
    result = await db.execute(
        select(func.count(Document.id)).where(
            Document.knowledge_base_id == kb_id,
            Document.is_deleted == False,  # noqa: E712
        )
    )
    return result.scalar() or 0