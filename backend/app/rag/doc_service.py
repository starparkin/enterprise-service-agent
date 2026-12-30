"""文档服务 — 上传、解析、分块、向量化、入库的完整流水线。

流程：
    1. 保存上传文件到本地磁盘（backend/uploads/）。
    2. 调用 parser 解析为纯文本，存入 Document.content。
    3. 调用 splitter 将文本切分为 Chunk 列表。
    4. 调用 embedding 批量向量化。
    5. 创建 DocumentChunk 记录并入库。
    6. 更新 Document.status = "completed"。

状态机：
    pending → processing → completed / failed
"""

import logging
import uuid
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.knowledge import Document, DocumentChunk
from app.rag.parser import parse_document
from app.rag.splitter import split_text, estimate_tokens
from app.rag.embedding import embed_texts

logger = logging.getLogger(__name__)

# 上传文件存储根目录
UPLOAD_ROOT = Path(__file__).resolve().parent.parent.parent / "uploads"


# ============================================================
#  文档 CRUD
# ============================================================

async def create_document(
    db: AsyncSession,
    kb_id: uuid.UUID,
    title: str,
    file_type: str,
) -> Document:
    """创建文档记录（状态=pending，后续异步处理）。"""
    doc = Document(
        knowledge_base_id=kb_id,
        title=title,
        file_type=file_type,
        status="pending",
    )
    db.add(doc)
    await db.flush()
    await db.refresh(doc)
    return doc


async def get_document(
    db: AsyncSession, doc_id: uuid.UUID
) -> Document | None:
    """根据 ID 获取文档。"""
    return await db.get(Document, doc_id)


async def list_documents(
    db: AsyncSession, kb_id: uuid.UUID
) -> list[Document]:
    """列出知识库下所有文档。"""
    result = await db.execute(
        select(Document)
        .where(
            Document.knowledge_base_id == kb_id,
            Document.is_deleted == False,  # noqa: E712
        )
        .order_by(Document.created_at.desc())
    )
    return list(result.scalars().all())


async def delete_document(db: AsyncSession, doc_id: uuid.UUID) -> bool:
    """软删除文档及其分块。"""
    doc = await get_document(db, doc_id)
    if doc is None:
        return False
    doc.is_deleted = True
    # 删除关联分块
    chunks = await db.execute(
        select(DocumentChunk).where(DocumentChunk.document_id == doc_id)
    )
    for chunk in chunks.scalars():
        chunk.is_deleted = True
    await db.flush()

    # 重建 BM25 索引
    from app.rag.hybrid import refresh_bm25_index
    await refresh_bm25_index(db)

    return True


# ============================================================
#  处理流水线（同步执行，由 API 在后台任务中调用）
# ============================================================

async def process_document(
    db: AsyncSession,
    doc_id: uuid.UUID,
    file_path: str,
    chunk_size: int = 500,
    chunk_overlap: int = 50,
) -> None:
    """完整的文档处理流水线：解析 → 分块 → 向量化 → 入库。

    在 API 的 BackgroundTasks 中调用，不阻塞 HTTP 响应。

    Args:
        db:          数据库 Session（独立于请求生命周期）。
        doc_id:      文档 ID。
        file_path:   已保存的文件路径。
        chunk_size:  分块大小。
        chunk_overlap: 分块重叠。
    """
    # --- Step 0: 加载文档并更新状态 ---
    doc = await db.get(Document, doc_id)
    if doc is None:
        logger.error("文档不存在: %s", doc_id)
        return

    doc.status = "processing"
    await db.flush()

    try:
        # --- Step 1: 解析 → 纯文本 ---
        logger.info("解析文档: %s", file_path)
        raw_text = parse_document(file_path)
        doc.content = raw_text
        await db.flush()

        # --- Step 2: 文本分块 ---
        logger.info("分块文本，长度: %d", len(raw_text))
        chunks_text = split_text(raw_text, chunk_size, chunk_overlap)
        logger.info("共 %d 个分块", len(chunks_text))

        if not chunks_text:
            doc.status = "completed"
            doc.chunk_count = 0
            await db.flush()
            return

        # --- Step 3: 向量化（批量） ---
        logger.info("向量化 %d 个分块...", len(chunks_text))
        embeddings = embed_texts(chunks_text)

        # --- Step 4: 批量入库 ---
        chunk_records: list[DocumentChunk] = []
        for i, (chunk_text, embedding) in enumerate(zip(chunks_text, embeddings)):
            chunk_records.append(
                DocumentChunk(
                    document_id=doc_id,
                    content=chunk_text,
                    embedding=embedding,
                    chunk_index=i,
                    token_count=estimate_tokens(chunk_text),
                )
            )
        db.add_all(chunk_records)

        doc.chunk_count = len(chunk_records)
        doc.status = "completed"
        await db.flush()

        logger.info("文档处理完成: %s (%d 分块)", doc.title, len(chunk_records))

        # 重建 BM25 索引
        from app.rag.hybrid import refresh_bm25_index
        await refresh_bm25_index(db)

    except Exception:
        logger.exception("文档处理失败: %s", doc.title)
        doc.status = "failed"
        await db.flush()


def save_upload_file(content: bytes, kb_id: uuid.UUID, doc_id: uuid.UUID, filename: str) -> str:
    """将上传文件保存到磁盘，返回绝对路径。

    目录结构：
        backend/uploads/{kb_id}/{doc_id}/{filename}
    """
    target_dir = UPLOAD_ROOT / str(kb_id) / str(doc_id)
    target_dir.mkdir(parents=True, exist_ok=True)

    target_path = target_dir / filename
    target_path.write_bytes(content)

    return str(target_path.resolve())