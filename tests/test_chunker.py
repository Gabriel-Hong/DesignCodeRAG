"""Tests for structure-aware chunker."""

from __future__ import annotations

import pytest

from src.config import Settings
from src.ingest.chunker import Chunker, _FORMULA_RE, _TABLE_ROW_RE, _XREF_RE


class TestRegexPatterns:
    """Verify detection patterns for formulas, tables, cross-refs."""

    def test_formula_korean_style(self):
        assert _FORMULA_RE.search("식 (1.2-3)")
        assert _FORMULA_RE.search("식(1.2)")

    def test_formula_equation(self):
        assert _FORMULA_RE.search("V = C_s × W")
        assert _FORMULA_RE.search("σ = F/A")

    def test_formula_latex(self):
        assert _FORMULA_RE.search("$V = C_s \\times W$")

    def test_table_row(self):
        assert _TABLE_ROW_RE.match("| 지진구역 | 구역계수 (Z) |")
        assert _TABLE_ROW_RE.match("|----------|-------------|")

    def test_table_row_negative(self):
        assert not _TABLE_ROW_RE.match("일반 텍스트 줄")

    def test_xref_section(self):
        assert _XREF_RE.search("1.1절 참조")

    def test_xref_formula(self):
        assert _XREF_RE.search("식 (1.3-1)")
        assert _XREF_RE.search("식(1.3-1)")

    def test_xref_table(self):
        assert _XREF_RE.search("표 1.2")


class TestChunker:
    """Test the Chunker class."""

    def test_chunk_document_returns_chunks(self, settings: Settings, sample_pages: list[dict]):
        chunker = Chunker(settings)
        chunks = chunker.chunk_document(sample_pages, doc_name="test_doc")
        assert len(chunks) > 0

    def test_chunks_have_metadata(self, settings: Settings, sample_pages: list[dict]):
        chunker = Chunker(settings)
        chunks = chunker.chunk_document(sample_pages, doc_name="test_doc")
        for chunk in chunks:
            assert chunk.doc_name == "test_doc"
            assert chunk.page_start >= 1
            assert chunk.chunk_type in ("text", "table", "formula")

    def test_table_preserved_as_single_chunk(self, settings: Settings, sample_pages: list[dict]):
        chunker = Chunker(settings)
        chunks = chunker.chunk_document(sample_pages, doc_name="test_doc")
        table_chunks = [c for c in chunks if c.has_table]
        assert len(table_chunks) >= 1
        for tc in table_chunks:
            assert "|" in tc.text

    def test_formula_detected(self, settings: Settings, sample_pages: list[dict]):
        chunker = Chunker(settings)
        chunks = chunker.chunk_document(sample_pages, doc_name="test_doc")
        formula_chunks = [c for c in chunks if c.has_formula]
        assert len(formula_chunks) >= 1

    def test_token_limit_respected(self, settings: Settings, sample_pages: list[dict]):
        chunker = Chunker(settings)
        chunks = chunker.chunk_document(sample_pages, doc_name="test_doc")
        for chunk in chunks:
            token_count = chunker.count_tokens(chunk.text)
            # Allow some tolerance for atomic blocks (tables/formulas)
            if chunk.chunk_type == "text":
                assert token_count <= settings.chunking.max_tokens + 10

    def test_to_dict(self, settings: Settings, sample_pages: list[dict]):
        chunker = Chunker(settings)
        chunks = chunker.chunk_document(sample_pages, doc_name="test_doc")
        d = chunks[0].to_dict()
        assert "text" in d
        assert "doc_name" in d
        assert "page_start" in d
        assert "chunk_type" in d
        assert "has_formula" in d
        assert "has_table" in d

    def test_section_hierarchy_extracted(self, settings: Settings, sample_pages: list[dict]):
        chunker = Chunker(settings)
        chunks = chunker.chunk_document(sample_pages, doc_name="test_doc")
        hierarchies = [c.section_hierarchy for c in chunks if c.section_hierarchy]
        # Should find "1.1", "1.2", "1.3"
        assert any("1.1" in h for h in hierarchies)

    def test_count_tokens(self, settings: Settings):
        chunker = Chunker(settings)
        count = chunker.count_tokens("안녕하세요 세계")
        assert count > 0
        assert isinstance(count, int)
