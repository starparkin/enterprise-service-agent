"""文档解析器 — 将 PDF / DOCX / TXT / MD 文件解析为纯文本。

依赖：
    - pymupdf   — PDF 解析（支持文本 + 表格 Markdown 导出）
    - python-docx — Word 文档解析（段落文本提取）

使用方式：
    from app.rag.parser import parse_document
    text = parse_document("path/to/file.pdf")
"""

from pathlib import Path
from typing import Optional


# ----------------------------  支持的文件类型  ----------------------------

SUPPORTED_EXTENSIONS = {".pdf", ".docx", ".txt", ".md"}


def parse_document(file_path: str | Path) -> str:
    """根据文件扩展名选择解析器，将文档转换为纯文本。

    Args:
        file_path: 本地文档的绝对或相对路径。

    Returns:
        文档的纯文本内容（UTF-8 字符串）。

    Raises:
        FileNotFoundError: 文件不存在。
        ValueError: 不支持的文件类型。
    """
    path = Path(file_path).resolve()

    suffix = path.suffix.lower()
    if suffix not in SUPPORTED_EXTENSIONS:
        raise ValueError(
            f"不支持的文件类型 '{suffix}'，仅支持 {', '.join(sorted(SUPPORTED_EXTENSIONS))}"
        )

    if not path.exists():
        raise FileNotFoundError(f"文档不存在: {path}")

    parser = _PARSER_MAP[suffix]
    return parser(path)


# ================================================================
#  内部解析器
# ================================================================

def _parse_pdf(path: Path) -> str:
    """使用 PyMuPDF 解析 PDF，逐页提取文本。

    流程：
        1. 打开 PDF 文档。
        2. 逐页调用 page.get_text("text") 提取纯文本。
        3. 页面间用双换行分隔。

    已知限制：
        - 扫描件（图片 PDF）无法提取文字，需 OCR（当前版本不包含）。
        - 复杂表格和分栏排版的文本顺序可能不理想。
    """
    # 延迟导入，避免无 PDF 场景也拉取 pymupdf 依赖
    import fitz  # pymupdf 的顶级包名

    parts: list[str] = []
    with fitz.open(path) as doc:
        for i, page in enumerate(doc):
            text = page.get_text("text")
            if text:
                parts.append(text)

    return "\n\n".join(parts)


def _parse_docx(path: Path) -> str:
    """使用 python-docx 解析 Word 文档，按段落提取文本。

    流程：
        1. 加载 .docx 文件。
        2. 遍历 document.paragraphs，收集 .text。
        3. 段落间用换行分隔。

    已知限制：
        - 不支持 .doc（旧版二进制格式），仅支持 .docx。
        - 表格内容会被扁平化为段落文本，丢失行列结构。
    """
    from docx import Document

    doc = Document(str(path))
    paragraphs: list[str] = [p.text for p in doc.paragraphs if p.text]

    return "\n".join(paragraphs)


def _parse_txt_or_md(path: Path) -> str:
    """读取纯文本或 Markdown 文件，直接返回 UTF-8 解码内容。

    不做任何清洗或转换，保持原始文本。
    """
    return path.read_text(encoding="utf-8")


# ----------------------------  解析器注册表  ----------------------------
_PARSER_MAP: dict[str, callable] = {
    ".pdf": _parse_pdf,
    ".docx": _parse_docx,
    ".txt": _parse_txt_or_md,
    ".md": _parse_txt_or_md,
}