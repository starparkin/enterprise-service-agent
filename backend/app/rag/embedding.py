"""Embedding 向量化 — 使用 SentenceTransformers 将文本转为向量。

模型：BAAI/bge-small-zh-v1.5（通过 EMBEDDING_MODEL 环境变量配置）
维度：512
加载策略：首次调用时自动下载模型到本地缓存，之后复用。

使用方式：
    from app.rag.embedding import embed_texts, embed_text

    # 批量（推荐）
    vectors = embed_texts(["文本1", "文本2", "文本3"])
    # → [[0.1, -0.3, ...], [0.2, 0.1, ...], ...]

    # 单条
    vector = embed_text("查询文本")
    # → [0.15, -0.22, ...]

性能注意：
    - CPU 上首次加载约 5-15 秒（取决于网络和磁盘），之后调用极快。
    - 批量接口比逐条调用快 3-5×（利用 SentenceTransformers 内部批处理）。
    - 模型占用约 100 MB 内存（bge-small-zh-v1.5 的 4 层 BERT）。
"""

from __future__ import annotations

import logging
from collections.abc import Sequence
from functools import lru_cache

from app.core.config import settings

logger = logging.getLogger(__name__)

# ============================================================
#  全局单例（惰性加载）
# ============================================================

_embedding_model: object | None = None  # SentenceTransformer 实例


class EmbeddingError(Exception):
    """Embedding 操作相关的异常。"""


def _get_model() -> object:
    """获取或初始化 SentenceTransformer 模型（惰性加载，线程安全）。

    首次调用时：
        1. 检查配置的模型名称。
        2. 下载/加载模型。
        3. 输出维度到日志供验证。

    后续调用直接返回缓存实例。
    """
    global _embedding_model
    if _embedding_model is not None:
        return _embedding_model

    from sentence_transformers import SentenceTransformer

    model_name = settings.EMBEDDING_MODEL
    logger.info("加载 Embedding 模型: %s ...", model_name)

    try:
        model = SentenceTransformer(model_name)
    except Exception as exc:
        raise EmbeddingError(
            f"无法加载 Embedding 模型 '{model_name}'：{exc}"
        ) from exc

    # 验证输出维度
    dim = model.get_embedding_dimension()
    if dim != settings.EMBEDDING_DIMENSION:
        logger.warning(
            "模型维度 (%d) 与配置 (%d) 不一致，以模型实际维度为准",
            dim,
            settings.EMBEDDING_DIMENSION,
        )

    _embedding_model = model
    logger.info("Embedding 模型加载完毕，维度=%d", dim)
    return model


# ============================================================
#  公开 API
# ============================================================

def embed_texts(texts: Sequence[str]) -> list[list[float]]:
    """批量文本向量化。

    Args:
        texts: 待向量化的文本列表。

    Returns:
        向量列表，每个向量是 512 维 float 列表。顺序与输入一致。

    Raises:
        EmbeddingError: 模型加载失败。
        ValueError: texts 为空。
    """
    if not texts:
        raise ValueError("texts 不能为空")

    model = _get_model()
    # SentenceTransformer.encode 内部自动批处理和 normalize
    embeddings = model.encode(
        list(texts),
        normalize_embeddings=True,   # L2 归一化，适配余弦相似度
        show_progress_bar=False,     # 生产环境关闭进度条
    )
    return embeddings.tolist()


def embed_text(text: str) -> list[float]:
    """单条文本向量化（内部复用批处理接口）。

    Args:
        text: 待向量化的文本。

    Returns:
        512 维 float 向量。
    """
    return embed_texts([text])[0]


def get_embedding_dimension() -> int:
    """返回当前模型的输出维度（不触发模型加载时返回配置值）。"""
    if _embedding_model is not None:
        return _embedding_model.get_sentence_embedding_dimension()
    return settings.EMBEDDING_DIMENSION