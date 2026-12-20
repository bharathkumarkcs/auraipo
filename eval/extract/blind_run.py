"""Blind run: the existing extractors, unchanged, on a DRHP with no gold file. No accuracy claim.

Reports per document: pages read, routing counts (Annex D.3), financial-statement pages found,
facts returned (and how many are NOT_DISCLOSED), financial candidates, and any crash with its stage.
Statement pages are chosen by `app.extract.statements.statement_pages` (heading variants + unit
statement + amount lines, or a continuation with a marker row); a page counts as found when
`detect_statement` recognises a table on it. Counts only; no gold, no accuracy claim.
Run: python eval/extract/blind_run.py <pdf> <out.json>
"""

from __future__ import annotations

import json
import sys
import time
import traceback
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))

from app.extract.facts import extract_facts
from app.extract.financials import (
    Statement,
    detect_statement,
    extract_financials,
)
from app.extract.footing import check_footings
from app.extract.statements import statement_pages as choose_statement_pages
from app.reading.pdf import PdfFile
from app.reading.plumber_words import PlumberWords
from app.reading.router import classify_page, metrics_from_text
from app.reading.table_reader import read_tables


def route(pdf: PdfFile, texts: list[str]) -> Counter[str]:
    counts: Counter[str] = Counter()
    for index, text in enumerate(texts):
        metrics = metrics_from_text(text, pdf.image_area_ratio(index))
        blank = pdf.is_blank_image(index) if metrics.chars < 40 else False
        counts[classify_page(metrics, is_blank=blank).value] += 1
    return counts


def run(pdf_path: Path) -> dict[str, object]:
    out: dict[str, object] = {"file": pdf_path.name, "crashes": []}
    crashes: list[dict[str, str]] = out["crashes"]  # type: ignore[assignment]
    started = time.perf_counter()

    def guard(stage: str, fn):  # type: ignore[no-untyped-def]
        try:
            return fn()
        except Exception as exc:  # noqa: BLE001 - a crash is a result here
            crashes.append({"stage": stage, "error": f"{type(exc).__name__}: {exc}"[:300],
                            "trace": traceback.format_exc().splitlines()[-3]})  # fmt: skip
            return None

    with PdfFile(pdf_path) as pdf:
        texts = guard("read text", pdf.all_text) or []
        out["pages_read"] = len(texts)
        out["pdf_page_count"] = len(pdf)
        out["routing"] = dict(guard("routing", lambda: route(pdf, texts)) or {})
        facts = guard("facts", lambda: extract_facts(texts)) or []
        out["facts_returned"] = len(facts)
        out["facts_not_disclosed"] = sum(f.status == "NOT_DISCLOSED" for f in facts)
        out["facts_by_group"] = dict(Counter(f.key.split(".")[0] for f in facts))
        out["fact_keys"] = sorted({f.key.split("[")[0] for f in facts})
        chosen = guard("choose pages", lambda: choose_statement_pages(texts)) or {}
        candidates_pages = sorted(chosen)
        out["statement_pages_chosen"] = {
            str(p): k.value for p, k in sorted(chosen.items())
        }
        reader = PlumberWords(str(pdf_path))
        tables, found = [], {}
        for page in candidates_pages:

            def read(p: int = page):  # type: ignore[no-untyped-def]
                w, h = reader.page_size(p)
                return read_tables(
                    reader.words(p), page_index=p, page_width=w, page_height=h
                )

            got = guard(f"tables page {page}", read) or []
            for table in got:
                kind = detect_statement(table)
                if kind is not Statement.UNKNOWN:
                    found.setdefault(page, set()).add(kind.value)
            tables += got
        out["statement_pages_found"] = {str(p): sorted(k) for p, k in found.items()}
        extraction = guard("financials", lambda: extract_financials(tables))
        if extraction is not None:
            out["financial_candidates"] = len(extraction.candidates)
            out["financial_keys"] = len({c.key for c in extraction.candidates})
            out["financial_unmapped_rows"] = len(extraction.unmapped)
            out["financial_not_nil_values"] = sum(
                c.value is not None for c in extraction.candidates
            )
            out["financial_periods"] = sorted(
                {str(c.period_end) for c in extraction.candidates}
            )
            out["financial_candidates_by_statement"] = dict(
                Counter(c.statement.value for c in extraction.candidates)
            )
            out["financial_candidates_without_period"] = sum(
                c.period_end is None for c in extraction.candidates
            )
            out["financial_keys_by_statement"] = {
                s.value: sorted(
                    {c.key for c in extraction.candidates if c.statement is s}
                )
                for s in (Statement.PNL, Statement.BS, Statement.CF)
            }
            out["table_flags"] = dict(Counter(f.code for t in tables for f in t.flags))
            footing = check_footings(list(extraction.candidates))
            out["footing"] = dict(
                Counter(f"{r.identity}: {r.status.value}" for r in footing)
            )
            out["footing_failures"] = [
                f"p{r.page_index} {r.period_end} {r.identity}: {r.left} vs {r.right}"
                for r in footing
                if r.status.value == "FAIL"
            ]
    out["seconds"] = round(time.perf_counter() - started, 1)
    return out


if __name__ == "__main__":
    result = run(Path(sys.argv[1]))
    Path(sys.argv[2]).write_text(
        json.dumps(result, indent=1, ensure_ascii=False), encoding="utf-8"
    )
    print(
        {
            k: v
            for k, v in result.items()
            if k
            not in (
                "fact_keys",
                "statement_pages_chosen",
                "statement_pages_found",
                "financial_keys_by_statement",
                "footing_failures",
            )
        }
    )
