"""In-memory hybrid index: 0.6 vector + 0.4 BM25, top 20, optional rerank, top 6 (Playbook 5.3).

BM25 scores are divided by the best BM25 score of the query so both parts live on a 0..1 scale.
Both weights are configurable and meant to be tuned on the retrieval gold set.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Protocol

from app.rag.bm25 import BM25
from app.rag.embedder import Embedder, Vector, cosine
from app.rag.models import Chunk, Hit


@dataclass(frozen=True)
class SearchConfig:
    vector_weight: float = 0.6
    bm25_weight: float = 0.4
    candidates: int = 50
    top_k: int = 6


class Reranker(Protocol):
    """Optional cross-encoder (bge-reranker-v2-m3 later). Returns hits best first."""

    def rerank(self, query: str, hits: Sequence[Hit]) -> list[Hit]: ...


class HybridIndex:
    def __init__(self, embedder: Embedder, config: SearchConfig | None = None) -> None:
        self._embedder = embedder
        self.config = config or SearchConfig()
        self._chunks: list[Chunk] = []
        self._vectors: list[Vector] = []
        self._bm25 = BM25()
        self._dirty = False

    def __len__(self) -> int:
        return len(self._chunks)

    def add(self, chunks: Sequence[Chunk]) -> None:
        if not chunks:
            return
        self._vectors.extend(self._embedder.embed_passages([c.text for c in chunks]))
        self._chunks.extend(chunks)
        self._dirty = True

    def chunks(self) -> list[Chunk]:
        return list(self._chunks)

    def search(
        self,
        query: str,
        *,
        sections: frozenset[str] | None = None,
        document_id: str | None = None,
        accept: Callable[[Chunk], bool] | None = None,
        reranker: Reranker | None = None,
    ) -> list[Hit]:
        if self._dirty:
            self._bm25.fit([c.text for c in self._chunks])
            self._dirty = False
        positions = [
            i
            for i, c in enumerate(self._chunks)
            if (sections is None or c.section in sections)
            and (document_id is None or c.document_id == document_id)
            and (accept is None or accept(c))
        ]
        if not positions:
            return []
        qvec = self._embedder.embed_query(query)
        raw_bm25 = {i: self._bm25.score(query, i) for i in positions}
        best = max(raw_bm25.values()) or 1.0
        cfg = self.config
        scored = []
        for i in positions:
            vec = max(0.0, cosine(qvec, self._vectors[i]))
            keyword = raw_bm25[i] / best
            scored.append((cfg.vector_weight * vec + cfg.bm25_weight * keyword, vec, keyword, i))
        scored.sort(key=lambda s: (-s[0], s[3]))
        hits = [
            Hit(chunk=self._chunks[i], score=s, vector_score=v, bm25_score=k, rank=rank)
            for rank, (s, v, k, i) in enumerate(scored[: cfg.candidates], start=1)
        ]
        if reranker is not None:
            hits = reranker.rerank(query, hits)
        return [h.model_copy(update={"rank": r}) for r, h in enumerate(hits[: cfg.top_k], start=1)]
