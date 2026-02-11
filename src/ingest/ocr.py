"""OCR for scanned PDFs using GPT Vision API."""

from __future__ import annotations

import base64
import io
from pathlib import Path

import fitz  # PyMuPDF
from openai import OpenAI

from src.config import Settings


def _page_to_png_base64(page: fitz.Page, dpi: int) -> str:
    """Render a PDF page to a base64-encoded PNG string."""
    pix = page.get_pixmap(dpi=dpi)
    png_bytes = pix.tobytes("png")
    return base64.b64encode(png_bytes).decode("ascii")


def is_scanned_pdf(pdf_path: str | Path, threshold: int = 50) -> bool:
    """Detect whether a PDF is scanned (image-based) by checking text content.

    Samples up to 5 pages. If the average character count per page
    is below *threshold*, the PDF is considered scanned.
    """
    doc = fitz.open(str(pdf_path))
    sample_pages = min(len(doc), 5)
    total_chars = 0
    for i in range(sample_pages):
        total_chars += len(doc[i].get_text().strip())
    doc.close()
    avg_chars = total_chars / max(sample_pages, 1)
    return avg_chars < threshold


class OCRProcessor:
    """Extract text from scanned PDF pages via GPT Vision."""

    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self._client = OpenAI()  # reads OPENAI_API_KEY from env
        self._ocr_cfg = settings.ocr
        self._prompt = settings.prompts.ocr

    def process_pdf(self, pdf_path: str | Path) -> list[dict]:
        """OCR every page in the PDF.

        Returns a list of dicts:
            [{"page": 1, "text": "...markdown..."}, ...]
        """
        doc = fitz.open(str(pdf_path))
        results: list[dict] = []

        for page_num in range(len(doc)):
            page = doc[page_num]
            b64 = _page_to_png_base64(page, dpi=self._ocr_cfg.dpi)
            text = self._ocr_page(b64)
            results.append({"page": page_num + 1, "text": text})

        doc.close()
        return results

    def process_pages(self, pdf_path: str | Path, pages: list[int]) -> list[dict]:
        """OCR specific pages (1-indexed)."""
        doc = fitz.open(str(pdf_path))
        results: list[dict] = []

        for page_num in pages:
            if page_num < 1 or page_num > len(doc):
                continue
            page = doc[page_num - 1]
            b64 = _page_to_png_base64(page, dpi=self._ocr_cfg.dpi)
            text = self._ocr_page(b64)
            results.append({"page": page_num, "text": text})

        doc.close()
        return results

    def _ocr_page(self, image_b64: str) -> str:
        """Send a single page image to GPT Vision and return extracted text."""
        response = self._client.chat.completions.create(
            model=self._ocr_cfg.model,
            max_completion_tokens=self._ocr_cfg.max_tokens,
            messages=[
                {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": self._prompt},
                        {
                            "type": "image_url",
                            "image_url": {
                                "url": f"data:image/png;base64,{image_b64}",
                                "detail": "high",
                            },
                        },
                    ],
                }
            ],
        )
        return response.choices[0].message.content or ""
