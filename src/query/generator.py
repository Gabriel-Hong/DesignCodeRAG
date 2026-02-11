"""Answer generator — GPT-5 Mini with retrieved context."""

from __future__ import annotations

from openai import OpenAI

from src.config import Settings


class Generator:
    """Generate answers using retrieved chunks as context."""

    def __init__(self, settings: Settings) -> None:
        self._client = OpenAI()
        self._settings = settings
        self._llm_cfg = settings.llm
        self._prompts = settings.prompts

    def generate(
        self,
        question: str,
        chunks: list[dict],
        history: list[dict] | None = None,
    ) -> str:
        """Generate an answer from context chunks.

        *history* is a list of {"role": "user"|"assistant", "content": "..."}.
        """
        context = self._format_context(chunks)
        user_prompt = self._prompts.answer.format(
            context=context,
            question=question,
        )

        messages: list[dict] = [
            {"role": "system", "content": self._prompts.system},
        ]

        if history:
            max_hist = self._settings.conversation.max_history
            messages.extend(history[-max_hist * 2 :])

        messages.append({"role": "user", "content": user_prompt})

        response = self._client.chat.completions.create(
            model=self._llm_cfg.model,
            max_completion_tokens=self._llm_cfg.max_tokens,
            messages=messages,
        )
        return response.choices[0].message.content or ""

    def _format_context(self, chunks: list[dict]) -> str:
        """Format chunks into a numbered context string with source info."""
        parts: list[str] = []
        fmt = self._prompts.source_format

        for i, chunk in enumerate(chunks, 1):
            source = fmt.format(
                doc_name=chunk.get("doc_name", ""),
                page=chunk.get("page_start", "?"),
                section=chunk.get("section_title", ""),
            )
            parts.append(f"### 참고 {i} {source}\n{chunk['text']}")

        return "\n\n".join(parts)
