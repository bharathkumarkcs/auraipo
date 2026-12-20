"""Field planner (Playbook 5.3): search the acceptable sections first, widen only if nothing found.

"Found" means at least one hit contains the field name or one of its synonyms as a phrase, so a
model sees a small relevant window rather than the whole document.
"""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from enum import StrEnum

from pydantic import BaseModel, ConfigDict

from app.rag.fields import FieldDef
from app.rag.index import HybridIndex, Reranker
from app.rag.models import Chunk, ChunkKind, Hit


class Stage(StrEnum):
    SECTIONS = "sections"
    WIDENED = "widened"
    NOT_FOUND = "not_found"


class PlanResult(BaseModel):
    model_config = ConfigDict(frozen=True)

    field_key: str
    stage: Stage
    hits: tuple[Hit, ...]
    query: str
    sections_tried: frozenset[str]

    @property
    def widened(self) -> bool:
        return self.stage is not Stage.SECTIONS


def _squash(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", text.lower()).strip()


def mentions(chunk: Chunk, phrases: Sequence[str]) -> bool:
    haystack = f" {_squash(chunk.text)} "
    return any(f" {_squash(p)} " in haystack for p in phrases if _squash(p))


class FieldPlanner:
    def __init__(
        self,
        index: HybridIndex,
        fields: Sequence[FieldDef],
        reranker: Reranker | None = None,
    ):
        self._index = index
        self._fields: Mapping[str, FieldDef] = {f.key: f for f in fields}
        self._reranker = reranker

    def field(self, key: str) -> FieldDef:
        try:
            return self._fields[key]
        except KeyError as exc:
            raise KeyError(f"unknown field {key}") from exc

    def retrieve(self, field_key: str, document_id: str | None = None) -> PlanResult:
        field = self.field(field_key)
        query = " ; ".join(field.phrases())
        phrases = field.phrases()
        tried = field.acceptable_sections
        if tried:
            if field.is_numeric:
                sec_tables = self._index.search(
                    query,
                    sections=tried,
                    document_id=document_id,
                    reranker=self._reranker,
                    accept=lambda c: c.kind is ChunkKind.TABLE,
                )
                if any(mentions(h.chunk, phrases) for h in sec_tables):
                    return PlanResult(
                        field_key=field_key,
                        stage=Stage.SECTIONS,
                        hits=tuple(sec_tables),
                        query=query,
                        sections_tried=tried,
                    )
                wide_tables = self._index.search(
                    query,
                    sections=None,
                    document_id=document_id,
                    reranker=self._reranker,
                    accept=lambda c: c.kind is ChunkKind.TABLE,
                )
                if any(mentions(h.chunk, phrases) for h in wide_tables):
                    return PlanResult(
                        field_key=field_key,
                        stage=Stage.WIDENED,
                        hits=tuple(wide_tables),
                        query=query,
                        sections_tried=tried,
                    )
            hits = self._search(query, tried, document_id)
            if any(mentions(h.chunk, phrases) for h in hits):
                return PlanResult(
                    field_key=field_key,
                    stage=Stage.SECTIONS,
                    hits=tuple(hits),
                    query=query,
                    sections_tried=tried,
                )
        wide = self._search(query, None, document_id)
        stage = Stage.WIDENED if any(mentions(h.chunk, phrases) for h in wide) else Stage.NOT_FOUND
        return PlanResult(
            field_key=field_key,
            stage=stage,
            hits=tuple(wide),
            query=query,
            sections_tried=tried,
        )

    def _search(
        self, query: str, sections: frozenset[str] | None, document_id: str | None
    ) -> list[Hit]:
        return self._index.search(
            query, sections=sections, document_id=document_id, reranker=self._reranker
        )
