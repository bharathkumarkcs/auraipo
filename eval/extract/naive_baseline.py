"""A naive baseline reader (float + plain regex) scored on the same answer keys as AURA.

The baseline is deliberately simple, to show what the layout rules, Decimal and the period logic
add. For each financial key it takes the FIRST line in the document that starts with a plain label
and parses the numbers on that line with float(). It is given the answer key's own periods (newest
first) and maps the numbers to them in order: a generous help the real reader never gets. For text
keys it takes the first regex match of a plain cue. A row is correct when the float equals the key
value and the page is one of the key's pages (same rule as score_verified.py, which uses Decimal).

Run from backend/:  PYTHONPATH=. python ../eval/extract/naive_baseline.py --split pool --out ../reports/x.md
Answer key: AI review, not a bank person. This file is eval-only and outside the money path.
"""

from __future__ import annotations

import argparse
import re
import sys
from collections.abc import Sequence
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for extra in (ROOT / "backend", ROOT / "eval" / "extract"):
    if str(extra) not in sys.path:
        sys.path.insert(0, str(extra))

from score_verified import GoldRow, _find_pdf, gold_paths, load_gold  # noqa: E402

LABELS = {
    "fin.revenue_from_operations": r"revenue from operations",
    "fin.pat": r"(?:restated )?profit (?:after tax|for the year)",
    "fin.net_worth": r"net ?worth",
    "fin.cfo": r"net cash (?:generated )?from operating activities",
    "fin.eps_diluted": r"diluted",
    "fin.ebitda_disclosed": r"ebitda",
    "fin.contingent_liabilities": r"contingent liabilities",
    "fin.total_income": r"total income",
}
TEXT_CUES = {
    "issuer.legal_name": r"\b([A-Z][A-Z &.]+ LIMITED)\b",
    "issuer.registrar": r"Registrar to the (?:Offer|Issue)\s*:?\s*([A-Z][^\n]+)",
}
_NUM = re.compile(r"\(?-?\d[\d,]*\.?\d*\)?")


def _floats(line: str) -> list[float]:
    out: list[float] = []
    for token in _NUM.findall(line):
        neg = token.startswith("(") or token.startswith("-")
        body = token.strip("()-").replace(",", "")
        if body and body.replace(".", "", 1).isdigit():
            out.append(-float(body) if neg else float(body))
    return out


def _first_line(pages: Sequence[str], label: str) -> tuple[int, list[float]] | None:
    pattern = re.compile(rf"^\s*{label}\b(.*)$", re.IGNORECASE | re.MULTILINE)
    for index, text in enumerate(pages):
        for m in pattern.finditer(text):
            numbers = _floats(m.group(1))
            if numbers:
                return index, numbers
    return None


def score_naive(rows: Sequence[GoldRow], pages: Sequence[str]) -> list[bool]:
    by_key: dict[str, list[GoldRow]] = {}
    for row in rows:
        by_key.setdefault(row.key, []).append(row)
    ok: dict[int, bool] = {}
    for key, key_rows in by_key.items():
        if key in LABELS:
            hit = _first_line(pages, LABELS[key])
            periods = sorted({r.period for r in key_rows}, reverse=True)
            for row in key_rows:
                if hit is None or row.period not in periods:
                    continue
                page, numbers = hit
                at = periods.index(row.period)
                tail = numbers[-len(periods) :] if len(numbers) >= len(periods) else numbers
                if at < len(tail):
                    try:
                        want = float(row.value.split("|")[0].replace(",", ""))
                    except ValueError:
                        continue
                    ok[id(row)] = tail[at] == want and page + 1 in row.pages
        elif key in TEXT_CUES:
            for index, text in enumerate(pages):
                m = re.search(TEXT_CUES[key], text)
                if m:
                    for row in key_rows:
                        same = m.group(1).strip().lower() == row.value.strip().lower()
                        ok[id(row)] = same and index + 1 in row.pages
                    break
    return [ok.get(id(r), False) for r in rows]


def main(argv: Sequence[str] | None = None) -> int:
    from app.reading.pdf import PdfFile

    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--split", default="pool")
    parser.add_argument("--out", type=Path, default=None)
    parser.add_argument("--cache", type=Path, default=None)
    args = parser.parse_args(argv)
    if args.cache:
        from read_cache import install

        install(args.cache)
    total = correct = 0
    lines = []
    for path in gold_paths(args.split):
        rows = load_gold(path)
        with PdfFile(_find_pdf(rows[0].document)) as pdf:
            pages = pdf.all_text()
        hits = score_naive(rows, pages)
        total += len(rows)
        correct += sum(hits)
        lines.append(f"| {rows[0].document} | {len(rows)} | {sum(hits)} |")
        print(rows[0].document, sum(hits), len(rows), flush=True)
    text = "\n".join(
        [
            "| Document | Rows | Naive correct |",
            "|---|---|---|",
            *lines,
            f"| **All** | {total} | {correct} ({100 * correct / max(total, 1):.1f}%) |",
        ]
    )
    if args.out:
        args.out.write_text(text + "\n", encoding="utf-8")
    print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
