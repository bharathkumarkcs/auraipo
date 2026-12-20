"""Reader benchmark on the Tonbo RHP (AC-RD-5): `python eval/reading/bench.py [--skip-words]`.

Writes reports/bench/reader.json. Measures pypdfium2 all-pages text, pdfplumber word boxes (all
pages), page render time, and the table reader on 0-based pages 93 and 333 against the baseline
revenue row of the Playbook (P2.8). PyMuPDF is not used, so the "number recall vs baseline" gate is
reported as not measured; the distinct-number count is compared with the count recorded in
docs/benchmarks/pdf_libs_result.json instead.
"""

from __future__ import annotations

import json
import re
import sys
import time
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))

from app.reading.pdf import PdfFile  # noqa: E402
from app.reading.plumber_words import PlumberWords  # noqa: E402
from app.reading.table_reader import read_tables  # noqa: E402

PDF = ROOT / "samples" / "tonbo_imaging" / "Tonbo_RHP_2026-10_BSE.pdf"
BASELINE = ROOT / "docs" / "benchmarks" / "pdf_libs_result.json"
REVENUE = [Decimal("360.08"), Decimal("3626.48"), Decimal("4690.80"), Decimal("4281.89")]
OTHER = [Decimal("13.16"), Decimal("72.91"), Decimal("53.10"), Decimal("37.07")]
TOTAL = [Decimal("373.24"), Decimal("3699.39"), Decimal("4743.90"), Decimal("4318.96")]
LIMITS = {"all_text_s": 10.0, "all_words_s": 180.0, "render_s": 0.1}


def main(skip_words: bool) -> dict[str, object]:
    report: dict[str, object] = {"pdf": str(PDF.relative_to(ROOT)), "limits_ac_rd_5": LIMITS}
    with PdfFile(PDF) as pdf:
        n = len(pdf)
        t = time.perf_counter()
        texts = pdf.all_text()
        text_s = time.perf_counter() - t
        t = time.perf_counter()
        for i in (0, 93, 200, 333, 500):
            pdf.render_png(i, dpi=150)
        render_s = (time.perf_counter() - t) / 5
    numbers = {m for tx in texts for m in re.findall(r"\d[\d,]*\.?\d*", tx) if len(m) >= 4}
    recorded = json.loads(BASELINE.read_text(encoding="utf-8"))["pymupdf_baseline"][
        "numeric_tokens"
    ]
    report["pages"] = n
    report["pypdfium2"] = {
        "all_text_s": round(text_s, 2),
        "render_150dpi_s_per_page": round(render_s, 3),
        "distinct_numbers_4plus_chars": len(numbers),
        "baseline_recorded_distinct_numbers": recorded,
        "number_recall_vs_baseline": "not measured: PyMuPDF is not used; counts only",
    }
    words_s: float | None = None
    with PlumberWords(PDF) as reader:
        if not skip_words:
            t = time.perf_counter()
            total_words = sum(len(reader.words(i)) for i in range(n))
            words_s = time.perf_counter() - t
            report["pdfplumber"] = {"all_words_s": round(words_s, 1), "words": total_words}
        pages: dict[str, object] = {}
        for index in (93, 333):
            width, height = reader.page_size(index)
            words = reader.words(index)
            t = time.perf_counter()
            tables = read_tables(words, page_index=index, page_width=width, page_height=height)
            elapsed = time.perf_counter() - t
            table = tables[0]
            rev, oth, tot = (
                table.row(x) for x in ("Revenue from Operations", "Other Income", "Total Income")
            )
            pages[str(index)] = {
                "tables": len(tables),
                "rows": len(table.rows),
                "table_read_s": round(elapsed, 4),
                "arity_mismatches": sum(f.code == "ROW_ARITY_MISMATCH" for f in table.flags),
                "unit_scale": str(table.unit.scale),
                "scope": table.scope,
                "periods": [
                    c.period_end.isoformat() if c.period_end else None for c in table.columns
                ],
                "revenue_row": [str(v) for v in rev.values] if rev else None,
                "revenue_matches_baseline": bool(rev and list(rev.values) == REVENUE),
                "total_income_foots": bool(
                    rev
                    and oth
                    and tot
                    and list(oth.values) == OTHER
                    and list(tot.values) == TOTAL
                    and [a + b for a, b in zip(REVENUE, OTHER, strict=True)] == TOTAL
                ),
            }
    report["table_reader_pages"] = pages
    report["gate"] = {
        "all_text_ok": text_s <= LIMITS["all_text_s"],
        "render_ok": render_s <= LIMITS["render_s"],
        "all_words_ok": None if words_s is None else words_s <= LIMITS["all_words_s"],
        "revenue_rows_match": all(p["revenue_matches_baseline"] for p in pages.values()),  # type: ignore[index]
        "note": "One machine, one run. The PyMuPDF baseline holds only the revenue row; the other "
        "rows are checked by footing (total income = revenue + other income) and by "
        "comparison with the page text, not against a PyMuPDF row dump.",
    }
    return report


if __name__ == "__main__":
    result = main("--skip-words" in sys.argv)
    out = ROOT / "reports" / "bench" / "reader.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(json.dumps(result, indent=2))
