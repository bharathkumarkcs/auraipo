"""Retrieval evaluation: recall@k and MRR against page-level gold (Playbook 5.5).

Gold is "the right page": a hit counts when its chunk covers a gold page. Query cases come from
the corrected evaluation dataset (expected ids mapped to pages). Field cases are SYNTHETIC: gold
pages are the pages where a table row is labelled with the field's own name or a synonym and holds
a number. They are optimistic (the label text is also the query) and are reported as such.
"""

from __future__ import annotations

import json
import re
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ConfigDict

from app.rag.chunker import _NUMERIC_CELL
from app.rag.fields import FieldDef
from app.rag.index import HybridIndex, Reranker
from app.rag.models import Chunk, DocumentInput, Hit
from app.rag.planner import FieldPlanner

K = 6
MAX_GOLD_PAGES = 40
_EXPECTED_ID = re.compile(r"_p(\d+)_[ct]\d+$")


class EvalCase(BaseModel):
    model_config = ConfigDict(frozen=True)

    case_id: str
    kind: str  # "query" or "field"
    text: str  # query text, or field key
    document_id: str
    gold_pages: frozenset[int]


class CaseResult(BaseModel):
    model_config = ConfigDict(frozen=True)

    case_id: str
    reciprocal_rank: float
    hit_at_k: bool


class Summary(BaseModel):
    model_config = ConfigDict(frozen=True)

    cases: int
    recall_at_6: float
    mrr: float
    misses: tuple[str, ...]


def pages_from_expected_ids(ids: Sequence[str]) -> frozenset[int]:
    """`drhp_p404_c4` and `moe_p444_t1` both mean pdf page 404 / 444."""
    pages = {int(m.group(1)) for i in ids if (m := _EXPECTED_ID.search(i))}
    return frozenset(pages)


def load_query_cases(dataset: Path, document_id: str) -> list[EvalCase]:
    raw: list[dict[str, Any]] = json.loads(dataset.read_text(encoding="utf-8"))
    return [
        EvalCase(
            case_id=r["id"],
            kind="query",
            text=r["query"],
            document_id=document_id,
            gold_pages=pages_from_expected_ids(r["expected_ids"]),
        )
        for r in raw
    ]


def _squash(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", text.lower()).strip()


_NOTE_REF = re.compile(r"\(?\s*notes?\b[^)]*\)?", re.IGNORECASE)
_ENUMERATOR = re.compile(r"^(?:\(?[ivx]{1,4}\)?|[a-z]|\d{1,2})[.)]\s+", re.IGNORECASE)
_TRAILING_PAREN = re.compile(r"(?:\s*(?:\([^)]*\)|\[[^\]]*\]))+\s*$")
_INLINE_PAREN_NUM = re.compile(r"\(\d+\)")
_TRAILING_MARK = re.compile(r"(?<=[a-z])\d{1,2}$")
_SERIAL_CELL = re.compile(r"^\d{1,3}\.?$")


def _is_numeric_cell(cell: str) -> bool:
    return bool(_NUMERIC_CELL.match(re.sub(r"\s+", "", cell)))


def label_key(label: str) -> str:
    """Normalise row label without enumerators, notes, trailing bracket markers or footnotes."""
    text = _NOTE_REF.sub("", label.strip())
    text = _INLINE_PAREN_NUM.sub("", text)
    text = _ENUMERATOR.sub("", text)
    text = _TRAILING_PAREN.sub("", text)
    return _squash(_TRAILING_MARK.sub("", text))


def build_field_cases(
    doc: DocumentInput,
    fields: Sequence[FieldDef],
    page_sections: Mapping[int, frozenset[str]] | None = None,
) -> list[EvalCase]:
    """Synthetic field-to-page cases from labelled numeric table rows of the document itself.

    With `page_sections`, gold keeps only pages inside the field's acceptable sections (the places
    the dictionary says the value is expected); fields left with no gold page are dropped.
    """
    pages_by_label: dict[str, set[int]] = {}
    for page in doc.pages:
        for table in page.tables:
            for row in table.rows:
                cells = [(c or "").strip() for c in row]
                label = next(
                    (
                        c
                        for c in cells
                        if c and not _SERIAL_CELL.match(c) and not _is_numeric_cell(c)
                    ),
                    "",
                )
                if label and any(_is_numeric_cell(c) for c in cells if c and c != label):
                    lk = label_key(label)
                    pages_by_label.setdefault(lk, set()).add(page.pdf_page_index)
                    if lk.startswith("restated "):
                        pages_by_label.setdefault(lk.removeprefix("restated "), set()).add(
                            page.pdf_page_index
                        )
    cases: list[EvalCase] = []
    for field in fields:
        gold: set[int] = set()
        for phrase in field.phrases():
            gold |= pages_by_label.get(label_key(phrase), set())
        if page_sections is not None and field.acceptable_sections:
            gold = {
                p for p in gold if page_sections.get(p, frozenset()) & field.acceptable_sections
            }
        if 0 < len(gold) <= MAX_GOLD_PAGES:
            cases.append(
                EvalCase(
                    case_id=f"{doc.document_id}:{field.key}",
                    kind="field",
                    text=field.key,
                    document_id=doc.document_id,
                    gold_pages=frozenset(gold),
                )
            )
    return cases


def score(hits: Sequence[Hit], gold: frozenset[int], k: int = K) -> CaseResult:
    rank = next((h.rank for h in hits if any(h.chunk.covers_page(p) for p in gold)), None)
    return CaseResult(
        case_id="",
        reciprocal_rank=(1.0 / rank) if rank else 0.0,
        hit_at_k=rank is not None and rank <= k,
    )


def summarise(results: Sequence[CaseResult]) -> Summary:
    n = len(results)
    return Summary(
        cases=n,
        recall_at_6=(sum(r.hit_at_k for r in results) / n) if n else 0.0,
        mrr=(sum(r.reciprocal_rank for r in results) / n) if n else 0.0,
        misses=tuple(r.case_id for r in results if not r.hit_at_k),
    )


def run_cases(cases: Sequence[EvalCase], search: Callable[[EvalCase], list[Hit]]) -> Summary:
    results = [
        score(search(c), c.gold_pages).model_copy(update={"case_id": c.case_id}) for c in cases
    ]
    return summarise(results)


def evaluate_queries(
    index: HybridIndex, cases: Sequence[EvalCase], reranker: Reranker | None = None
) -> Summary:
    return run_cases(
        cases,
        lambda c: index.search(c.text, document_id=c.document_id, reranker=reranker),
    )


def evaluate_fields(planner: FieldPlanner, cases: Sequence[EvalCase]) -> Summary:
    return run_cases(cases, lambda c: list(planner.retrieve(c.text, c.document_id).hits))


def page_section_map(chunks: Sequence[Chunk]) -> dict[int, frozenset[str]]:
    """Sections present on each page, from the chunks."""
    found: dict[int, set[str]] = {}
    for chunk in chunks:
        for page in range(chunk.pdf_page_index, chunk.page_end + 1):
            found.setdefault(page, set()).add(chunk.section)
    return {page: frozenset(sections) for page, sections in found.items()}
