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
        md_pages = pymupdf4llm.to_markdown(
            path,
            table_strategy="lines_strict",
            page_chunks=True,
        )
        return [
            {"page": chunk["metadata"]["page"] + 1, "text": chunk["text"]}
            for chunk in md_pages
        ]

    def parse_pages(self, pdf_path: str | Path, page_numbers: list[int]) -> list[dict]:
        """Parse specific pages (1-indexed) from a text-based PDF."""
        path = str(pdf_path)
        zero_indexed = [p - 1 for p in page_numbers]
        md_pages = pymupdf4llm.to_markdown(
            path,
            pages=zero_indexed,
            table_strategy="lines_strict",
            page_chunks=True,
        )
        return [
            {"page": chunk["metadata"]["page"] + 1, "text": chunk["text"]}
            for chunk in md_pages
        ]
