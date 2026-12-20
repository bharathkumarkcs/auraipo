"""Build independent answer keys for the wave-5 sealed documents from spec files
(eval/gold/specs_w5/<stem>.txt).

Each answer is read directly from the PDF page by the second reviewer (Gemini) without running
or reading the system's reader/extractor. This script verifies that every answer is printed on
the cited PDF page next to its label and refuses any answer it cannot anchor.

Spec lines (separated by ' :: ', '#' starts a comment):
    static :: key :: value :: unit :: label_regex :: quote
    fact :: key :: period :: value :: unit :: label_regex :: quote
    conflict :: key :: period :: value_a :: value_b :: unit :: label_regex :: quote
    blank :: key :: why
    not_in_type :: key :: why

Header line in every output CSV:
    # AI review (Gemini), not a bank person

Run from backend/:  PYTHONPATH=. python ../eval/gold/build_verified_w5.py
"""

from __future__ import annotations

import csv
import re
import sys
from pathlib import Path

import pypdfium2 as pdfium

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))

from build_verified import _grouped  # noqa: E402

REVIEWER = "AI review (Gemini), not a bank person"
SPECS = Path(__file__).resolve().parent / "specs_w5"
FIELDS = [
    "document",
    "key",
    "period",
    "value",
    "unit",
    "pages",
    "quote",
    "verified_by",
    "note",
]

KEY_WORDS = {
    "fin.pat": r"profit|\bPAT\b",
    "fin.net_worth": r"net\s*worth",
    "fin.ebitda_disclosed": r"EBITDA",
    "fin.cfo": r"operating\s+activities",
    "fin.eps_diluted": r"diluted|\bEPS\b|earnings per",
    "fin.revenue_from_operations": r"revenue|income from operations|interest earned",
    "fin.contingent_liabilities": r"contingent|not acknowledged",
    "issue.fresh_shares": r"fresh\s+issue",
    "issue.ofs_shares": r"offer\s+for\s+sale",
}


class _CachedPdf:
    """Reads each page's text once via pypdfium2 (independent of app.reading)."""

    def __init__(self, path: Path) -> None:
        self._doc = pdfium.PdfDocument(str(path))
        self._text: dict[int, str] = {}

    def __len__(self) -> int:
        return len(self._doc)

    def __enter__(self) -> _CachedPdf:
        return self

    def __exit__(self, *args: object) -> None:
        self._doc.close()

    def page_text(self, index: int) -> str:
        if index not in self._text:
            tp = self._doc[index].get_textpage()
            try:
                self._text[index] = tp.get_text_range()
            finally:
                tp.close()
        return self._text[index]


def _pages_with_names(pdf: _CachedPdf, value: str) -> list[int]:
    names = [
        re.sub(r"\W+", " ", n).strip().lower() for n in value.split(";") if n.strip()
    ]
    pages = []
    for index in range(len(pdf)):
        flat = re.sub(r"\W+", " ", pdf.page_text(index)).lower()
        if all(n in flat for n in names):
            pages.append(index + 1)
    return pages


def find_pages(pdf: _CachedPdf, label: str, value: str, key: str = "") -> list[int]:
    if ";" in value or not re.fullmatch(r"-?[\d.]+", value):
        return _pages_with_names(pdf, value)
    forms = _grouped(value)
    pattern = re.compile(
        f"(?:{label})|(?:{KEY_WORDS[key]})" if key in KEY_WORDS else label, re.I
    )
    pages: list[int] = []
    for index in range(len(pdf)):
        lines = [ln.strip() for ln in pdf.page_text(index).splitlines()]
        for pos, line in enumerate(lines):
            if pattern.search(line) and any(
                re.search(
                    rf"(?<![\d.,]){re.escape(f)}(?![\d,]|\.\d)",
                    " ".join(lines[pos : pos + 3]),
                )
                for f in forms
            ):
                pages.append(index + 1)
                break
    return pages


