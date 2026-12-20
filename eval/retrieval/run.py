# ruff: noqa: E501
"""Retrieval evaluation: `python eval/retrieval/run.py` writes reports/bench/retrieval.json.

Measures recall@6 and MRR@6 for the hybrid index (hashing embedder by default) on:
  * the 16 corrected evaluation questions over the Maharashtra DRHP (gold = expected pages), and
  * synthetic field-to-page cases on three real offer documents, with gold from all labelled
    pages and, separately, only from pages inside the field's acceptable sections.
Target recall@6 >= 0.95 on the field cases; the report states honestly whether it is met.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))

from app.rag.adapters import load_processed_document  # noqa: E402
from app.rag.chunker import chunk_document  # noqa: E402
from app.rag.embedder import Embedder, HashingEmbedder  # noqa: E402
from app.rag.evaluation import (  # noqa: E402
    build_field_cases,
    evaluate_fields,
    evaluate_queries,
    load_query_cases,
    page_section_map,
)
from app.rag.fields import parse_annex_a  # noqa: E402
from app.rag.index import HybridIndex, Reranker, SearchConfig  # noqa: E402
from app.rag.planner import FieldPlanner  # noqa: E402
from app.rag.rerank import PhraseReranker  # noqa: E402

PROCESSED = ROOT / "datasets" / "offer_documents_processed"
EVAL_SET = (
    ROOT
    / "datasets"
    / "offer_documents_eval_sets"
    / "corrected_evaluation_dataset.json"
)
SPEC = ROOT / "docs" / "specification" / "AURA_IPO_Requirements_Specification.md"
DOCS = {
    "hdb-rhp": "hdb_financial_services_rhp",
    "hdb-drhp": "hdb_financial_services_drhp",
    "moe-drhp": "maharashtra_oil_extractions",
}
TARGET = 0.95


def run(
    embedder: Embedder | None = None,
    reranker: Reranker | None = None,
    config: SearchConfig | None = None,
    *,
    rerank_queries: bool = False,
) -> dict[str, object]:
    emb = embedder or HashingEmbedder()
    fields = parse_annex_a(SPEC.read_text(encoding="utf-8"))
    config = config or SearchConfig()
    report: dict[str, object] = {
        "embedder": type(emb).__name__,
        "reranker": type(reranker).__name__ if reranker else None,
        "weights": {"vector": config.vector_weight, "bm25": config.bm25_weight},
        "candidates": config.candidates,
        "top_k": config.top_k,
        "field_dictionary": f"Annex A tables of the specification ({len(fields)} fields parsed)",
        "target_recall_at_6": TARGET,
        "documents": {},
    }
    docs: dict[str, object] = {}
    for doc_id, folder in DOCS.items():
        doc = load_processed_document(PROCESSED / folder, doc_id)
        chunks = chunk_document(doc)
        index = HybridIndex(emb, config)
        index.add(chunks)
        planner = FieldPlanner(index, fields, reranker)
        entry: dict[str, object] = {"pages": len(doc.pages), "chunks": len(chunks)}
        all_cases = build_field_cases(doc, fields)
        sec_cases = build_field_cases(doc, fields, page_section_map(chunks))
        entry["field_cases_all_pages"] = evaluate_fields(
            planner, all_cases
        ).model_dump()
        entry["field_cases_in_acceptable_sections"] = evaluate_fields(
            planner, sec_cases
        ).model_dump()
        # The synthetic gold comes from numeric table rows, so it is only meaningful for numeric
        # fields; a text field (an office, an industry) can match an unrelated numeric row.
        numeric_cases = build_field_cases(doc, [f for f in fields if f.is_numeric])
        entry["field_cases_numeric_fields_only"] = evaluate_fields(
            planner, numeric_cases
        ).model_dump()
        if doc_id == "moe-drhp":
            entry["eval_questions"] = evaluate_queries(
                index,
                load_query_cases(EVAL_SET, doc_id),
                reranker if rerank_queries else None,
            ).model_dump()
        docs[doc_id] = entry
    report["documents"] = docs
    for variant in (
        "field_cases_all_pages",
        "field_cases_in_acceptable_sections",
        "field_cases_numeric_fields_only",
    ):
        rows = [d[variant] for d in docs.values()]  # type: ignore[index]
        total = sum(r["cases"] for r in rows)
        weighted = (
            sum(r["recall_at_6"] * r["cases"] for r in rows) / total if total else 0.0
        )
        report[f"overall_{variant}"] = {
            "cases": total,
            "recall_at_6": round(weighted, 4),
            "meets_target": weighted >= TARGET,
        }
    report["note"] = (
        "Field gold is synthetic and automatic: pages where a table row carries the field's own label "
        "and a number. It is incomplete (label variants are missed) and partly noisy, so recall is a "
        "lower bound on the right-page measure; it is not accuracy evidence. Questions use expected "
        "chunk ids mapped to pages."
    )
    return report


def _show(label: str, result: dict[str, object]) -> None:
    print(label)
    print(
        json.dumps(
            {k: v for k, v in result.items() if k.startswith("overall")}, indent=2
        )
    )
    q = result["documents"]["moe-drhp"]["eval_questions"]  # type: ignore[index]
    print(
        "eval questions:",
        q["cases"],
        "recall@6",
        round(q["recall_at_6"], 3),
        "MRR",
        round(q["mrr"], 3),
    )


if __name__ == "__main__":
    out = ROOT / "reports" / "bench"
    out.mkdir(parents=True, exist_ok=True)
    for name, rr, cfg in (
        ("retrieval.json", None, SearchConfig()),
        (
            "retrieval_reranked.json",
            PhraseReranker(),
            SearchConfig(vector_weight=0.3, bm25_weight=0.7, candidates=60),
        ),
    ):
        result = run(reranker=rr, config=cfg)
        (out / name).write_text(json.dumps(result, indent=2), encoding="utf-8")
        _show(name, result)
