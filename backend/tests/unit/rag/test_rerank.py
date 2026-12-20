"""PhraseReranker: reorders only, generic signals, deterministic."""

from __future__ import annotations

import pytest
from app.rag.models import Chunk, ChunkKind, Hit
from app.rag.rerank import PhraseReranker


def hit(rank: int, text: str, score: float) -> Hit:
    chunk = Chunk(
        chunk_id=f"c{rank}", document_id="d", pdf_page_index=rank, page_end=rank, printed_page=None,
        section="X", chapter="X", kind=ChunkKind.TEXT, text=text, token_count=len(text.split()),
    )  # fmt: skip
    return Hit(chunk=chunk, score=score, vector_score=score, bm25_score=score, rank=rank)


@pytest.mark.unit
def test_exact_phrase_beats_scattered_terms() -> None:
    hits = [
        hit(1, "profit is shown after the tax line for the year", 0.50),
        hit(2, "Profit after tax 41.20 for FY26", 0.48),
    ]
    out = PhraseReranker().rerank("profit after tax", hits)
    assert [h.chunk.chunk_id for h in out] == ["c2", "c1"]


@pytest.mark.unit
def test_reorders_only_it_never_adds_or_drops() -> None:
    hits = [hit(i, f"text {i} revenue", 0.5 - i / 100) for i in range(1, 6)]
    out = PhraseReranker().rerank("revenue from operations", hits)
    assert sorted(h.chunk.chunk_id for h in out) == sorted(h.chunk.chunk_id for h in hits)


@pytest.mark.unit
def test_ties_keep_the_original_order_and_empty_input_is_fine() -> None:
    hits = [hit(1, "alpha beta", 0.4), hit(2, "alpha beta", 0.4)]
    assert [h.chunk.chunk_id for h in PhraseReranker().rerank("gamma", hits)] == [
        "c1",
        "c2",
    ]
    assert PhraseReranker().rerank("anything", []) == []
    assert [h.chunk.chunk_id for h in PhraseReranker().rerank("", hits)] == ["c1", "c2"]
