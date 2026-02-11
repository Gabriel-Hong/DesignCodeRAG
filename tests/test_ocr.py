"""Tests for OCR module (unit tests — no API calls)."""

from __future__ import annotations

import pytest
from unittest.mock import patch, MagicMock
from pathlib import Path

from src.ingest.ocr import is_scanned_pdf


class TestIsScannedPdf:
    """Test scanned PDF detection (mocked — no real PDF files needed)."""

    def test_scanned_pdf_detected(self, tmp_path: Path):
        """A PDF with very little text should be detected as scanned."""
        import fitz
        # Create a minimal PDF with an image but no text
        doc = fitz.open()
        page = doc.new_page()
        # Don't add any text — simulates a scanned page
        pdf_path = tmp_path / "scanned.pdf"
        doc.save(str(pdf_path))
        doc.close()

        assert is_scanned_pdf(pdf_path, threshold=50) is True

    def test_text_pdf_not_scanned(self, tmp_path: Path):
        """A PDF with substantial text should not be detected as scanned."""
        import fitz
        doc = fitz.open()
        page = doc.new_page()
        # Insert real text
        text = "이 지침은 성능기반 내진설계의 일반적인 절차를 규정한다. " * 20
        page.insert_text((72, 72), text, fontsize=11)
        pdf_path = tmp_path / "text.pdf"
        doc.save(str(pdf_path))
        doc.close()

        assert is_scanned_pdf(pdf_path, threshold=50) is False
