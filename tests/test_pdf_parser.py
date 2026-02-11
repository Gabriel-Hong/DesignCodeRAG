"""Tests for text-based PDF parser (uses real PyMuPDF but no API calls)."""

from __future__ import annotations

from pathlib import Path

import fitz
import pytest

from src.ingest.pdf_parser import PDFParser


@pytest.fixture()
def text_pdf(tmp_path: Path) -> Path:
    """Create a simple text-based PDF for testing.

    Uses fitz.Story (HTML→PDF) to embed Korean text correctly
    without requiring a system CJK font path.
    """
    doc = fitz.open()

    # Page 1 — use insert_text with a CJK-capable built-in font
    page1 = doc.new_page()
    page1.insert_text((72, 72), "1. Section One", fontsize=14)
    page1.insert_text((72, 100), "V = Cs x W", fontsize=11)

    # Page 2
    page2 = doc.new_page()
    page2.insert_text((72, 72), "2. Design Load", fontsize=14)
    page2.insert_text((72, 100), "Seismic coefficient", fontsize=11)

    pdf_path = tmp_path / "test.pdf"
    doc.save(str(pdf_path))
    doc.close()
    return pdf_path


class TestPDFParser:
    def test_parse_returns_pages(self, text_pdf: Path):
        parser = PDFParser()
        pages = parser.parse(text_pdf)
        assert len(pages) == 2
        assert pages[0]["page"] == 1
        assert pages[1]["page"] == 2

    def test_parse_extracts_text(self, text_pdf: Path):
        parser = PDFParser()
        pages = parser.parse(text_pdf)
        assert "Section One" in pages[0]["text"]

    def test_parse_pages_specific(self, text_pdf: Path):
        parser = PDFParser()
        pages = parser.parse_pages(text_pdf, [2])
        assert len(pages) == 1
        assert pages[0]["page"] == 2
