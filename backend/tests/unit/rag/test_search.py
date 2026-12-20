# ruff: noqa: E501
"""P8.9 embedder, BM25, hybrid index, planner, exemplars."""

from __future__ import annotations

import sys
import types
from collections.abc import Sequence
from pathlib import Path
from typing import Any

import pytest
from app.rag.bm25 import BM25
from app.rag.embedder import (
    E5Embedder,
    EmbedderUnavailableError,
    HashingEmbedder,
    cosine,
)
from app.rag.exemplars import Exemplar, ExemplarStore, Verifier
from app.rag.fields import FieldDef, load_field_defs, parse_annex_a
from app.rag.index import HybridIndex, SearchConfig
from app.rag.models import Chunk, ChunkKind, Hit
from app.rag.planner import FieldPlanner, Stage


def chunk(
    cid: str,
    text: str,
    section: str = "RESTATED_FINANCIALS",
    doc: str = "d1",
    page: int = 1,
) -> Chunk:
    return Chunk(
        chunk_id=cid,
        document_id=doc,
        pdf_page_index=page,
        page_end=page,
        printed_page=None,
        section=section,
        chapter="",
        kind=ChunkKind.TEXT,
        text=text,
        token_count=len(text.split()),
    )


CORPUS = [
    chunk("rev", "Revenue from operations 362.65 298.10 total income", page=10),
    chunk(
        "risk",
        "We depend on a single supplier for raw material and face price volatility",
        "RISK_FACTORS",
        page=20,
    ),
    chunk(
        "lit",
        "Outstanding litigation: tax proceedings pending before the Income Tax Appellate Tribunal",
        "LITIGATION",
        page=30,
    ),
    chunk(
        "hist",
        "The company was incorporated in 1995 in Maharashtra",
        "HISTORY",
        page=40,
    ),
]


@pytest.mark.unit
def test_hashing_embedder_is_deterministic_unit_length_and_similar_text_is_closer() -> None:
    emb = HashingEmbedder()
    a, b, c = emb.embed_passages(
        ["revenue from operations", "revenue from operations", "tribunal litigation"]
    )

    assert a == b == HashingEmbedder().embed_passages(["revenue from operations"])[0]
    assert abs(cosine(a, a) - 1.0) < 1e-9
    assert cosine(a, emb.embed_query("total revenue from operations")) > cosine(
        c, emb.embed_query("total revenue from operations")
    )


