"""RAG 模块单元测试。

覆盖：
    - parser：文件类型校验、文件不存在
    - splitter：分块数量、重叠、token 估计
    - retrieval.format_citation：引用格式
"""

import pytest
from app.rag.splitter import split_text, estimate_tokens
from app.rag.retrieval import format_citation, RetrievalResult
from app.rag.parser import parse_document


class TestSplitter:
    """分块器测试。"""

    def test_split_short_text_single_chunk(self):
        """短文本不超过 chunk_size 时返回单分块。"""
        text = "仅一行短文本。"
        chunks = split_text(text, chunk_size=500, chunk_overlap=0)
        assert len(chunks) == 1
        assert chunks[0] == text

    def test_split_long_text_multiple_chunks(self):
        """长文本被切分为多分块。"""
        text = "段落A。" * 200  # ~800 chars
        chunks = split_text(text, chunk_size=100, chunk_overlap=0)
        assert len(chunks) > 1

    def test_overlap_applied(self):
        """验证重叠文本被添加到后续分块——第二块第一段应与第一块尾部重叠。"""
        text = "段A。" * 40  # with separators
        chunks = split_text(text, chunk_size=40, chunk_overlap=5)
        if len(chunks) >= 2:
            # 第二块的开头应包含第一块末尾的几个字符
            first_end = chunks[0][-5:]
            second_start = chunks[1][:5]
            assert first_end == second_start, f"{first_end!r} != {second_start!r}"

    def test_empty_text(self):
        """空文本返回空列表。"""
        assert split_text("") == []
        assert split_text("   \n\n  ") == []

    def test_custom_chunk_size(self):
        """支持自定义 chunk_size。"""
        text = "段落。" * 80  # ~240 chars with separators
        chunks = split_text(text, chunk_size=60, chunk_overlap=0)
        assert len(chunks) >= 3  # 240 / 60 ≈ 4 chunks

    def test_estimate_tokens_chinese(self):
        """中文 token 估计：约 1.5x 字符数。"""
        tokens = estimate_tokens("你好世界")
        assert 4 <= tokens <= 8  # 4 chinese chars * 1.5 = 6

    def test_estimate_tokens_mixed(self):
        """中英混合 token 估计。"""
        tokens = estimate_tokens("Hello 世界")
        assert 5 <= tokens <= 10


class TestFormatCitation:
    """引用格式化测试。"""

    def test_empty_results(self):
        """空结果返回提示文本。"""
        result = format_citation([])
        assert "未找到" in result

    def test_single_result(self):
        """单条结果包含来源和内容。"""
        import uuid
        r = RetrievalResult(
            chunk_id=uuid.uuid4(),
            content="客户可在 7 天内退货。",
            score=0.95,
            chunk_index=0,
            document_id=uuid.uuid4(),
            document_title="退货政策.pdf",
            knowledge_base_id=uuid.uuid4(),
            knowledge_base_name="企业政策库",
        )
        result = format_citation([r])
        assert "退货政策" in result
        assert "7 天内退货" in result
        assert "0.9500" in result

    def test_multiple_results_numbered(self):
        """多条结果按序号排列。"""
        import uuid
        results = [
            RetrievalResult(
                chunk_id=uuid.uuid4(),
                content=f"内容 {i}",
                score=0.9 - i * 0.1,
                chunk_index=i,
                document_id=uuid.uuid4(),
                document_title=f"文档{i}.pdf",
                knowledge_base_id=uuid.uuid4(),
                knowledge_base_name="KB",
            )
            for i in range(3)
        ]
        result = format_citation(results)
        assert "[来源 3]" in result

    def test_truncation(self):
        """超长内容被截断。"""
        import uuid
        r = RetrievalResult(
            chunk_id=uuid.uuid4(),
            content="X" * 5000,
            score=0.9,
            chunk_index=0,
            document_id=uuid.uuid4(),
            document_title="长文档",
            knowledge_base_id=uuid.uuid4(),
            knowledge_base_name="KB",
        )
        result = format_citation([r], max_length=100)
        assert "截断" in result
        assert len(result) <= 110  # 留一些 margin


class TestParser:
    """文档解析器测试。"""

    def test_unsupported_extension(self):
        """不支持的文件类型抛出 ValueError。"""
        with pytest.raises(ValueError, match="不支持的文件类型"):
            parse_document("/fake/path/file.xlsx")

    def test_file_not_found(self):
        """文件不存在抛出 FileNotFoundError。"""
        with pytest.raises(FileNotFoundError):
            parse_document("/nonexistent/path/file.txt")