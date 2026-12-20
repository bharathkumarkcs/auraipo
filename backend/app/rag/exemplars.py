"""Exemplar store for few-shot extraction (Annex J.8, Spec 10.4 item 2).

Holds verified extractions from OTHER deals. The deal being processed is a required argument of
`lookup`, so an exemplar from the same deal can never be returned.
"""

from __future__ import annotations

from collections.abc import Sequence
from enum import StrEnum

from pydantic import BaseModel, ConfigDict

from app.rag.embedder import Embedder, cosine
from app.rag.tokens import search_terms

MAX_EXEMPLARS = 5


class Verifier(StrEnum):
    HUMAN = "human"
    VALIDATOR_APPROVED_CLOUD = "validator_approved_cloud"


class Exemplar(BaseModel):
    model_config = ConfigDict(frozen=True)

    exemplar_id: str
    field_group: str
    deal_id: str
    context_excerpt: str
    expected_json: str
    verified_by: Verifier


class ExemplarStore:
    def __init__(self, embedder: Embedder) -> None:
        self._embedder = embedder
        self._items: list[tuple[Exemplar, tuple[float, ...]]] = []

    def __len__(self) -> int:
        return len(self._items)

    def add(self, exemplar: Exemplar) -> None:
        if any(e.exemplar_id == exemplar.exemplar_id for e, _ in self._items):
            raise ValueError(f"duplicate exemplar {exemplar.exemplar_id}")
        vector = self._embedder.embed_passages([exemplar.context_excerpt])[0]
        self._items.append((exemplar, vector))

    def lookup(
        self,
        field_group: str,
        query: str,
        *,
        current_deal_id: str,
        k: int = MAX_EXEMPLARS,
    ) -> list[Exemplar]:
        """Best exemplars of the group from deals other than `current_deal_id`, at most 5."""
        if not current_deal_id:
            raise ValueError("current_deal_id is required: exemplars never come from this deal")
        k = min(k, MAX_EXEMPLARS)
        qvec = self._embedder.embed_query(query)
        terms = set(search_terms(query))
        scored: list[tuple[float, int, Exemplar]] = []
        for order, (item, vector) in enumerate(self._items):
            if item.field_group != field_group or item.deal_id == current_deal_id:
                continue
            overlap = len(terms & set(search_terms(item.context_excerpt))) / (len(terms) or 1)
            scored.append((0.6 * max(0.0, cosine(qvec, vector)) + 0.4 * overlap, -order, item))
        scored.sort(key=lambda s: (s[0], s[1]), reverse=True)
        return [item for _, _, item in scored[:k]]

    def all(self) -> Sequence[Exemplar]:
        return [e for e, _ in self._items]
