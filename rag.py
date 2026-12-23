"""Hybrid search (Qdrant in-memory + BM25) over Indian GST Section 17(5) ITC rules."""

from __future__ import annotations

import hashlib
import json
import math
import re
from pathlib import Path
from typing import Any

from pydantic import BaseModel
from qdrant_client import QdrantClient
from qdrant_client.models import Distance, PointStruct, VectorParams
from rank_bm25 import BM25Okapi


RULES_PATH = Path(__file__).parent / "gst_section_17_5.json"
VECTOR_DIM = 256
COLLECTION_NAME = "gst_section_17_5"


class RuleCitation(BaseModel):
    rule_id: str
    section: str
    title: str
    rule_text: str
    exception_note: str
    citation: str
    score: float


def _tokenize(text: str) -> list[str]:
    """Lowercase alphanumeric tokenization preserving HSN/SAC and section numbers."""
    return re.findall(r"[a-z0-9]+", text.lower())


def _embed_text(text: str, dim: int = VECTOR_DIM) -> list[float]:
    """Deterministic lightweight hashed n-gram embedding for offline Qdrant search.

    Combines word unigrams, word bigrams, and character 4-grams into an L2-normalized
    dense vector so Qdrant :memory: runs with zero external model downloads.
    """
    vec = [0.0] * dim
    tokens = _tokenize(text)
    if not tokens:
        return vec

    features: list[tuple[str, float]] = []
    for tok in tokens:
        features.append((f"w:{tok}", 2.0))
    for a, b in zip(tokens, tokens[1:]):
        features.append((f"bg:{a}_{b}", 1.5))

    compact = " ".join(tokens)
    for i in range(max(0, len(compact) - 3)):
        features.append((f"c4:{compact[i:i+4]}", 0.5))

    for feat, weight in features:
        digest = hashlib.blake2b(feat.encode("utf-8"), digest_size=8).digest()
        idx = int.from_bytes(digest[:4], "little") % dim
        sign = 1.0 if (digest[4] & 1) == 0 else -1.0
        vec[idx] += sign * weight

    norm = math.sqrt(sum(v * v for v in vec))
    if norm > 0:
        vec = [v / norm for v in vec]
    return vec


class GSTRuleRetriever:
    """Hybrid retriever combining Qdrant in-memory cosine search and BM25 via RRF."""

    def __init__(self, rules_path: Path = RULES_PATH) -> None:
        self.rules_path = rules_path
        self.rules: list[dict[str, Any]] = json.loads(rules_path.read_text(encoding="utf-8"))

        # Initialize Qdrant in-memory vector store
        self.qdrant = QdrantClient(":memory:")
        self.qdrant.create_collection(
            collection_name=COLLECTION_NAME,
            vectors_config=VectorParams(size=VECTOR_DIM, distance=Distance.COSINE),
        )

        points: list[PointStruct] = []
        tokenized_corpus: list[list[str]] = []
        self._id_to_idx: dict[str, int] = {}

        for idx, rule in enumerate(self.rules):
            doc_text = self._build_doc_text(rule)
            tokenized_corpus.append(_tokenize(doc_text))
            self._id_to_idx[rule["id"]] = idx
            points.append(
                PointStruct(
                    id=idx,
                    vector=_embed_text(doc_text),
                    payload=rule,
                )
            )

        self.qdrant.upsert(collection_name=COLLECTION_NAME, points=points)
        self.bm25 = BM25Okapi(tokenized_corpus)

    @staticmethod
    def _build_doc_text(rule: dict[str, Any]) -> str:
        parts = [
            rule.get("section", ""),
            rule.get("title", ""),
            " ".join(rule.get("hsn_sac_hints", [])),
            " ".join(rule.get("keywords", [])),
            rule.get("rule_text", ""),
            rule.get("exception_note", ""),
        ]
        return " ".join(parts)

    def search(self, query: str, top_k: int = 3) -> list[RuleCitation]:
        """Run hybrid Qdrant + BM25 search fused with Reciprocal Rank Fusion (RRF)."""
        if not query.strip():
            return []

        # 1. Dense search in Qdrant
        query_vec = _embed_text(query)
        qdrant_hits = self.qdrant.query_points(
            collection_name=COLLECTION_NAME,
            query=query_vec,
            limit=len(self.rules),
        ).points
        dense_ranks = {int(hit.id): rank for rank, hit in enumerate(qdrant_hits, start=1)}

        # 2. Sparse BM25 search
        bm25_scores = self.bm25.get_scores(_tokenize(query))
        bm25_sorted = sorted(range(len(self.rules)), key=lambda i: bm25_scores[i], reverse=True)
        sparse_ranks = {idx: rank for rank, idx in enumerate(bm25_sorted, start=1)}

        # 3. Reciprocal Rank Fusion (k=60)
        rrf_k = 60
        fused: list[tuple[int, float]] = []
        for idx in range(len(self.rules)):
            score = (1.0 / (rrf_k + dense_ranks.get(idx, len(self.rules) + 1))) + (
                1.0 / (rrf_k + sparse_ranks.get(idx, len(self.rules) + 1))
            )
            fused.append((idx, score))

        fused.sort(key=lambda pair: pair[1], reverse=True)

        results: list[RuleCitation] = []
        for idx, score in fused[:top_k]:
            rule = self.rules[idx]
            results.append(
                RuleCitation(
                    rule_id=rule["id"],
                    section=rule["section"],
                    title=rule["title"],
                    rule_text=rule["rule_text"],
                    exception_note=rule["exception_note"],
                    citation=rule["citation"],
                    score=round(score, 6),
                )
            )
        return results
