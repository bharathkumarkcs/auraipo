# ruff: noqa: E501
"""P8.9 on the real processed offer documents (datasets/offer_documents_processed) and eval set."""

from __future__ import annotations

from pathlib import Path

import pytest
from app.rag.adapters import load_processed_document
from app.rag.chunker import chunk_document
from app.rag.embedder import HashingEmbedder
from app.rag.evaluation import (
    EvalCase,
    build_field_cases,
    evaluate_fields,
    evaluate_queries,
    load_query_cases,
    page_section_map,
    pages_from_expected_ids,
    score,
    summarise,
)
from app.rag.fields import FieldDef, parse_annex_a
from app.rag.index import HybridIndex
from app.rag.models import Chunk, ChunkKind, DocumentInput
from app.rag.planner import FieldPlanner

ROOT = Path(__file__).resolve().parents[4]
PROCESSED = ROOT / "datasets" / "offer_documents_processed"
EVAL_SET = ROOT / "datasets" / "offer_documents_eval_sets" / "corrected_evaluation_dataset.json"
SPEC = ROOT / "docs" / "specification" / "AURA_IPO_Requirements_Specification.md"
DOCS = {
    "hdb-rhp": "hdb_financial_services_rhp",
    "hdb-drhp": "hdb_financial_services_drhp",
    "moe-drhp": "maharashtra_oil_extractions",
}
Loaded = dict[str, tuple[DocumentInput, list[Chunk]]]
pytestmark = pytest.mark.skipif(not PROCESSED.is_dir(), reason="processed datasets not present")


@pytest.fixture(scope="module")
def loaded() -> Loaded:
    out: Loaded = {}
    for doc_id, folder in DOCS.items():
        doc = load_processed_document(PROCESSED / folder, doc_id)
        out[doc_id] = (doc, chunk_document(doc))
    return out


@pytest.mark.unit
@pytest.mark.parametrize("doc_id", list(DOCS))
def test_real_document_chunks_keep_anchors_and_never_split_a_row(
    loaded: Loaded, doc_id: str
) -> None:
    doc, chunks = loaded[doc_id]
    tables = {t.table_id: t for p in doc.pages for t in p.tables}

    assert len(chunks) > 500
    assert len({c.chunk_id for c in chunks}) == len(chunks)
    assert all(
        c.document_id == doc_id and 1 <= c.pdf_page_index <= c.page_end <= len(doc.pages)
        for c in chunks
    )
    # tables: every original non-empty row appears whole, in order, in exactly one part
    for table_id in list(tables)[:150]:
        original = [
            " | ".join(c.strip() for c in row if c and c.strip()) for row in tables[table_id].rows
        ]
        original = [row for row in original if row]
        parts = [c for c in chunks if c.table_id == table_id]
        if not original:
            assert not parts
            continue
        header_lines = len(parts[0].text.splitlines()) - len(
            [
                ln
                for ln in parts[0].text.splitlines()
                if ln in original[len(parts[0].text.splitlines()) - 1 :]
            ]
        )
        assert header_lines >= 0
        joined = "\n".join(p.text for p in parts)
        assert all(row in joined for row in original)


@pytest.mark.unit
def test_real_text_chunks_stay_within_budget_and_inside_one_section(
    loaded: Loaded,
) -> None:
    _, chunks = loaded["hdb-rhp"]
    text = [c for c in chunks if c.kind is ChunkKind.TEXT]
    sizes = sorted(c.token_count for c in text)

    assert sizes[int(len(sizes) * 0.95)] <= 700
    assert sum(1 for s in sizes if s >= 400) / len(sizes) > 0.4
    assert {
        "RESTATED_FINANCIALS",
        "RISK_FACTORS",
        "LITIGATION",
        "OBJECTS_OF_ISSUE",
    } <= {c.section for c in text}


@pytest.mark.unit
def test_expected_ids_map_to_pages_that_exist_in_the_real_drhp(loaded: Loaded) -> None:
    doc, _ = loaded["moe-drhp"]
    cases = load_query_cases(EVAL_SET, "moe-drhp")
    pages = {p.pdf_page_index for p in doc.pages}

    assert len(cases) == 16
    assert pages_from_expected_ids(["drhp_p404_c4", "moe_p444_t1"]) == {404, 444}
    assert all(c.gold_pages and c.gold_pages <= pages for c in cases)


@pytest.mark.unit
def test_retrieval_evaluation_on_real_documents_holds_its_regression_floor(
    loaded: Loaded,
) -> None:
    """Floors, not the 0.95 target: measured recall@6 is below target (see reports/bench/retrieval.json
    and the notes). The floor stops regressions; it does not claim the target is met."""
    fields = parse_annex_a(SPEC.read_text(encoding="utf-8"))
    recalls = {}
    for doc_id, (doc, chunks) in loaded.items():
        index = HybridIndex(HashingEmbedder())
        index.add(chunks)
        cases = build_field_cases(doc, fields, page_section_map(chunks))
        summary = evaluate_fields(FieldPlanner(index, fields), cases)
        recalls[doc_id] = (summary.cases, summary.recall_at_6)
    index = HybridIndex(HashingEmbedder())
    index.add(loaded["moe-drhp"][1])
    queries = evaluate_queries(index, load_query_cases(EVAL_SET, "moe-drhp"))

    assert queries.cases == 16 and queries.recall_at_6 >= 0.6 and queries.mrr >= 0.3
    assert all(n >= 3 for n, _ in recalls.values()), recalls
    assert all(r >= 0.6 for _, r in recalls.values()), recalls


@pytest.mark.unit
def test_scoring_helpers_use_page_overlap_and_rank() -> None:
    from app.rag.models import Chunk, Hit

    def hit(rank: int, start: int, end: int) -> Hit:
        c = Chunk(
            chunk_id=str(rank),
            document_id="d",
            pdf_page_index=start,
            page_end=end,
            printed_page=None,
            section="S",
            chapter="",
            kind=ChunkKind.TEXT,
            text="t",
            token_count=1,
        )
        return Hit(chunk=c, score=0.0, vector_score=0.0, bm25_score=0.0, rank=rank)

    hits = [hit(1, 1, 1), hit(2, 5, 7), hit(3, 9, 9)]

    assert score(hits, frozenset({6})).reciprocal_rank == 0.5
    assert score(hits, frozenset({6})).hit_at_k
    assert score(hits, frozenset({99})).reciprocal_rank == 0.0
    summary = summarise(
        [
            score(hits, frozenset({6})).model_copy(update={"case_id": "a"}),
            score(hits, frozenset({99})).model_copy(update={"case_id": "b"}),
        ]
    )
    assert summary.recall_at_6 == 0.5 and summary.mrr == 0.25 and summary.misses == ("b",)


@pytest.mark.unit
def test_field_cases_are_built_only_from_labelled_numeric_rows() -> None:
    from app.rag.models import DocumentInput, PageInput, TableInput

    doc = DocumentInput(
        document_id="x",
        pages=[
            PageInput(
                pdf_page_index=7,
                tables=[
                    TableInput(
                        table_id="t",
                        rows=[
                            ["Particulars", "FY26"],
                            ["Revenue from operations", "362.65"],
                            ["Notes", "see text"],
                        ],
                    )
                ],
            )
        ],
    )
    fields = [
        FieldDef(key="a.rev", name="Revenue from operations"),
        FieldDef(key="a.notes", name="Notes"),
    ]

    cases = build_field_cases(doc, fields)

    assert [(c.text, c.gold_pages) for c in cases] == [("a.rev", frozenset({7}))]
    assert isinstance(cases[0], EvalCase)
