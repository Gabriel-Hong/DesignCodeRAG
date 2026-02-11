"""Elasticsearch index settings — Nori analyzer + dense_vector mapping."""

from __future__ import annotations


def build_index_settings(dims: int = 1536) -> dict:
    """Return the full index settings + mappings dict for ES index creation."""
    return {
        "settings": {
            "analysis": {
                "tokenizer": {
                    "nori_tokenizer": {
                        "type": "nori_tokenizer",
                        "decompound_mode": "mixed",
                    }
                },
                "filter": {
                    "nori_pos_filter": {
                        "type": "nori_part_of_speech",
                        "stoptags": [
                            # 어미(E)
                            "E",
                            # 감탄사(IC)
                            "IC",
                            # 조사(J)
                            "J",
                            # 부사(MAG, MAJ)
                            "MAG", "MAJ",
                            # 관형사(MM)
                            "MM",
                            # 구두점·괄호(SP, SSC, SSO, SC, SE)
                            "SP", "SSC", "SSO", "SC", "SE",
                            # 접사(XPN, XSA, XSN, XSV)
                            "XPN", "XSA", "XSN", "XSV",
                            # 알 수 없는 형태소·기타(UNA, NA, VSV)
                            "UNA", "NA", "VSV",
                        ],
                    }
                },
                "analyzer": {
                    "nori_analyzer": {
                        "type": "custom",
                        "tokenizer": "nori_tokenizer",
                        "filter": [
                            "nori_readingform",
                            "nori_pos_filter",
                            "lowercase",
                        ],
                    }
                },
            }
        },
        "mappings": {
            "properties": {
                "text": {
                    "type": "text",
                    "analyzer": "nori_analyzer",
                },
                "embedding": {
                    "type": "dense_vector",
                    "dims": dims,
                    "index": True,
                    "similarity": "cosine",
                },
                "doc_name": {"type": "keyword"},
                "page_start": {"type": "integer"},
                "page_end": {"type": "integer"},
                "section_title": {
                    "type": "text",
                    "analyzer": "nori_analyzer",
                },
                "section_hierarchy": {"type": "keyword"},
                "chunk_type": {"type": "keyword"},
                "has_formula": {"type": "boolean"},
                "has_table": {"type": "boolean"},
                "ingested_at": {"type": "date"},
            }
        },
    }
