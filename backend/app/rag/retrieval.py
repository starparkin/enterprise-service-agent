"""向量检索 — 基于 pgvector 的语义相似搜索。

核心流程：
    1. 将查询文本向量化。
    2. 使用 pgvector 的余弦距离运算符 (<=>) 检索最相似的 Top-K 分块。
    3. 返回分块内容 + 来源文档信息。

使用方式：
    from app.rag.retrieval import search_chunks
    results = await search_chunks(db, "如何退货", kb_id=uuid, top_k=5)
"""

import uuid

from sqlalchemy import select, func, cast, Float
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.knowledge import DocumentChunk, Document, KnowledgeBase
from app.rag.embedding import embed_text


# ============================================================
#  检索结果
# ============================================================

from dataclasses import dataclass


@dataclass
class RetrievalResult:
    """单条检索结果。"""

    chunk_id: uuid.UUID
    content: str
    score: float                # 余弦相似度 = 1 - 余弦距离（越高越相似）
    chunk_index: int
    document_id: uuid.UUID
    document_title: str
    knowledge_base_id: uuid.UUID
    knowledge_base_name: str


# ============================================================
#  检索 API
# ============================================================

async def search_chunks(
    db: AsyncSession,
    query: str,
    kb_id: uuid.UUID | None = None,
    top_k: int = 5,
    min_score: float = 0.0,
) -> list[RetrievalResult]:
    """在指定知识库（或全库）中检索与查询最相关的文档分块。

    Args:
        db:        异步数据库 Session。
        query:     自然语言查询文本。
        kb_id:     限定知识库 ID，None 时搜索全部知识库。
        top_k:     返回的最大结果数。
        min_score: 最低相似度阈值（0~1），低于此值的分块被过滤。

    Returns:
        按相似度降序排列的检索结果列表。
    """
    # 1. 将查询向量化
    query_embedding = embed_text(query)

    # 2. 构建查询
    #    使用 pgvector 的余弦距离运算符 (<=>)
    #    为避免 1.0 - (...) 表达式在 SQLAlchemy 异步绑定时的参数异常，
    #    SQL 层只计算距离，Python 侧转换相似度。
    cosine_dist = cast(
        DocumentChunk.embedding.op("<=>")(query_embedding), Float
    ).label("cosine_dist")

    stmt = (
        select(
            DocumentChunk.id,
            DocumentChunk.chunk_index,
            DocumentChunk.content,
            Document.id,
            Document.title,
            KnowledgeBase.id,
            KnowledgeBase.name,
            cosine_dist,
        )
        .join(Document, DocumentChunk.document_id == Document.id)
        .join(KnowledgeBase, Document.knowledge_base_id == KnowledgeBase.id)
        .where(
            DocumentChunk.is_deleted == False,  # noqa: E712
            Document.is_deleted == False,       # noqa: E712
            KnowledgeBase.is_deleted == False,  # noqa: E712
        )
    )

    # 限定知识库
    if kb_id is not None:
        stmt = stmt.where(Document.knowledge_base_id == kb_id)

    # 相似度过滤 → 余弦距离过滤（距离越小越相似）
    if min_score > 0:
        max_distance = 1.0 - min_score
        stmt = stmt.where(cosine_dist <= max_distance)

    # 排序 + 限制（距离升序 = 相似度降序）
    stmt = stmt.order_by(cosine_dist).limit(top_k)

    result = await db.execute(stmt)
    rows = result.all()

    # 3. 转换为 RetrievalResult
    items: list[RetrievalResult] = []
    for (
        chunk_id,
        chunk_index,
        content,
        document_id,
        document_title,
        knowledge_base_id,
        knowledge_base_name,
        distance,
    ) in rows:
        similarity = 1.0 - float(distance)
        items.append(
            RetrievalResult(
                chunk_id=chunk_id,
                content=content,
                score=round(similarity, 4),
                chunk_index=chunk_index,
                document_id=document_id,
                document_title=document_title,
                knowledge_base_id=knowledge_base_id,
                knowledge_base_name=knowledge_base_name,
            )
        )

    return items


def format_citation(results: list[RetrievalResult], max_length: int = 3000) -> str:
    """将检索结果格式化为 LLM 可用的引用文本。

    格式：
        [来源 1] (文档: xxx, 相似度: 0.85)
        分块内容...

        [来源 2] (文档: yyy, 相似度: 0.72)
        分块内容...

    Args:
        results:    检索结果列表。
        max_length: 输出文本的最大长度（截断保护）。

    Returns:
        格式化的引用文本。
    """
    if not results:
        return "未找到相关文档。"

    parts: list[str] = []
    total = 0

    for i, r in enumerate(results, 1):
        header = f"[来源 {i}] 文档: {r.document_title} | 相似度: {r.score:.4f}"
        body = r.content.strip()
        block = f"{header}\n{body}"

        if total + len(block) > max_length:
            # 截断最后一条
            remaining = max_length - total - 50
            if remaining > 0:
                parts.append(f"{header}\n{body[:remaining]}...(截断)")
            break

        parts.append(block)
        total += len(block) + 2  # +2 for \n\n

    return "\n\n".join(parts)
