"""混合检索 + Rerank — 关键词 + 向量双引擎检索，Cross-Encoder 精排。

流程：
    1. 向量检索：cosine similarity Top-K 召回。
    2. 关键词检索：PostgreSQL tsvector 全文搜索召回。
    3. 结果融合：简单加权（向量 0.7 + 关键词 0.3）。
    4. Rerank：Cross-Encoder 对融合结果精排。

依赖：
    - bge-reranker-base（通过 RERANK_MODEL 环境变量配置）

使用方式：
    from app.rag.hybrid import hybrid_search
    results = await hybrid_search(db, "如何退货", kb_id=uuid)
"""

import uuid
import logging
from collections.abc import Sequence

from sqlalchemy import select, text, or_
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.knowledge import DocumentChunk, Document, KnowledgeBase
from app.rag.retrieval import search_chunks, RetrievalResult, format_citation
from app.rag.embedding import embed_text
from app.core.config import settings

logger = logging.getLogger(__name__)

# ============================================================
#  Rerank 引擎（惰性加载）
# ============================================================

_rerank_model: object | None = None


def _get_rerank_model() -> object:
    """获取 Cross-Encoder 重排序模型。"""
    global _rerank_model
    if _rerank_model is not None:
        return _rerank_model

    from sentence_transformers import CrossEncoder

    model_name = settings.RERANK_MODEL
    logger.info("加载 Rerank 模型: %s ...", model_name)
    model = CrossEncoder(model_name)
    _rerank_model = model
    logger.info("Rerank 模型加载完毕")
    return model


# ============================================================
#  关键词检索
# ============================================================

async def keyword_search(
    db: AsyncSession,
    query: str,
    kb_id: uuid.UUID | None = None,
    top_k: int = 10,
) -> list[RetrievalResult]:
    """使用 PostgreSQL 全文搜索进行关键词检索。

    使用 plainto_tsquery('simple', query) 进行简单分词匹配。
    """
    # 构建 tsquery
    ts_query = text("plainto_tsquery('simple', :query)")

    # 基本查询：在 document_chunks.content 上做全文匹配
    stmt = (
        select(
            DocumentChunk,
            Document,
            KnowledgeBase,
            text("ts_rank(to_tsvector('simple', document_chunks.content), plainto_tsquery('simple', :query))").label("score"),
        )
        .join(Document, DocumentChunk.document_id == Document.id)
        .join(KnowledgeBase, Document.knowledge_base_id == KnowledgeBase.id)
        .where(
            DocumentChunk.is_deleted == False,  # noqa: E712
            Document.is_deleted == False,       # noqa: E712
            KnowledgeBase.is_deleted == False,  # noqa: E712
            text("to_tsvector('simple', document_chunks.content) @@ plainto_tsquery('simple', :query)"),
        )
    )

    if kb_id is not None:
        stmt = stmt.where(Document.knowledge_base_id == kb_id)

    stmt = stmt.order_by(text("score DESC")).limit(top_k)
    stmt = stmt.params(query=query)

    result = await db.execute(stmt)
    rows = result.all()

    items: list[RetrievalResult] = []
    seen: set[uuid.UUID] = set()
    for chunk, doc, kb, score in rows:
        if chunk.id in seen:
            continue
        seen.add(chunk.id)
        items.append(
            RetrievalResult(
                chunk_id=chunk.id,
                content=chunk.content,
                score=round(float(score), 4),
                chunk_index=chunk.chunk_index,
                document_id=doc.id,
                document_title=doc.title,
                knowledge_base_id=kb.id,
                knowledge_base_name=kb.name,
            )
        )
    return items


# ============================================================
#  混合检索
# ============================================================

async def hybrid_search(
    db: AsyncSession,
    query: str,
    kb_id: uuid.UUID | None = None,
    top_k: int = 5,
    vector_weight: float = 0.7,
    keyword_weight: float = 0.3,
    apply_rerank: bool = True,
) -> list[RetrievalResult]:
    """混合检索：向量 + 关键词融合，可选 Rerank 精排。

    Args:
        db:             异步数据库 Session。
        query:          查询文本。
        kb_id:          限定知识库 ID。
        top_k:          最终返回结果数。
        vector_weight:  向量检索权重。
        keyword_weight: 关键词检索权重。
        apply_rerank:   是否使用 Cross-Encoder 重排序。

    Returns:
        按最终得分降序排列的检索结果列表。
    """
    # 分别检索（取 2× top_k 候选）
    vec_results = await search_chunks(db, query, kb_id=kb_id, top_k=top_k * 2)
    kw_results = await keyword_search(db, query, kb_id=kb_id, top_k=top_k * 2)

    # 融合
    merged: dict[uuid.UUID, tuple[RetrievalResult, float]] = {}

    # 向量结果（归一化到 [0, 1]）
    max_vec = max((r.score for r in vec_results), default=1.0)
    for r in vec_results:
        merged[r.chunk_id] = (r, (r.score / max(max_vec, 0.001)) * vector_weight)

    # 关键词结果
    max_kw = max((r.score for r in kw_results), default=1.0)
    for r in kw_results:
        kw_score = (r.score / max(max_kw, 0.001)) * keyword_weight
        if r.chunk_id in merged:
            _, vec_score = merged[r.chunk_id]
            merged[r.chunk_id] = (r, vec_score + kw_score)
        else:
            merged[r.chunk_id] = (r, kw_score)

    # 按融合分数排序
    fused = sorted(merged.values(), key=lambda x: x[1], reverse=True)

    # Rerank
    if apply_rerank and fused:
        fused = await _rerank(query, fused)

    # 截取 top_k
    results = [r for r, _ in fused[:top_k]]
    return results


async def _rerank(
    query: str,
    candidates: list[tuple[RetrievalResult, float]],
) -> list[tuple[RetrievalResult, float]]:
    """使用 Cross-Encoder 对候选结果重新打分。

    Cross-Encoder 同时输入 query 和 passage，输出相关性分数，
    比 Bi-Encoder（向量检索）精度更高，但速度慢 10-50×。
    """
    try:
        model = _get_rerank_model()

        # 构建 (query, passage) 对
        pairs = [(query, r.content) for r, _ in candidates]

        # Cross-Encoder 打分
        scores = model.predict(pairs, show_progress_bar=False)

        # 重新排序
        reranked = sorted(
            zip(candidates, scores),
            key=lambda x: x[1],
            reverse=True,
        )

        # 更新分数
        result: list[tuple[RetrievalResult, float]] = []
        for (r, _), score in reranked:
            result.append((
                RetrievalResult(
                    chunk_id=r.chunk_id,
                    content=r.content,
                    score=round(float(score), 4),
                    chunk_index=r.chunk_index,
                    document_id=r.document_id,
                    document_title=r.document_title,
                    knowledge_base_id=r.knowledge_base_id,
                    knowledge_base_name=r.knowledge_base_name,
                ),
                float(score),
            ))
        return result

    except Exception:
        logger.exception("Rerank 失败，回退到融合结果")
        return candidates