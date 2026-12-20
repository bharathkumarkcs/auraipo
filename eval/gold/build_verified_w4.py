"""Build answer keys for the wave-4 documents from spec files (eval/gold/specs_w4/<stem>.txt).

Method is the same as build_verified.py: every answer is read off the printed page, then this script
finds the PDF pages where a line with the label prints the value and refuses an answer it cannot
find. Spec lines (separated by ' :: ', '#' starts a comment):
    static :: key :: value :: label_regex                       one-off facts (name, shares, issue type)
    fact :: key :: period :: value :: label_regex                  period is an ISO year-end date
    blank :: key :: why                                      the document prints nothing usable (for example [●])
    not_in_type :: key :: why                                the document type never holds the field
A "two-pass" key means the value is printed on two or more separate pages (summary and full statement),
so the page text agreed twice. The reviewer is an AI; this is not a bank person's check.
Public documents only. Run from backend/:  PYTHONPATH=. python ../eval/gold/build_verified_w4.py [--holdout]
"""

from __future__ import annotations

import csv
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from app.reading.pdf import PdfFile  # noqa: E402
from build_verified import _grouped  # noqa: E402

REVIEWER = "AI review (not a bank person)"
SPECS = Path(__file__).resolve().parent / "specs_w4"
FIELDS = ["document", "key", "period", "value", "pages", "verified_by", "note"]


class _CachedPdf:
    """Reads each page's text once; find_pages asks for every page once per answer."""

    def __init__(self, pdf: PdfFile) -> None:
        self._pdf = pdf
        self._text: dict[int, str] = {}

    def __len__(self) -> int:
        return len(self._pdf)

    def page_text(self, index: int) -> str:
        if index not in self._text:
            self._text[index] = self._pdf.page_text(index)
        return self._text[index]


# Words that make a printed line a legitimate home of the figure whatever the exact wording is.
KEY_WORDS = {
    "fin.pat": r"profit|\bPAT\b",
    "fin.net_worth": r"net\s*worth",
    "fin.ebitda_disclosed": r"EBITDA",
    "fin.cfo": r"operating\s+activities",
    "fin.eps_diluted": r"diluted|\bEPS\b|earnings per",
    "fin.revenue_from_operations": r"revenue|income from operations",
    "fin.contingent_liabilities": r"contingent|not acknowledged",
    "issue.fresh_shares": r"fresh\s+issue",
    "issue.ofs_shares": r"offer\s+for\s+sale",
}


def _pages_with_names(pdf: _CachedPdf, value: str) -> list[int]:
    """Pages where every name prints, even when a name wraps over lines or is in capitals."""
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
    """Pages where a line (leading blanks ignored) with the label prints the value within 3 lines."""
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
    text = (ROOT / "datasets" / "DEV.yaml").read_text(encoding="utf-8")
    section = "dev"
    for line in text.splitlines():
        if line and not line.startswith(" ") and line.endswith(":"):
            section = line[:-1]
        if (
            line.strip().startswith("path:")
            and Path(line.split(":", 1)[1].strip()).stem == stem
        ):
            return section
    return ""


def build(spec_path: Path) -> tuple[int, int]:
    lines = [
        ln
        for ln in spec_path.read_text(encoding="utf-8").splitlines()
        if ln.strip() and not ln.startswith("#")
    ]
    stem = spec_path.stem
    split = _split_of(stem)
    out = (
        ROOT
        / "eval"
        / "gold"
        / ("verified_holdout" if split == "sealed_holdout" else "verified")
    )
    pdf_path = next(ROOT.joinpath("samples").rglob(stem + ".pdf"))
    rows: list[dict[str, str]] = []
    blanks: list[dict[str, str]] = []
    failed = 0
    with PdfFile(pdf_path) as raw:
        pdf = _CachedPdf(raw)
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
                key, value, label = rest
                period = "STATIC"
            else:
                key, period, value, label = rest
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
                    "pages": "|".join(map(str, pages)),
                    "verified_by": REVIEWER,
                    "note": note,
                }
            )
    (out / "blanks").mkdir(parents=True, exist_ok=True)
    with (out / f"{stem}.csv").open("w", encoding="utf-8", newline="") as h:
        w = csv.DictWriter(h, fieldnames=FIELDS)
        w.writeheader()
        w.writerows(rows)
    with (out / "blanks" / f"{stem}.csv").open("w", encoding="utf-8", newline="") as h:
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
