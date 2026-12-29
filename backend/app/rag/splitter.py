"""文本清洗与分块 — 将长文本按语义边界切分为适合向量化的片段。

设计原则：
    1. 段落优先：尽可能在段落边界切分，保持语义完整性。
    2. 滑动窗口：相邻分块共享 overlap 文本，避免语义断裂在分块边界。
    3. 自然断点：优先在句号、问号、感叹号、换行符处切分，次选逗号，
       最后才在空格/字符边界切割。

配置：
    CHUNK_SIZE     — 每个分块的目标字符数（默认 500）。
    CHUNK_OVERLAP  — 相邻分块的重叠字符数（默认 50）。

使用方式：
    from app.rag.splitter import split_text
    chunks = split_text(long_text)
    for i, chunk in enumerate(chunks):
        print(f"Chunk {i}: {len(chunk)} chars")
"""

import re
from dataclasses import dataclass


# ============================================================
#  分块配置（后续可迁移到 config.py 环境变量）
# ============================================================

@dataclass(frozen=True)
class SplitterConfig:
    """文本分块配置，可通过环境变量覆盖。"""

    chunk_size: int = 500          # 目标字符数
    chunk_overlap: int = 50        # 重叠字符数
    separators: tuple[str, ...] = (
        "\n\n",                     # 段落（最高优先级）
        "\n",                       # 单行
        "。", "！", "？",           # 中文句末标点
        ". ", "! ", "? ",           # 英文句末标点
        "；", ";",                  # 分号
        "，", ",",                  # 逗号（最低优先）
    )


# 默认全局配置
_default_config = SplitterConfig()


# ============================================================
#  公开 API
# ============================================================

def split_text(
    text: str,
    chunk_size: int | None = None,
    chunk_overlap: int | None = None,
) -> list[str]:
    """将长文本切分为指定大小的分块列表。

    Args:
        text:          待切分的原始文本。
        chunk_size:    目标分块大小（字符数），None 使用默认 500。
        chunk_overlap: 相邻分块重叠大小，None 使用默认 50。

    Returns:
        分块文本列表，每个元素不超过 chunk_size（除非遇到超长单句）。
    """
    cs = chunk_size or _default_config.chunk_size
    co = chunk_overlap or _default_config.chunk_overlap

    # 1. 清洗文本
    cleaned = _clean_text(text)

    # 2. 递归切分
    chunks = _split_recursive(cleaned, _default_config.separators, cs)

    # 3. 合并过短分块到前一个
    chunks = _merge_short_chunks(chunks, min_len=cs // 2, max_len=cs)

    # 4. 应用重叠
    return _apply_overlap(chunks, co)


def estimate_tokens(text: str) -> int:
    """粗略估计文本的 token 数量。

    启发式规则（针对中英文混合文本）：
        - 中文字符 ≈ 1.5 token / 字
        - 英文单词 ≈ 1.3 token / 词
        - 数字/标点 ≈ 1 token / 字符

    注意：这是近似估计，精确计算需使用 tokenizer（任务 5.4 中接入）。
    """
    # 统计中文字符
    chinese_chars = len(re.findall(r"[\u4e00-\u9fff]", text))

    # 统计英文单词
    english_words = len(re.findall(r"[a-zA-Z]+", text))

    # 其他字符（数字、标点、空格等）
    other_chars = len(text) - chinese_chars - sum(
        len(w) for w in re.findall(r"[a-zA-Z]+", text)
    )

    return int(chinese_chars * 1.5 + english_words * 1.3 + other_chars * 1.0)


# ============================================================
#  内部实现
# ============================================================

def _clean_text(text: str) -> str:
    """清洗文本：合并连续空白、去除首尾空行。"""
    # 规范化空白（多个空格/制表符 → 单个空格）
    text = re.sub(r"[ \t]+", " ", text)
    # 多个连续空行 → 最多一个空行（段落分隔保留）
    text = re.sub(r"\n{3,}", "\n\n", text)
    # 去除首尾空白
    return text.strip()


def _split_recursive(text: str, separators: tuple[str, ...], chunk_size: int) -> list[str]:
    """递归按分隔符优先级切分文本。

    从最高优先级的段落分隔符开始，如果切出的片段仍超长，
    则降级使用下一级分隔符继续切分。
    """
    if not separators or len(text) <= chunk_size:
        if not text.strip():
            return []
        return [text]

    separator = separators[0]
    next_seps = separators[1:]

    # 按当前分隔符切分（保留分隔符）
    parts = _split_keep_separator(text, separator)

    result: list[str] = []
    for part in parts:
        if len(part) <= chunk_size:
            if part.strip():
                result.append(part)
        else:
            # 降级切分
            result.extend(_split_recursive(part, next_seps, chunk_size))

    return result


def _split_keep_separator(text: str, separator: str) -> list[str]:
    """按分隔符切分，分隔符保留在前一个片段末尾。

    示例：
        _split_keep_separator("A\n\nB\n\nC", "\n\n") → ["A\n\n", "B\n\n", "C"]
    """
    if not separator:
        return [text]

    # 将分隔符追加到每个片段末尾
    parts = text.split(separator)
    result = [p + separator for p in parts[:-1]]
    if parts[-1]:
        result.append(parts[-1])
    return result


def _merge_short_chunks(chunks: list[str], min_len: int, max_len: int) -> list[str]:
    """将过短的分块合并到前一个分块中。"""
    if len(chunks) <= 1:
        return chunks

    merged: list[str] = []
    for chunk in chunks:
        if merged and len(chunk) < min_len:
            candidate = merged[-1] + chunk
            if len(candidate) <= max_len * 1.5:
                merged[-1] = candidate
                continue
        merged.append(chunk)

    return merged


def _apply_overlap(chunks: list[str], overlap: int) -> list[str]:
    """为相邻分块添加重叠文本。

    每个分块的末尾 overlap 个字符会被添加到下一个分块的开头。
    """
    if overlap <= 0 or len(chunks) <= 1:
        return chunks

    result: list[str] = []
    for i, chunk in enumerate(chunks):
        if i > 0:
            # 从前一个 chunk 末尾取 overlap 字符作为前缀
            prev = chunks[i - 1]
            prefix = prev[-overlap:] if len(prev) > overlap else prev
            chunk = prefix + chunk
        result.append(chunk)

    return result