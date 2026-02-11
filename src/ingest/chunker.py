"""Structure-aware chunker — preserves tables, formulas, and section hierarchy."""

from __future__ import annotations

import re
from dataclasses import dataclass, field

import tiktoken

from src.config import Settings

# ── Regex patterns ───────────────────────────────────

# Section headings: "1.2.3 제목" or "# 제목"
_HEADING_RE = re.compile(
    r"^(?:#{1,4}\s+.+|(?:\d+\.)+\d*\s+.+)$",
    re.MULTILINE,
)

# Formula patterns: (식 1.2-3), 식(1.2), LaTeX-ish
_FORMULA_RE = re.compile(
    r"(?:식\s*[\(\(]\s*[\d.]+-?\d*\s*[\)\)])"
    r"|(?:\$[^$]+\$)"
    r"|(?:[A-Za-zα-ωΑ-Ω]\s*[=<>≤≥±]\s*[^,\n]{3,})",
)

# "여기서" block (variable definitions following a formula)
_WHERE_BLOCK_RE = re.compile(r"^여기서[,:]?\s*$", re.MULTILINE)

# Markdown table row
_TABLE_ROW_RE = re.compile(r"^\|.+\|$", re.MULTILINE)

# Cross-references
_XREF_RE = re.compile(
    r"(?:\d+\.\d+절\s*참조)"
    r"|(?:식\s*[\(\(][\d.]+-?\d*[\)\)])"
    r"|(?:표\s*\d+[\.\-]\d+)",
)


@dataclass
class Chunk:
    """A single chunk ready for embedding and indexing."""
    text: str
    doc_name: str
    page_start: int
    page_end: int
    section_title: str = ""
    section_hierarchy: str = ""
    chunk_type: str = "text"  # text | table | formula
    has_formula: bool = False
    has_table: bool = False

    def to_dict(self) -> dict:
        return {
            "text": self.text,
            "doc_name": self.doc_name,
            "page_start": self.page_start,
            "page_end": self.page_end,
            "section_title": self.section_title,
            "section_hierarchy": self.section_hierarchy,
            "chunk_type": self.chunk_type,
            "has_formula": self.has_formula,
            "has_table": self.has_table,
        }


@dataclass
class _Section:
    """Intermediate representation of a document section."""
    title: str
    hierarchy: str
    page: int
    lines: list[str] = field(default_factory=list)


