"""Configuration loader — merges settings.yaml, prompts.yaml, and .env."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

import yaml
from dotenv import load_dotenv

# ── Paths ────────────────────────────────────────────
_PROJECT_ROOT = Path(__file__).resolve().parent.parent
_CONFIG_DIR = _PROJECT_ROOT / "config"


def _load_yaml(name: str) -> dict:
    path = _CONFIG_DIR / name
    with open(path, encoding="utf-8") as f:
        return yaml.safe_load(f)


# ── Dataclasses ──────────────────────────────────────

@dataclass
class LLMConfig:
    model: str = "gpt-5-mini"
    max_tokens: int = 2048


@dataclass
class EmbeddingConfig:
    model: str = "text-embedding-3-small"
    dimensions: int = 1536
    batch_size: int = 100


@dataclass
class ChunkingConfig:
    max_tokens: int = 512
    overlap_tokens: int = 64
    encoding: str = "o200k_base"


@dataclass
class ElasticsearchConfig:
    url: str = "http://localhost:9200"
    username: str | None = None
    password: str | None = None
    index_name: str = "design-code"


@dataclass
class SearchConfig:
    top_k: int = 5
    num_candidates_multiplier: int = 5
    bm25_boost: float = 0.3
    knn_boost: float = 0.7
    section_title_boost: float = 0.3


@dataclass
class OCRConfig:
    model: str = "gpt-5-mini"
    max_tokens: int = 4096
    dpi: int = 300
    scanned_threshold: int = 50


@dataclass
class ConversationConfig:
    max_history: int = 5


@dataclass
class Prompts:
    system: str = ""
    answer: str = ""
    ocr: str = ""
    source_format: str = "[{doc_name}, p.{page}, {section}]"


@dataclass
class Settings:
    llm: LLMConfig = field(default_factory=LLMConfig)
    embedding: EmbeddingConfig = field(default_factory=EmbeddingConfig)
    chunking: ChunkingConfig = field(default_factory=ChunkingConfig)
    elasticsearch: ElasticsearchConfig = field(default_factory=ElasticsearchConfig)
    search: SearchConfig = field(default_factory=SearchConfig)
    ocr: OCRConfig = field(default_factory=OCRConfig)
    conversation: ConversationConfig = field(default_factory=ConversationConfig)
    prompts: Prompts = field(default_factory=Prompts)


def _apply_dict(dc: object, d: dict) -> None:
    """Recursively apply dict values to a dataclass instance."""
    for key, value in d.items():
        if not hasattr(dc, key):
            continue
        current = getattr(dc, key)
        if isinstance(value, dict) and hasattr(current, "__dataclass_fields__"):
            _apply_dict(current, value)
        else:
            setattr(dc, key, value)


def load_settings() -> Settings:
    """Load and merge all configuration sources."""
    load_dotenv(_PROJECT_ROOT / ".env")

    settings = Settings()

    # settings.yaml
    raw = _load_yaml("settings.yaml")
    _apply_dict(settings, raw)

    # prompts.yaml
    prompts_raw = _load_yaml("prompts.yaml")
    _apply_dict(settings.prompts, prompts_raw)

    # .env overrides
    settings.elasticsearch.url = os.getenv("ES_URL", settings.elasticsearch.url)
    settings.elasticsearch.username = os.getenv("ES_USERNAME", settings.elasticsearch.username)
    settings.elasticsearch.password = os.getenv("ES_PASSWORD", settings.elasticsearch.password)

    return settings
