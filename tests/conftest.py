"""Shared test fixtures."""

from __future__ import annotations

import pytest

from src.config import Settings, ChunkingConfig, EmbeddingConfig, LLMConfig, SearchConfig, OCRConfig, Prompts, ElasticsearchConfig, ConversationConfig


@pytest.fixture()
def settings() -> Settings:
    """Return a Settings instance with test-friendly defaults."""
    return Settings(
        llm=LLMConfig(model="gpt-5-mini", temperature=0.0, max_tokens=512),
        embedding=EmbeddingConfig(model="text-embedding-3-small", dimensions=1536, batch_size=10),
        chunking=ChunkingConfig(max_tokens=512, overlap_tokens=64, encoding="o200k_base"),
        elasticsearch=ElasticsearchConfig(url="http://localhost:9200", index_name="design-code-test"),
        search=SearchConfig(top_k=5, num_candidates_multiplier=5, bm25_boost=0.3, knn_boost=0.7, section_title_boost=0.3),
        ocr=OCRConfig(model="gpt-5-mini", max_tokens=4096, dpi=150, scanned_threshold=50),
        conversation=ConversationConfig(max_history=5),
        prompts=Prompts(
            system="테스트용 시스템 프롬프트",
            answer="## 참고 자료\n{context}\n\n## 질문\n{question}",
            ocr="테스트용 OCR 프롬프트",
            source_format="[{doc_name}, p.{page}, {section}]",
        ),
    )


@pytest.fixture()
def sample_pages() -> list[dict]:
    """Return sample page data for testing chunker."""
    return [
        {
            "page": 1,
            "text": (
                "# 1. 총칙\n"
                "\n"
                "## 1.1 적용 범위\n"
                "\n"
                "이 지침은 성능기반 내진설계의 일반적인 절차를 규정한다.\n"
                "모든 건축물의 내진설계에 적용할 수 있다.\n"
            ),
        },
        {
            "page": 2,
            "text": (
                "## 1.2 설계 하중\n"
                "\n"
                "구조물에 작용하는 지진하중은 다음과 같이 산정한다.\n"
                "\n"
                "V = C_s × W\n"
                "\n"
                "여기서,\n"
                "V = 밑면 전단력 (kN)\n"
                "C_s = 지진응답계수\n"
                "W = 유효 건물 중량 (kN)\n"
                "\n"
                "| 지진구역 | 구역계수 (Z) |\n"
                "|----------|-------------|\n"
                "| I        | 0.11        |\n"
                "| II       | 0.07        |\n"
            ),
        },
        {
            "page": 3,
            "text": (
                "## 1.3 내진등급\n"
                "\n"
                "건축물의 내진등급은 중요도에 따라 특, I, II 등급으로 분류한다.\n"
                "내진등급에 따라 내진설계범주가 결정된다.\n"
                "식 (1.3-1)에 따라 응답수정계수를 적용한다.\n"
                "\n"
                "1.1절 참조\n"
                "표 1.2에 지진구역 계수를 정리하였다.\n"
            ),
        },
    ]
