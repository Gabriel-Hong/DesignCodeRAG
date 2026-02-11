"""Text-based PDF parser using PyMuPDF4LLM.

For scanned PDFs, use src.ingest.ocr instead.
This module handles PDFs that already contain extractable text.
"""

from __future__ import annotations

from pathlib import Path

import fitz  # PyMuPDF
import pymupdf4llm


class PDFParser:
    """Extract structured markdown from text-based PDF files."""

    def parse(self, pdf_path: str | Path) -> list[dict]:
        """Parse a text-based PDF into per-page markdown.

        Returns:
            [{"page": 1, "text": "...markdown..."}, ...]
        """
        path = str(pdf_path)
        doc = fitz.open(path)
        pages: list[dict] = []

        for page_num in range(len(doc)):
            md = pymupdf4llm.to_markdown(
                path,
                pages=[page_num],
                table_strategy="lines_strict",
            )
            pages.append({"page": page_num + 1, "text": md})

        doc.close()
        return pages

    def parse_pages(self, pdf_path: str | Path, page_numbers: list[int]) -> list[dict]:
        """Parse specific pages (1-indexed) from a text-based PDF."""
        path = str(pdf_path)
        pages: list[dict] = []

        for page_num in page_numbers:
            md = pymupdf4llm.to_markdown(
                path,
                pages=[page_num - 1],  # pymupdf4llm uses 0-indexed
                table_strategy="lines_strict",
            )
            pages.append({"page": page_num, "text": md})

        return pages
