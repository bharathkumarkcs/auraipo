"""Number-recall gate on the extracted financial numbers (Spec AC-RD-5 idea, applied to cells).

Independent check: the printed numbers come from the pdfplumber word boxes of the five benchmark
pages, the captured numbers from Reader A's table rows (cell text as read). The page text splits some
numbers into fragments ("1 19.69" for 119.69), so the comparison is by DIGITS, row by row: the digits of
the numeric words in the value columns of a row's line must equal the digits Reader A kept for that row.
Not counted as numbers: the Note column (left of the value columns) and digits inside a row label.
A numeric word in the value columns that falls on no extracted row is an ORPHAN miss.
Recall = matched digits / printed digits over all table-body lines. Pass mark 99.9% (AC-RD-5).
Run: python eval/extract/number_recall.py   Writes reports/bench/number_recall.json
"""

# ruff: noqa: E501

from __future__ import annotations

import json
import re
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))

from app.reading.plumber_words import PlumberWords  # noqa: E402
from app.reading.table_reader import read_tables  # noqa: E402

PDF = ROOT / "samples" / "tonbo_imaging" / "Tonbo_RHP_2026-10_BSE.pdf"
OUT = ROOT / "reports" / "bench" / "number_recall.json"
PAGES = (91, 92, 93, 94, 333)
PASS_MARK_PERCENT = 99.9
FOOTER_FRACTION = 0.94
NUMBER = re.compile(r"^\(?-?(?:[\d,]*\d(?:\.\d+)?|\.\d+)\)?$")


def _digits(tokens: list[str]) -> Counter[str]:
    return Counter(ch for tok in tokens for ch in tok if ch.isdigit())


def _value_left(edges: list[float]) -> float:
    ordered = sorted(set(round(e, 1) for e in edges))
    gaps = sorted(b - a for a, b in zip(ordered, ordered[1:], strict=False))
    return ordered[0] - (gaps[len(gaps) // 2] if gaps else 60.0)


def run() -> dict[str, object]:
    reader = PlumberWords(str(PDF))
    pages: dict[str, object] = {}
    printed_total = matched_total = rows_total = rows_ok = 0
    all_misses: list[dict[str, object]] = []
    for page in PAGES:
        width, height = reader.page_size(page)
        words = reader.words(page)
        tables = read_tables(
            words, page_index=page, page_width=width, page_height=height
        )
        rows = sorted((r for t in tables for r in t.rows), key=lambda r: r.top)
        left = _value_left([c.edge for t in tables for c in t.columns])
        first_top, floor = rows[0].top - 1, height * FOOTER_FRACTION
        cells = [
            w
            for w in words
            if NUMBER.match(w.text) and w.x1 >= left and first_top <= w.top < floor
        ]
        per_row: dict[int, list[object]] = {i: [] for i in range(len(rows))}
        misses: list[dict[str, object]] = []
        for w in cells:
            idx = next(
                (
                    i
                    for i, r in enumerate(rows)
                    if r.top - 2 <= w.center_y <= r.bottom + 2
                ),
                None,
            )
            if idx is None:
                misses.append(
                    {"kind": "ORPHAN", "token": w.text, "top": round(float(w.top), 1)}
                )
            else:
                per_row[idx].append(w)
        printed = matched = ok = 0
        for i, row in enumerate(rows):
            got = _digits(list(row.raw))
            want = _digits([w.text for w in sorted(per_row[i], key=lambda x: x.x0)])  # type: ignore[attr-defined]
            printed += sum(want.values())
            matched += sum((want & got).values())
            if want == got:
                ok += 1
            else:
                misses.append({"kind": "ROW_DIGITS_DIFFER", "label": row.label[:50], "printed": "".join(sorted(want.elements())), "captured": "".join(sorted(got.elements())), "raw": list(row.raw)})  # fmt: skip
        pages[str(page)] = {
            "rows": len(rows), "rows_all_digits_match": ok, "printed_digits": printed + len(misses and [m for m in misses if m["kind"] == "ORPHAN"]),
            "matched_digits": matched, "misses": misses,
        }  # fmt: skip
        printed_total += printed + sum(1 for m in misses if m["kind"] == "ORPHAN")
        matched_total += matched
        rows_total += len(rows)
        rows_ok += ok
        all_misses += [{"page": page, **m} for m in misses]
    recall = 100 * matched_total / printed_total if printed_total else 0.0
    return {
        "method": "digit multiset per row, value columns only (Note column and label digits excluded)",
        "pages": pages, "rows": rows_total, "rows_all_digits_match": rows_ok,
        "printed_digits": printed_total, "matched_digits": matched_total,
        "recall_percent": f"{recall:.2f}", "pass_mark_percent": PASS_MARK_PERCENT,
        "gate": "PASS" if recall >= PASS_MARK_PERCENT else "FAIL", "misses": all_misses,
    }  # fmt: skip


if __name__ == "__main__":
    result = run()
    OUT.write_text(json.dumps(result, indent=1, ensure_ascii=False), encoding="utf-8")
    print(
        result["recall_percent"],
        result["gate"],
        result["matched_digits"],
        "/",
        result["printed_digits"],
        "rows ok",
        result["rows_all_digits_match"],
        "/",
        result["rows"],
    )
    for m in result["misses"]:  # type: ignore[attr-defined]
        print(m)
