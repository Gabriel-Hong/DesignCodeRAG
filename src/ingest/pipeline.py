"""Ingest pipeline — orchestrates PDF parsing → chunking → embedding → ES indexing."""

from __future__ import annotations

from pathlib import Path

from rich.progress import Progress, SpinnerColumn, TextColumn, BarColumn

from src.cli.display import console
from src.config import Settings
from src.ingest.chunker import Chunker
from src.ingest.embedder import Embedder
from src.ingest.ocr import OCRProcessor, is_scanned_pdf
from src.ingest.pdf_parser import PDFParser
from src.store.es_store import ESStore


class IngestPipeline:
    """End-to-end document ingestion."""

    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self._ocr = OCRProcessor(settings)
        self._parser = PDFParser()
        self._chunker = Chunker(settings)
        self._embedder = Embedder(settings)
        self._store = ESStore(settings)

    def ingest_document(self, file_path: str | Path, force: bool = False) -> int:
        """Ingest a single PDF document. Returns the number of chunks indexed.

        If the document is already ingested and *force* is False, skips it.
        """
        path = Path(file_path)
        doc_name = path.stem

        self._store.ensure_index()

        if not force and self._store.doc_exists(doc_name):
            return 0

        if force:
            self._store.delete_by_doc_name(doc_name)

        with Progress(
            SpinnerColumn(),
            TextColumn("[bold blue]{task.description}"),
            BarColumn(),
            TextColumn("[progress.percentage]{task.percentage:>3.0f}%"),
            console=console,
        ) as progress:
            # Step 1: Extract text
            task = progress.add_task(f"[1/4] Parsing {path.name}...", total=4)

            scanned = is_scanned_pdf(path, threshold=self._settings.ocr.scanned_threshold)
            if scanned:
                pages = self._ocr.process_pdf(path)
            else:
                pages = self._parser.parse(path)
            progress.update(task, advance=1)

            # Step 2: Chunk
            progress.update(task, description=f"[2/4] Chunking {path.name}...")
            chunks = self._chunker.chunk_document(pages, doc_name=doc_name)
            progress.update(task, advance=1)

            # Step 3: Embed
            progress.update(task, description=f"[3/4] Embedding {len(chunks)} chunks...")
            texts = [c.text for c in chunks]
            embeddings = self._embedder.embed_texts(texts)
            progress.update(task, advance=1)

            # Step 4: Index
            progress.update(task, description=f"[4/4] Indexing {len(chunks)} chunks...")
            docs = []
            for chunk, emb in zip(chunks, embeddings):
                d = chunk.to_dict()
                d["embedding"] = emb
                docs.append(d)
            indexed = self._store.index_chunks(docs)
            progress.update(task, advance=1)

        return indexed

    def ingest_directory(self, dir_path: str | Path, force: bool = False) -> dict[str, int]:
        """Ingest all PDFs in a directory. Returns {filename: chunk_count}."""
        directory = Path(dir_path)
        results: dict[str, int] = {}

        pdf_files = sorted(directory.glob("*.pdf"))
        if not pdf_files:
            return results

        for pdf_file in pdf_files:
            count = self.ingest_document(pdf_file, force=force)
            results[pdf_file.name] = count

        return results