@pytest.mark.unit
def test_e5_adapter_is_optional_and_fails_clearly_when_not_installed(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setitem(sys.modules, "sentence_transformers", None)  # forces ImportError

    with pytest.raises(EmbedderUnavailableError):
        E5Embedder()


@pytest.mark.unit
def test_e5_adapter_adds_query_and_passage_prefixes(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    seen: list[list[str]] = []

    class Model:
        def __init__(self, _name: str) -> None: ...
        def encode(self, texts: Any, normalize_embeddings: bool = True) -> list[list[float]]:
            seen.append(list(texts))
            return [[1.0, 0.0] for _ in texts]

    monkeypatch.setitem(
        sys.modules,
        "sentence_transformers",
        types.SimpleNamespace(SentenceTransformer=Model),
    )
    emb = E5Embedder()

    emb.embed_passages(["a"])
    emb.embed_query("b")

    assert seen == [["passage: a"], ["query: b"]]


@pytest.mark.unit
def test_bm25_ranks_rare_matching_terms_higher() -> None:
    bm = BM25()
    bm.fit([c.text for c in CORPUS])

    scores = [bm.score("litigation tribunal", i) for i in range(len(CORPUS))]

    assert scores.index(max(scores)) == 2 and scores[0] == 0.0


@pytest.mark.unit
def test_hybrid_search_returns_top_six_of_twenty_with_default_weights() -> None:
    index = HybridIndex(HashingEmbedder())
    index.add(
        [chunk(f"c{i}", f"filler text number {i} about nothing", page=i) for i in range(30)]
        + CORPUS
    )

    hits = index.search("revenue from operations")

    assert index.config.vector_weight == 0.6 and index.config.bm25_weight == 0.4
    assert len(hits) == 6 and hits[0].chunk.chunk_id == "rev"
    assert [h.rank for h in hits] == [1, 2, 3, 4, 5, 6]
    assert hits[0].score == pytest.approx(0.6 * hits[0].vector_score + 0.4 * hits[0].bm25_score)


@pytest.mark.unit
def test_weights_are_configurable() -> None:
    bm25_only = HybridIndex(
        HashingEmbedder(), SearchConfig(vector_weight=0.0, bm25_weight=1.0, top_k=2)
    )
    bm25_only.add(CORPUS)

    hits = bm25_only.search("tribunal")

    assert hits[0].chunk.chunk_id == "lit" and hits[0].score == pytest.approx(hits[0].bm25_score)


@pytest.mark.unit
def test_section_and_document_filters_restrict_the_candidates() -> None:
    index = HybridIndex(HashingEmbedder())
    index.add(CORPUS + [chunk("other", "Revenue from operations 1.00", doc="d2", page=3)])

    in_section = index.search("revenue", sections=frozenset({"RISK_FACTORS"}))
    one_doc = index.search("revenue", document_id="d2")

    assert {h.chunk.section for h in in_section} == {"RISK_FACTORS"}
    assert [h.chunk.chunk_id for h in one_doc] == ["other"]
    assert index.search("x", sections=frozenset({"NOPE"})) == []


@pytest.mark.unit
def test_reranker_can_reorder_the_candidates_and_top_k_is_still_applied() -> None:
    class Reverse:
        def rerank(self, query: str, hits: Sequence[Hit]) -> list[Hit]:
            return list(reversed(hits))

    index = HybridIndex(HashingEmbedder(), SearchConfig(top_k=2))
    index.add(CORPUS)

    plain = index.search("revenue from operations")
    reranked = index.search("revenue from operations", reranker=Reverse())

    assert len(reranked) == 2 and reranked[0].chunk.chunk_id != plain[0].chunk.chunk_id
    assert reranked[0].rank == 1


FIELDS = [
    FieldDef(
        key="fin.revenue",
        name="Revenue from operations",
        acceptable_sections=frozenset({"RESTATED_FINANCIALS"}),
        synonyms=("Total revenue from operations",),
    ),
    FieldDef(
        key="issuer.inc",
        name="Incorporation date",
        acceptable_sections=frozenset({"RESTATED_FINANCIALS"}),
        synonyms=("incorporated in",),
    ),
    FieldDef(
        key="x.none",
        name="Zzz quantum flux",
        acceptable_sections=frozenset({"RISK_FACTORS"}),
    ),
]


@pytest.mark.unit
def test_planner_searches_acceptable_sections_first_and_does_not_widen_when_found() -> None:
    index = HybridIndex(HashingEmbedder())
    index.add(CORPUS)

    result = FieldPlanner(index, FIELDS).retrieve("fin.revenue")

    assert result.stage is Stage.SECTIONS and not result.widened
    assert {h.chunk.section for h in result.hits} == {"RESTATED_FINANCIALS"}


@pytest.mark.unit
def test_planner_widens_only_when_the_sections_hold_nothing() -> None:
    index = HybridIndex(HashingEmbedder())
    index.add(CORPUS)

    result = FieldPlanner(index, FIELDS).retrieve("issuer.inc")  # lives in HISTORY, not financials

    assert result.stage is Stage.WIDENED and result.widened
    assert result.hits[0].chunk.chunk_id == "hist"


@pytest.mark.unit
def test_planner_reports_not_found_instead_of_guessing() -> None:
    index = HybridIndex(HashingEmbedder())
    index.add(CORPUS)

    assert FieldPlanner(index, FIELDS).retrieve("x.none").stage is Stage.NOT_FOUND
    with pytest.raises(KeyError):
        FieldPlanner(index, FIELDS).retrieve("unknown.key")


@pytest.mark.unit
def test_numeric_planner_widens_to_tables_instead_of_trapping_on_section_prose() -> None:
    index = HybridIndex(HashingEmbedder())
    prose_in_sec = Chunk(
        chunk_id="sec_prose",
        document_id="d1",
        pdf_page_index=20,
        page_end=20,
        printed_page=None,
        section="RESTATED_FINANCIALS",
        chapter="Financials",
        kind=ChunkKind.TEXT,
        text="Footnote: Total income accounting policy described here.",
        token_count=8,
    )
    table_outside = Chunk(
        chunk_id="sum_table",
        document_id="d1",
        pdf_page_index=3,
        page_end=3,
        printed_page=None,
        section="SUMMARY",
        chapter="Summary",
        kind=ChunkKind.TABLE,
        text="Particulars | FY26\nTotal income | 500.00",
        token_count=7,
    )
    index.add([prose_in_sec, table_outside])
    total_income = FieldDef(
        key="fin.total_income",
        name="Total income",
        data_type="M",
        acceptable_sections=frozenset({"RESTATED_FINANCIALS"}),
    )

    result = FieldPlanner(index, [total_income]).retrieve("fin.total_income", document_id="d1")

    assert result.stage is Stage.WIDENED
    assert result.hits[0].chunk.chunk_id == "sum_table"


def exemplar(
    eid: str,
    deal: str,
    group: str = "financials",
    text: str = "Revenue from operations",
) -> Exemplar:
    return Exemplar(
        exemplar_id=eid,
        field_group=group,
        deal_id=deal,
        context_excerpt=text,
        expected_json="{}",
        verified_by=Verifier.HUMAN,
    )


@pytest.mark.unit
def test_exemplars_never_come_from_the_deal_being_processed() -> None:
    store = ExemplarStore(HashingEmbedder())
    store.add(
        exemplar("a", "deal-1", text="Revenue from operations 362.65 crore")
    )  # best match, same deal
    store.add(exemplar("b", "deal-2", text="Revenue from operations 100.00 crore"))
    store.add(exemplar("c", "deal-3", group="offer", text="Revenue from operations"))

    found = store.lookup("financials", "Revenue from operations", current_deal_id="deal-1")

    assert [e.exemplar_id for e in found] == ["b"]  # not "a" (same deal), not "c" (other group)


@pytest.mark.unit
def test_exemplar_lookup_requires_a_deal_id_and_caps_at_five() -> None:
    store = ExemplarStore(HashingEmbedder())
    for i in range(8):
        store.add(exemplar(f"e{i}", f"deal-{i}"))

    assert len(store.lookup("financials", "Revenue", current_deal_id="me", k=10)) == 5
    with pytest.raises(ValueError):
        store.lookup("financials", "Revenue", current_deal_id="")
    with pytest.raises(ValueError):
        store.add(exemplar("e0", "deal-x"))  # duplicate id


@pytest.mark.unit
def test_yaml_dictionary_and_annex_a_tables_load_the_same_shape(tmp_path: Path) -> None:
    yml = tmp_path / "field_dictionary.yaml"
    yml.write_text(
        "- key: financials.revenue_from_operations\n  name: Revenue from operations\n"
        "  group: Restated financials\n  acceptable_sections: [RESTATED_FINANCIALS, SUMMARY_FINANCIAL_INFO]\n"
        '  synonyms: ["Total revenue from operations"]\n',
        encoding="utf-8",
    )
    annex = (
        "## Annex A. Field dictionary\n\n### A.4 Restated financials\n\n"
        "| Key | Type | Crit | Section | Synonyms |\n| --- | --- | --- | --- | --- |\n"
        '| fin.revenue_from_operations | M | C | Restated Financial Information | "Revenue from operations" |\n'
        "\n## Annex B. next\n"
    )

    from_yaml = load_field_defs(yml)[0]
    from_annex = parse_annex_a(annex)[0]

    assert from_yaml.acceptable_sections == {
        "RESTATED_FINANCIALS",
        "SUMMARY_FINANCIAL_INFO",
    }
    assert from_annex.acceptable_sections == {"RESTATED_FINANCIALS"}
    assert from_annex.phrases() == ("Revenue from operations",)


@pytest.mark.unit
def test_field_cases_recognise_merged_cells_and_serial_columns() -> None:
    from app.rag.evaluation import build_field_cases
    from app.rag.models import DocumentInput, PageInput, TableInput

    doc = DocumentInput(
        document_id="syn",
        pages=[
            PageInput(
                pdf_page_index=10,
                tables=[
                    TableInput(
                        table_id="t10",
                        rows=[
                            ["Total Assets", "7 ,987.96", None, None, "5 ,721.99"],
                            [
                                "Restated profit before tax [III] (I-II)",
                                "1 ,166.22",
                                None,
                                "1 ,172.84",
                            ],
                            [
                                "2",
                                None,
                                None,
                                "EBITDA(2)",
                                "in INR million",
                                "1,321.35",
                            ],
                        ],
                    )
                ],
            )
        ],
    )
    fdefs = [
        FieldDef(key="fin.total_assets", name="Total assets"),
        FieldDef(key="fin.pbt", name="Profit before tax"),
        FieldDef(key="fin.ebitda_disclosed", name="EBITDA"),
    ]
    cases = {c.text: c.gold_pages for c in build_field_cases(doc, fdefs)}
    assert cases["fin.total_assets"] == frozenset({10})
    assert cases["fin.pbt"] == frozenset({10})
    assert cases["fin.ebitda_disclosed"] == frozenset({10})


@pytest.mark.unit
def test_reranker_prefers_exact_numeric_kpi_row_over_prose() -> None:
    from app.rag.rerank import PhraseReranker

    def_chunk = Chunk(
        chunk_id="defs",
        document_id="d",
        pdf_page_index=2,
        page_end=2,
        printed_page=None,
        section="DEFINITIONS",
        chapter="Definitions",
        kind=ChunkKind.TABLE,
        text="EBITDA definition | EBITDA is defined as restated profit plus finance costs and taxes.",
        token_count=15,
    )
    kpi_chunk = Chunk(
        chunk_id="kpi",
        document_id="d",
        pdf_page_index=18,
        page_end=18,
        printed_page=None,
        section="BASIS_FOR_PRICE",
        chapter="Basis",
        kind=ChunkKind.TABLE,
        text="Particulars | Unit | FY26 | FY25\nEBITDA | in INR million | 1,321.35 | 1,256.73",
        token_count=15,
    )
    hits = [
        Hit(chunk=def_chunk, score=0.50, vector_score=0.50, bm25_score=0.50, rank=1),
        Hit(chunk=kpi_chunk, score=0.45, vector_score=0.45, bm25_score=0.45, rank=2),
    ]
    reranked = PhraseReranker().rerank("EBITDA", hits)
    assert reranked[0].chunk.chunk_id == "kpi"