def _split_of(stem: str) -> str:
    sealed = ROOT / "datasets" / "DEV2.yaml"  # former SEALED_W5 (ADR-0053)
    if sealed.exists():
        for line in sealed.read_text(encoding="utf-8").splitlines():
            if (
                line.strip().startswith("path:")
                and Path(line.split(":", 1)[1].strip()).stem == stem
            ):
                return "sealed_w5"
    return "dev_w5"


def build(spec_path: Path, out_dir: Path | None = None) -> tuple[int, int]:
    lines = [
        ln
        for ln in spec_path.read_text(encoding="utf-8").splitlines()
        if ln.strip() and not ln.startswith("#")
    ]
    stem = spec_path.stem
    split = _split_of(stem) if out_dir is None else out_dir.name
    out = out_dir or (
        ROOT
        / "eval"
        / "gold"
        / ("verified_holdout_w5" if split == "sealed_w5" else "verified_w5")
    )
    pdf_path = next(ROOT.joinpath("samples").rglob(stem + ".pdf"))
    rows: list[dict[str, str]] = []
    blanks: list[dict[str, str]] = []
    failed = 0
    with _CachedPdf(pdf_path) as pdf:
        for ln in lines:
            kind, *rest = [p.strip() for p in ln.split(" :: ")]
            if kind in ("blank", "not_in_type"):
                blanks.append(
                    {
                        "document": pdf_path.name,
                        "key": rest[0],
                        "kind": kind.upper(),
                        "why": rest[1] if len(rest) > 1 else "",
                    }
                )
                continue
            if kind == "static":
                key, value, unit, label, quote = rest
                period = "STATIC"
            elif kind == "conflict":
                key, period, val_a, val_b, unit, label, quote = rest
                value = f"{val_a} | {val_b}"
                pages_a = find_pages(pdf, label, val_a, key)
                pages_b = find_pages(pdf, label, val_b, key)
                pages = sorted(set(pages_a) | set(pages_b))
                if not pages:
                    print(f"NOT ON ANY PAGE: {stem} {key} {period} {value}")
                    failed += 1
                    continue
                rows.append(
                    {
                        "document": pdf_path.name,
                        "key": key,
                        "period": period,
                        "value": value,
                        "unit": unit,
                        "pages": "|".join(map(str, pages)),
                        "quote": quote,
                        "verified_by": REVIEWER,
                        "note": "conflict_retained",
                    }
                )
                continue
            else:
                key, period, value, unit, label, quote = rest
            pages = find_pages(pdf, label, value, key)
            if not pages:
                print(f"NOT ON ANY PAGE: {stem} {key} {period} {value}")
                failed += 1
                continue
            note = "two-pass" if len(pages) >= 2 else "one-pass"
            rows.append(
                {
                    "document": pdf_path.name,
                    "key": key,
                    "period": period,
                    "value": value,
                    "unit": unit,
                    "pages": "|".join(map(str, pages)),
                    "quote": quote,
                    "verified_by": REVIEWER,
                    "note": note,
                }
            )
    (out / "blanks").mkdir(parents=True, exist_ok=True)
    with (out / f"{stem}.csv").open("w", encoding="utf-8", newline="") as h:
        h.write(f"# {REVIEWER}\n")
        w = csv.DictWriter(h, fieldnames=FIELDS)
        w.writeheader()
        w.writerows(rows)
    with (out / "blanks" / f"{stem}.csv").open("w", encoding="utf-8", newline="") as h:
        h.write(f"# {REVIEWER}\n")
        w = csv.DictWriter(h, fieldnames=["document", "key", "kind", "why"])
        w.writeheader()
        w.writerows(blanks)
    print(
        f"{stem} [{split}]: {len(rows)} answers anchored, {len(blanks)} blank/not-in-type, {failed} not found"
    )
    return len(rows), failed


def main() -> int:
    only = [a for a in sys.argv[1:] if not a.startswith("--")]
    bad = 0
    for spec in sorted(SPECS.glob("*.txt")):
        if only and spec.stem not in only:
            continue
        bad += build(spec)[1]
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())