class Chunker:
    """Structure-aware chunker for Korean structural engineering documents."""

    def __init__(self, settings: Settings) -> None:
        cfg = settings.chunking
        self._max_tokens = cfg.max_tokens
        self._overlap_tokens = cfg.overlap_tokens
        self._enc = tiktoken.get_encoding(cfg.encoding)

    def chunk_document(
        self,
        pages: list[dict],  # [{"page": 1, "text": "..."}, ...]
        doc_name: str,
    ) -> list[Chunk]:
        """Split page-level text into structure-aware chunks."""
        # 1. Parse into sections
        sections = self._split_into_sections(pages)

        # 2. For each section, split into chunks respecting tables/formulas
        chunks: list[Chunk] = []
        for section in sections:
            chunks.extend(self._chunk_section(section, doc_name))

        return chunks

    # ── Section splitting ────────────────────────────

    def _split_into_sections(self, pages: list[dict]) -> list[_Section]:
        """Split pages into sections based on headings."""
        sections: list[_Section] = []
        current = _Section(title="", hierarchy="", page=1)

        for page_data in pages:
            page_num = page_data["page"]
            text = page_data["text"]

            for line in text.split("\n"):
                heading_match = _HEADING_RE.match(line.strip())
                if heading_match:
                    # Save previous section
                    if current.lines:
                        sections.append(current)
                    title = line.strip().lstrip("#").strip()
                    hierarchy = self._extract_hierarchy(title)
                    current = _Section(
                        title=title,
                        hierarchy=hierarchy,
                        page=page_num,
                        lines=[],
                    )
                else:
                    current.lines.append(line)

            # Track page end
            if current.lines:
                current._page_end = page_num  # type: ignore[attr-defined]

        if current.lines:
            sections.append(current)

        return sections

    def _extract_hierarchy(self, title: str) -> str:
        """Extract section number from title, e.g. '1.2.3 제목' -> '1.2.3'."""
        m = re.match(r"^((?:\d+\.)+\d*)", title)
        return m.group(1).rstrip(".") if m else ""

    # ── Section chunking ─────────────────────────────

    def _chunk_section(self, section: _Section, doc_name: str) -> list[Chunk]:
        """Split a section's lines into chunks, preserving tables and formulas."""
        chunks: list[Chunk] = []
        page_end = getattr(section, "_page_end", section.page)

        # Identify special blocks (tables, formulas)
        blocks = self._identify_blocks(section.lines)

        for block_type, block_lines in blocks:
            text = "\n".join(block_lines).strip()
            if not text:
                continue

            is_table = block_type == "table"
            is_formula = block_type == "formula"

            if is_table or is_formula:
                # Keep as single chunk (don't split)
                chunks.append(Chunk(
                    text=text,
                    doc_name=doc_name,
                    page_start=section.page,
                    page_end=page_end,
                    section_title=section.title,
                    section_hierarchy=section.hierarchy,
                    chunk_type=block_type,
                    has_formula=is_formula,
                    has_table=is_table,
                ))
            else:
                # Token-based splitting for regular text
                sub_chunks = self._token_split(text)
                for sc in sub_chunks:
                    has_formula = bool(_FORMULA_RE.search(sc))
                    chunks.append(Chunk(
                        text=sc,
                        doc_name=doc_name,
                        page_start=section.page,
                        page_end=page_end,
                        section_title=section.title,
                        section_hierarchy=section.hierarchy,
                        chunk_type="text",
                        has_formula=has_formula,
                        has_table=False,
                    ))

        return chunks

    def _identify_blocks(
        self, lines: list[str]
    ) -> list[tuple[str, list[str]]]:
        """Identify contiguous table/formula/text blocks in a list of lines."""
        blocks: list[tuple[str, list[str]]] = []
        current_type = "text"
        current_lines: list[str] = []
        in_where_block = False

        for line in lines:
            stripped = line.strip()

            # Table detection
            if _TABLE_ROW_RE.match(stripped):
                if current_type != "table":
                    if current_lines:
                        blocks.append((current_type, current_lines))
                    current_type = "table"
                    current_lines = []
                current_lines.append(line)
                continue

            # End of table
            if current_type == "table" and not _TABLE_ROW_RE.match(stripped):
                blocks.append((current_type, current_lines))
                current_type = "text"
                current_lines = []

            # Formula detection: "여기서" block
            if _WHERE_BLOCK_RE.match(stripped):
                in_where_block = True
                if current_type != "formula":
                    if current_lines:
                        blocks.append((current_type, current_lines))
                    current_type = "formula"
                    current_lines = []
                current_lines.append(line)
                continue

            # Inside "여기서" block — continues until empty line or next heading
            if in_where_block:
                if not stripped:
                    in_where_block = False
                    blocks.append((current_type, current_lines))
                    current_type = "text"
                    current_lines = []
                else:
                    current_lines.append(line)
                continue

            # Standalone formula line
            if _FORMULA_RE.search(stripped) and len(stripped) < 200:
                if current_type != "formula":
                    if current_lines:
                        blocks.append((current_type, current_lines))
                    current_type = "formula"
                    current_lines = []
                current_lines.append(line)
                continue

            # End of formula block
            if current_type == "formula" and not _FORMULA_RE.search(stripped):
                blocks.append((current_type, current_lines))
                current_type = "text"
                current_lines = []

            # Regular text
            current_lines.append(line)

        if current_lines:
            blocks.append((current_type, current_lines))

        return blocks

    # ── Token-based splitting ────────────────────────

    def _token_split(self, text: str) -> list[str]:
        """Split text into chunks of max_tokens with overlap."""
        tokens = self._enc.encode(text)

        if len(tokens) <= self._max_tokens:
            return [text]

        chunks: list[str] = []
        start = 0
        while start < len(tokens):
            end = min(start + self._max_tokens, len(tokens))
            chunk_tokens = tokens[start:end]
            chunk_text = self._enc.decode(chunk_tokens)
            chunks.append(chunk_text)

            if end >= len(tokens):
                break
            start = end - self._overlap_tokens

        return chunks

    def count_tokens(self, text: str) -> int:
        """Count tokens in a text string."""
        return len(self._enc.encode(text))
