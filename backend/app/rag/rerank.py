"""Deterministic generic reranker for the top candidates of the hybrid search (P8.9).

Reorders only; it never adds or removes a hit. Signals, with weights fixed in advance and the same
for every document and question (nothing here knows a field, a company or a question):
- exact phrase: a query phrase (split on ';') printed as a whole phrase in the chunk;
- term coverage: share of the query's distinct terms that occur in the chunk;
- adjacency: share of the query's neighbouring word pairs that occur as a pair in the chunk.
"""

from __future__ import annotations

import re
from collections.abc import Sequence

from app.rag.models import Hit
from app.rag.tokens import query_terms, search_terms

PHRASE_WEIGHT = 0.30
COVERAGE_WEIGHT = 0.20
PAIR_WEIGHT = 0.20
ROW_NUMERIC_WEIGHT = 0.12
MAX_PHRASES = 4
_NUMERIC_CELL = re.compile(r"\|\s*-?\(?\d[\d,\s]*(?:\.\d+)?\)?")


def _squash(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", text.lower()).strip()


def _has_numeric_phrase_row(raw_text: str, phrases: Sequence[str]) -> bool:
    for line in raw_text.splitlines():
        if "|" not in line or not _NUMERIC_CELL.search(line):
            continue
        cells = [_squash(c) for c in line.split("|")]
        if any(cell == p or cell.startswith(f"{p} ") for p in phrases for cell in cells if cell):
            return True
    return False


class PhraseReranker:
    def rerank(self, query: str, hits: Sequence[Hit]) -> list[Hit]:
        terms = list(dict.fromkeys(query_terms(query)))
        phrases = [p for p in (_squash(x) for x in query.split(";")) if p][:MAX_PHRASES]
        scored: list[tuple[float, int, Hit]] = []
        for order, hit in enumerate(hits):
            text = _squash(hit.chunk.text)
            padded = f" {text} "
            words = set(search_terms(text))
            coverage = (sum(t in words for t in terms) / len(terms)) if terms else 0.0
            phrase = sum(f" {p} " in padded for p in phrases) / len(phrases) if phrases else 0.0
            pairs = list(zip(terms, terms[1:], strict=False))
            adjacent = sum(f"{a} {b}" in text for a, b in pairs) / len(pairs) if pairs else 0.0
            has_kpi_row = _has_numeric_phrase_row(hit.chunk.text, phrases)
            row_bonus = ROW_NUMERIC_WEIGHT if has_kpi_row else 0.0
            bonus = (
                PHRASE_WEIGHT * phrase
                + COVERAGE_WEIGHT * coverage
                + PAIR_WEIGHT * adjacent
                + row_bonus
            )
            scored.append((hit.score + bonus, -order, hit))
        scored.sort(key=lambda s: (s[0], s[1]), reverse=True)
        return [h.model_copy(update={"score": s}) for s, _, h in scored]
