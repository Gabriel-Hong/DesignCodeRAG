"""Query pipeline — retrieval → generation."""

from __future__ import annotations

from dataclasses import dataclass, field

from src.config import Settings
from src.query.generator import Generator
from src.query.retriever import Retriever


@dataclass
class QueryResult:
    """Result of a single query."""
    answer: str
    sources: list[dict]


class QueryPipeline:
    """Orchestrates retrieval + answer generation."""

    def __init__(self, settings: Settings) -> None:
        self._retriever = Retriever(settings)
        self._generator = Generator(settings)
        self._history: list[dict] = []

    def ask(self, question: str) -> QueryResult:
        """Single-turn Q&A."""
        chunks = self._retriever.retrieve(question)
        answer = self._generator.generate(question, chunks)
        return QueryResult(answer=answer, sources=chunks)

    def chat(self, question: str) -> QueryResult:
        """Multi-turn conversational Q&A (maintains history)."""
        chunks = self._retriever.retrieve(question)
        answer = self._generator.generate(question, chunks, history=self._history)

        self._history.append({"role": "user", "content": question})
        self._history.append({"role": "assistant", "content": answer})

        return QueryResult(answer=answer, sources=chunks)

    def clear_history(self) -> None:
        self._history.clear()
