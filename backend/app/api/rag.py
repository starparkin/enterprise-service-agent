"""RAG API — 知识库 & 文档管理路由。

端点：
- POST   /api/v1/knowledge-bases                  — 创建知识库
- GET    /api/v1/knowledge-bases                  — 知识库列表
- GET    /api/v1/knowledge-bases/{id}             — 知识库详情
- DELETE /api/v1/knowledge-bases/{id}             — 删除知识库

- POST   /api/v1/knowledge-bases/{id}/documents   — 上传文档
- GET    /api/v1/knowledge-bases/{id}/documents   — 文档列表
- GET    /api/v1/knowledge-bases/{id}/documents/{did} — 文档详情
- DELETE /api/v1/knowledge-bases/{id}/documents/{did} — 删除文档

- GET    /api/v1/knowledge-bases/{id}/search      — 向量检索
"""

import uuid

from fastapi import APIRouter, BackgroundTasks, Depends, Query, UploadFile, File

from app.api.deps import get_db
from app.core.exceptions import NotFoundException
from app.schemas.rag import (
    KnowledgeBaseCreate,
    KnowledgeBaseListResponse,
    KnowledgeBaseResponse,
    DocumentListResponse,
    DocumentResponse,
)
from app.rag.kb_service import (
    create_kb,
    list_kbs,
    get_kb,
    delete_kb,
    get_document_count,
)
from app.rag.doc_service import (
    create_document,
    list_documents,
    get_document,
    delete_document,
    process_document,
    save_upload_file,
)
from app.rag.retrieval import search_chunks, format_citation

router = APIRouter(prefix="/api/v1/knowledge-bases", tags=["知识库 & RAG"])


# ============================================================
#  知识库 CRUD
# ============================================================

@router.post("", response_model=KnowledgeBaseResponse, status_code=201)
async def create_knowledge_base(
    body: KnowledgeBaseCreate,
    db=Depends(get_db),
):
    """创建知识库。"""
    kb = await create_kb(
        db, name=body.name, description=body.description, type_=body.type
    )
    return KnowledgeBaseResponse(
        id=kb.id,
        name=kb.name,
        description=kb.description,
        type=kb.type,
        document_count=0,
        created_at=kb.created_at,
        updated_at=kb.updated_at,
    )


@router.get("", response_model=KnowledgeBaseListResponse)
async def list_knowledge_bases(db=Depends(get_db)):
    """列出所有知识库。"""
    kbs = await list_kbs(db)
    items = []
    for kb in kbs:
        count = await get_document_count(db, kb.id)
        items.append(
            KnowledgeBaseResponse(
                id=kb.id,
                name=kb.name,
                description=kb.description,
                type=kb.type,
                document_count=count,
                created_at=kb.created_at,
                updated_at=kb.updated_at,
            )
        )
    return KnowledgeBaseListResponse(items=items, total=len(items))


@router.get("/{kb_id}", response_model=KnowledgeBaseResponse)
async def get_knowledge_base(kb_id: uuid.UUID, db=Depends(get_db)):
    """获取知识库详情。"""
    kb = await get_kb(db, kb_id)
    if kb is None:
        raise NotFoundException("知识库不存在")
    count = await get_document_count(db, kb_id)
    return KnowledgeBaseResponse(
        id=kb.id,
        name=kb.name,
        description=kb.description,
        type=kb.type,
        document_count=count,
        created_at=kb.created_at,
        updated_at=kb.updated_at,
    )


@router.delete("/{kb_id}", status_code=204)
async def remove_knowledge_base(kb_id: uuid.UUID, db=Depends(get_db)):
    """删除知识库及其所有文档。"""
    ok = await delete_kb(db, kb_id)
    if not ok:
        raise NotFoundException("知识库不存在")


# ============================================================
#  文档管理
# ============================================================

