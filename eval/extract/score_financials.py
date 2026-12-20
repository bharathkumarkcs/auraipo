"""Score the P3.2 financial extractor on the Tonbo RHP against the DRAFT gold file.

The gold file is an unverified draft. This script reports hit rates; it never claims a final
accuracy. Run: python eval/extract/score_financials.py [gold.csv] [rhp.pdf]
Writes reports/bench/extract.json.
"""

from __future__ import annotations

import csv
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))

from app.extract.financials import extract_financials  # noqa: E402
from app.extract.prediction_export import (  # noqa: E402
    build_financial_predictions,
    write_predictions_file,
)
from app.extract.scoring import GoldRow, gold_period_end, score  # noqa: E402
from app.reading.pdf import PdfFile  # noqa: E402
from app.reading.plumber_words import PlumberWords  # noqa: E402
from app.reading.table_reader import read_tables  # noqa: E402

GOLD = ROOT / "eval" / "gold" / "tonbo_rhp_gold_draft.csv"
PDF = ROOT / "samples" / "tonbo_imaging" / "Tonbo_RHP_2026-10_BSE.pdf"
OUT = ROOT / "reports" / "bench" / "extract.json"
PRED_OUT = ROOT / "reports" / "bench" / "predictions_tonbo.json"
PAGES = (91, 92, 93, 94)
CROSS_CHECK_PAGE = 333
PREFIXES = ("fin.", "bs.", "cf.")
DRAFT_NOTE = (
    "The gold file is an unverified draft (status DRAFT_UNVERIFIED on every row). "
    "These hit rates are against that draft and are not a final accuracy number."
)


def load_gold(path: Path) -> list[GoldRow]:
    rows = []
    with path.open(encoding="utf-8-sig", newline="") as handle:
        for r in csv.DictReader(handle):
            end = gold_period_end(r["period"])
            if (
                r["key"].startswith(PREFIXES)
                and end
                and int(r["pdf_page_index0"]) in PAGES
            ):
                rows.append(
                    GoldRow(r["key"], r["value"], end, int(r["pdf_page_index0"]))
                )
    return rows


def load_raw_gold(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8-sig", newline="") as handle:
        return [
            r
            for r in csv.DictReader(handle)
            if r["key"].startswith(PREFIXES)
            and gold_period_end(r["period"])
            and int(r["pdf_page_index0"]) in PAGES
        ]


def read_pages(pdf: Path, pages: tuple[int, ...]) -> list:
    reader = PlumberWords(str(pdf))
    tables = []
    for page in pages:
        width, height = reader.page_size(page)
        tables += read_tables(
            reader.words(page), page_index=page, page_width=width, page_height=height
        )
    return tables


def cross_check(candidates, page_a: int, page_b: int) -> dict:
    """Same key and period read on two pages (summary P&L and full restated P&L): do they agree?"""
    by_a = {(c.key, c.period_end): c for c in candidates if c.page_index == page_a}
    pairs = [
        (by_a[(c.key, c.period_end)], c)
        for c in candidates
        if c.page_index == page_b and (c.key, c.period_end) in by_a
    ]
    same = [a for a, b in pairs if (a.value, a.is_nil) == (b.value, b.is_nil)]
    differ = [
        f"{a.key} {a.period_end}: p{page_a}={a.value} p{page_b}={b.value}"
        for a, b in pairs
        if (a.value, a.is_nil) != (b.value, b.is_nil)
    ]
    return {
        "pages": [page_a, page_b],
        "compared": len(pairs),
        "equal": len(same),
        "differ": differ,
    }


def main() -> None:
    gold_path = Path(sys.argv[1]) if len(sys.argv) > 1 else GOLD
    pdf = Path(sys.argv[2]) if len(sys.argv) > 2 else PDF
    gold = load_gold(gold_path)
    raw_gold = load_raw_gold(gold_path)
    started = time.perf_counter()
    result = extract_financials(read_pages(pdf, (*PAGES, CROSS_CHECK_PAGE)))
    seconds = time.perf_counter() - started
    scored = score(gold, result.candidates)
    with PdfFile(pdf) as pdf_doc:
        page_texts = pdf_doc.all_text()
    write_predictions_file(
        PRED_OUT,
        build_financial_predictions(raw_gold, result.candidates, page_texts=page_texts),
    )
    report = {
        "gold_status": DRAFT_NOTE,
        "gold_file": str(gold_path),
        "pages": list(PAGES),
        "gold_values": scored.total,
        "hits": scored.hits,
        "hit_rate": f"{scored.hits}/{scored.total}",
        "by_field": {k: f"{h}/{n}" for k, (h, n) in sorted(scored.by_key.items())},
        "by_period": {
            str(k): f"{h}/{n}" for k, (h, n) in sorted(scored.by_period.items(), key=str)
        },
        "misses": [
            {"key": m.key, "period": str(m.period_end), "page": m.page_index, "gold": m.gold,
             "got": m.got, "reason": m.reason}
            for m in scored.misses
        ],
        "cross_check_p93_vs_p333": cross_check(result.candidates, 93, CROSS_CHECK_PAGE),
        "unmapped_labels": sorted({f"p{u.page_index}: {u.label}" for u in result.unmapped}),
        "extract_seconds": round(seconds, 2),
    }  # fmt: skip
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(report, indent=1, ensure_ascii=False), encoding="utf-8")
    print(DRAFT_NOTE)
    print(report["hit_rate"], "misses:", len(report["misses"]))


if __name__ == "__main__":
    main()
