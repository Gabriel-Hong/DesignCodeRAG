"""Elasticsearch wrapper — CRUD + hybrid search (BM25 + kNN boost)."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from elasticsearch import Elasticsearch, NotFoundError

from src.config import Settings
from src.store.index_settings import build_index_settings


class ESStore:
    """Thin wrapper around the Elasticsearch client."""

    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        es_cfg = settings.elasticsearch

        connect_kwargs: dict[str, Any] = {"hosts": [es_cfg.url]}
        if es_cfg.username and es_cfg.password:
            connect_kwargs["basic_auth"] = (es_cfg.username, es_cfg.password)

        self._client = Elasticsearch(**connect_kwargs)
        self._index = es_cfg.index_name

    # ── Health ───────────────────────────────────────

    def ping(self) -> bool:
        return self._client.ping()

    # ── Index management ─────────────────────────────

    def ensure_index(self) -> None:
        """Create the index if it does not exist."""
        if self._client.indices.exists(index=self._index):
            return
        body = build_index_settings(dims=self._settings.embedding.dimensions)
        self._client.indices.create(index=self._index, body=body)

    def delete_index(self) -> None:
        self._client.indices.delete(index=self._index, ignore=[404])

    # ── Document operations ──────────────────────────

    def index_chunks(self, chunks: list[dict]) -> int:
        """Bulk-index a list of chunk dicts. Returns indexed count."""
        if not chunks:
            return 0

        actions: list[dict] = []
        for chunk in chunks:
            chunk.setdefault("ingested_at", datetime.now(timezone.utc).isoformat())
            actions.append({"index": {"_index": self._index}})
            actions.append(chunk)

        resp = self._client.bulk(operations=actions, refresh="wait_for")
        return sum(1 for item in resp["items"] if item["index"].get("result") in ("created", "updated"))

    def delete_by_doc_name(self, doc_name: str) -> int:
        """Delete all chunks for a given document. Returns deleted count."""
        resp = self._client.delete_by_query(
            index=self._index,
            body={"query": {"term": {"doc_name": doc_name}}},
            refresh=True,
        )
        return resp.get("deleted", 0)

    def doc_exists(self, doc_name: str) -> bool:
        resp = self._client.count(
            index=self._index,
            body={"query": {"term": {"doc_name": doc_name}}},
        )
        return resp["count"] > 0

    # ── Search ───────────────────────────────────────

    def hybrid_search(
        self,
        question: str,
        query_embedding: list[float],
        top_k: int | None = None,
    ) -> list[dict]:
        """Hybrid search combining BM25 (boost) + kNN (boost).

        Uses query + knn with manual boost weights.
        Compatible with ES basic (free) license.
        """
        search_cfg = self._settings.search
        k = top_k or search_cfg.top_k
        num_candidates = k * search_cfg.num_candidates_multiplier

        body: dict[str, Any] = {
            "query": {
                "bool": {
                    "should": [
                        {"match": {"text": {"query": question, "boost": search_cfg.bm25_boost}}},
                        {
                            "match": {
                                "section_title": {
                                    "query": question,
                                    "boost": search_cfg.section_title_boost,
                                }
                            }
                        },
                    ]
                }
            },
            "knn": {
                "field": "embedding",
                "query_vector": query_embedding,
                "k": k,
                "num_candidates": num_candidates,
                "boost": search_cfg.knn_boost,
            },
            "size": k,
        }

        resp = self._client.search(index=self._index, body=body)
        return [hit["_source"] for hit in resp["hits"]["hits"]]

    # ── Stats ────────────────────────────────────────

    def stats(self) -> dict:
        """Return index-level statistics."""
        try:
            count = self._client.count(index=self._index)["count"]
        except NotFoundError:
            return {"exists": False, "doc_count": 0, "documents": []}

        agg = self._client.search(
            index=self._index,
            body={
                "size": 0,
                "aggs": {
                    "docs": {
                        "terms": {"field": "doc_name", "size": 100}
                    }
                },
            },
        )
        documents = [
            {"name": b["key"], "chunks": b["doc_count"]}
            for b in agg["aggregations"]["docs"]["buckets"]
        ]
        return {"exists": True, "doc_count": count, "documents": documents}

    def list_documents(self) -> list[dict]:
        """Return list of ingested document names with chunk counts."""
        return self.stats().get("documents", [])