@router.post("/{kb_id}/documents", response_model=DocumentResponse, status_code=201)
async def upload_document(
    kb_id: uuid.UUID,
    file: UploadFile = File(...),
    background_tasks: BackgroundTasks = None,  # type: ignore
    db=Depends(get_db),
):
    """上传文档到知识库，异步处理（解析 → 分块 → 向量化 → 入库）。

    支持格式：PDF、DOCX、TXT、MD。
    """
    # 验证知识库存在
    kb = await get_kb(db, kb_id)
    if kb is None:
        raise NotFoundException("知识库不存在")

    # 提取文件类型
    filename = file.filename or "untitled"
    suffix = filename.rsplit(".", 1)[-1].lower() if "." in filename else "txt"

    # 创建文档记录
    doc = await create_document(db, kb_id, filename, suffix)

    # 保存文件到磁盘
    content = await file.read()
    file_path = save_upload_file(content, kb_id, doc.id, filename)

    # 异步处理（不阻塞响应）
    background_tasks.add_task(process_document, db, doc.id, file_path)

    return DocumentResponse(
        id=doc.id,
        knowledge_base_id=doc.knowledge_base_id,
        title=doc.title,
        file_type=doc.file_type,
        status=doc.status,
        chunk_count=0,
        created_at=doc.created_at,
        updated_at=doc.updated_at,
    )


@router.get("/{kb_id}/documents", response_model=DocumentListResponse)
async def list_docs(kb_id: uuid.UUID, db=Depends(get_db)):
    """列出知识库下的所有文档。"""
    kb = await get_kb(db, kb_id)
    if kb is None:
        raise NotFoundException("知识库不存在")
    docs = await list_documents(db, kb_id)
    items = [
        DocumentResponse(
            id=d.id,
            knowledge_base_id=d.knowledge_base_id,
            title=d.title,
            file_type=d.file_type,
            status=d.status,
            chunk_count=d.chunk_count,
            created_at=d.created_at,
            updated_at=d.updated_at,
        )
        for d in docs
    ]
    return DocumentListResponse(items=items, total=len(items))


@router.get("/{kb_id}/documents/{doc_id}", response_model=DocumentResponse)
async def get_doc(kb_id: uuid.UUID, doc_id: uuid.UUID, db=Depends(get_db)):
    """获取文档详情。"""
    doc = await get_document(db, doc_id)
    if doc is None or doc.knowledge_base_id != kb_id:
        raise NotFoundException("文档不存在")
    return DocumentResponse(
        id=doc.id,
        knowledge_base_id=doc.knowledge_base_id,
        title=doc.title,
        file_type=doc.file_type,
        status=doc.status,
        chunk_count=doc.chunk_count,
        created_at=doc.created_at,
        updated_at=doc.updated_at,
    )


@router.delete("/{kb_id}/documents/{doc_id}", status_code=204)
async def remove_doc(kb_id: uuid.UUID, doc_id: uuid.UUID, db=Depends(get_db)):
    """删除文档及其所有分块。"""
    ok = await delete_document(db, doc_id)
    if not ok:
        raise NotFoundException("文档不存在")


# ============================================================
#  向量检索
# ============================================================

from pydantic import BaseModel, Field


class SearchResult(BaseModel):
    """单条检索结果。"""

    chunk_id: str
    content: str
    score: float
    chunk_index: int
    document_id: str
    document_title: str
    knowledge_base_id: str
    knowledge_base_name: str


class SearchResponse(BaseModel):
    """检索响应。"""

    query: str
    results: list[SearchResult]
    total: int


@router.get("/{kb_id}/search", response_model=SearchResponse)
async def search_knowledge_base(
    kb_id: uuid.UUID,
    q: str = Query(..., min_length=1, description="查询文本"),
    top_k: int = Query(5, ge=1, le=50, description="返回结果数"),
    db=Depends(get_db),
):
    """在指定知识库中进行语义检索。"""
    kb = await get_kb(db, kb_id)
    if kb is None:
        raise NotFoundException("知识库不存在")

    results = await search_chunks(db, query=q, kb_id=kb_id, top_k=top_k)

    items = [
        SearchResult(
            chunk_id=str(r.chunk_id),
            content=r.content,
            score=r.score,
            chunk_index=r.chunk_index,
            document_id=str(r.document_id),
            document_title=r.document_title,
            knowledge_base_id=str(r.knowledge_base_id),
            knowledge_base_name=r.knowledge_base_name,
        )
        for r in results
    ]

    return SearchResponse(query=q, results=items, total=len(items))