"""Retriever — hybrid search via Elasticsearch RRF."""

from __future__ import annotations

from src.config import Settings
from src.ingest.embedder import Embedder
from src.store.es_store import ESStore


class Retriever:
    """Embed the query, then run RRF hybrid search."""

    def __init__(self, settings: Settings) -> None:
        self._embedder = Embedder(settings)
        self._store = ESStore(settings)
        self._top_k = settings.search.top_k

    def retrieve(self, question: str, top_k: int | None = None) -> list[dict]:
        """Return top-k relevant chunks for *question*."""
        k = top_k or self._top_k
        query_embedding = self._embedder.embed_query(question)
        return self._store.hybrid_search(question, query_embedding, top_k=k)
