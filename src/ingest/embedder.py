"""Batch embedding generation via OpenAI text-embedding-3-small."""

from __future__ import annotations

from openai import OpenAI

from src.config import Settings


class Embedder:
    """Generate embeddings in batches."""

    def __init__(self, settings: Settings) -> None:
        self._client = OpenAI()
        self._model = settings.embedding.model
        self._dims = settings.embedding.dimensions
        self._batch_size = settings.embedding.batch_size

    def embed_texts(self, texts: list[str]) -> list[list[float]]:
        """Embed a list of texts, batching as needed.

        Returns a list of embedding vectors (same order as input).
        """
        all_embeddings: list[list[float]] = []

        for i in range(0, len(texts), self._batch_size):
            batch = texts[i : i + self._batch_size]
            resp = self._client.embeddings.create(
                model=self._model,
                input=batch,
                dimensions=self._dims,
            )
            # API returns in order of input
            batch_embeddings = [d.embedding for d in resp.data]
            all_embeddings.extend(batch_embeddings)

        return all_embeddings

    def embed_query(self, text: str) -> list[float]:
        """Embed a single query string."""
        resp = self._client.embeddings.create(
            model=self._model,
            input=[text],
            dimensions=self._dims,
        )
        return resp.data[0].embedding
