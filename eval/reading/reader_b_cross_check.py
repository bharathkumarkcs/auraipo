"""Real run of the Reader B cross-check (app.reading.cross_check): Tonbo RHP pages 93 and 333 only.

Docling runs on a two-page copy, never on the whole document. Field keys come from the label rules
(statement detected from Reader A's table on the page).
Writes reports/bench/reader_b_cross_check.json.
Run from the repository root: python eval/reading/reader_b_cross_check.py
"""

from __future__ import annotations

import json
import os
import sys
import tempfile
import time
from collections import Counter
from dataclasses import asdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
os.environ.setdefault("HF_HOME", str(ROOT.parent / "dev-cache" / "hf"))
sys.path.insert(0, str(ROOT / "backend"))

from app.extract.financials import detect_statement, map_label  # noqa: E402
from app.extract.statements import Statement  # noqa: E402
from app.reading.cross_check import cross_check, docling_reader  # noqa: E402
from app.reading.plumber_words import PlumberWords  # noqa: E402
from app.reading.table_reader import read_tables  # noqa: E402
from app.reading.types import Row  # noqa: E402

PDF = ROOT / "samples" / "tonbo_imaging" / "Tonbo_RHP_2026-10_BSE.pdf"
OUT = ROOT / "reports" / "bench" / "reader_b_cross_check.json"
WORK = Path(os.environ.get("TEMP") or tempfile.gettempdir())
PAGES = (93, 333)  # 0-based PDF page indexes, as in eval/reading/reader_b.py


def main() -> None:
    reader_a = PlumberWords(str(PDF))
    rows_a: dict[int, list[Row]] = {}
    statements: dict[int, Statement | None] = {}
    for page in PAGES:
        width, height = reader_a.page_size(page)
        tables = read_tables(
            reader_a.words(page), page_index=page, page_width=width, page_height=height
        )
        rows_a[page] = [r for t in tables for r in t.rows]
        statements[page] = next((s for t in tables if (s := detect_statement(t))), None)

    def key_of(page: int, label: str) -> str | None:
        statement = statements.get(page)
        return map_label(label, statement) if statement else None

    started = time.perf_counter()
    items = cross_check(PAGES, rows_a, docling_reader(PDF, WORK), key_of=key_of)
    seconds = round(time.perf_counter() - started, 1)
    report = {
        "file": PDF.name,
        "pages": list(PAGES),
        "statement_by_page": {
            str(p): (s.value if s else None) for p, s in statements.items()
        },
        "reader_a_rows": {str(p): len(r) for p, r in rows_a.items()},
        "seconds_incl_model_load": seconds,
        "counts": {
            f"{p}:{k}": n
            for (p, k), n in sorted(
                Counter((d.page, d.kind.value) for d in items).items()
            )
        },
        "disagreements": [{**asdict(d), "kind": d.kind.value} for d in items],
    }
    OUT.write_text(json.dumps(report, indent=1, ensure_ascii=False), encoding="utf-8")
    print(
        json.dumps({k: v for k, v in report.items() if k != "disagreements"}, indent=1)
    )


if __name__ == "__main__":
    main()
