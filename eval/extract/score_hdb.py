"""Score the financial extractor on the HDB DRHP (the DEV set) against its DRAFT gold file.

HDB is the development set: generic rules may be tuned to it. Tonbo is the guard and Harit is a
hold-out that this script never opens. The gold file is an unverified draft, so these are hit
rates against a draft, not an accuracy number. A gold row is judged on value, period, basis and
page; a miss is put in one class so structural causes can be fixed once, never by company name.
Run: python eval/extract/score_hdb.py [gold.csv] [drhp.pdf]
Writes reports/bench/hdb_dev_misses.md and reports/bench/hdb_dev_misses.json.
"""

from __future__ import annotations

import csv
import json
import sys
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, InvalidOperation
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))

from app.extract.facts import extract_facts  # noqa: E402
from app.extract.financials import Candidate, extract_financials  # noqa: E402
from app.extract.prediction_export import (  # noqa: E402
    build_fact_predictions,
    build_financial_predictions,
    write_predictions_file,
)
from app.extract.scoring import gold_period_end  # noqa: E402
from app.reading.pdf import PdfFile  # noqa: E402
from app.reading.plumber_words import PlumberWords  # noqa: E402
from app.reading.table_reader import read_tables  # noqa: E402
import yaml  # noqa: E402

GOLD = ROOT / "eval" / "gold" / "hdb_drhp_gold_draft.csv"
PDF = ROOT / "samples" / "hdb_financial_services" / "HDB_DRHP_2024-10_SEBI.pdf"
OUT_MD = ROOT / "reports" / "bench" / "hdb_dev_misses.md"
OUT_JSON = ROOT / "reports" / "bench" / "hdb_dev_misses.json"
PRED_OUT = ROOT / "reports" / "bench" / "predictions_hdb.json"
PREFIXES = ("fin.", "bs.", "cf.")
KEY_MAP = ROOT / "fields" / "gold_key_map.yaml"
ANNEX_A = ROOT / "fields" / "field_dictionary.yaml"
OUT_OF_ANNEX = "KEY_NOT_IN_ANNEX_A"  # no Annex A field to map to: never invented, not an extractor miss
NOTE = (
    "HDB is the DEV set and the gold is an unverified draft (DRAFT_UNVERIFIED on every row). "
    "These are hit rates against a draft, not an accuracy number."
)
HIT = "HIT"
CLASSES = (
    "NOT_EXTRACTED",  # no candidate for this key and period anywhere
    "WRONG_PAGE",  # right value and period, other page
    "WRONG_PERIOD",  # key and value found, but under another period
    "VALUE_DIFFERS",  # key, period, page found; value differs
    "NIL_MISMATCH",
    "BASIS_DIFFERS",  # value matches but the table scope differs from the gold basis
)


@dataclass(frozen=True)
class Gold:
    id: str
    key: str
    value: str
    period_end: date | None
    basis: str
    page: int


def period_end(label: str) -> date | None:
    try:
        return date.fromisoformat(label.strip())
    except ValueError:
        return gold_period_end(label)


def load_all_gold(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def load_gold(path: Path) -> list[Gold]:
    rows: list[Gold] = []
    for r in load_all_gold(path):
        if r["key"].startswith(PREFIXES) and r["pdf_page_index0"].isdigit():
            end = period_end(r["period"])
            rows.append(
                Gold(
                    r["id"],
                    r["key"],
                    r["value"],
                    end,
                    r["basis"],
                    int(r["pdf_page_index0"]),
                )
            )
    return rows


def _decimal(text: str) -> Decimal | None:
    try:
        return Decimal(text)
    except InvalidOperation:
        return None


def _basis(text: str | None) -> str:
    return "_".join((text or "").lower().replace("-", " ").split())


def annex_a_keys() -> set[str]:
    return {
        f["key"] for f in yaml.safe_load(ANNEX_A.read_text(encoding="utf-8"))["fields"]
    }


def dictionary_keys() -> dict[str, str]:
    """Extractor key (bs.*, cf.*) to the Annex A key the HDB gold uses; other keys map to self."""
    mapped = yaml.safe_load(KEY_MAP.read_text(encoding="utf-8"))["mapped"]
    return {k: v["dictionary_key"] for k, v in mapped.items()}


def to_dictionary(candidates: list[Candidate]) -> list[Candidate]:
    names = dictionary_keys()
    return [c.model_copy(update={"key": names.get(c.key, c.key)}) for c in candidates]


def classify(row: Gold, candidates: list[Candidate]) -> tuple[str, str]:
    """One class per gold row and a short note of what was found instead."""
    want = _decimal(row.value)
    same_key = [c for c in candidates if c.key == row.key]
    exact = [
        c
        for c in same_key
        if c.period_end == row.period_end and c.page_index == row.page
    ]
    for c in exact:
        if row.value.upper() == "NIL":
            if c.is_nil:
                return HIT, ""
        elif c.value is not None and c.value == want:
            ok = _basis(c.scope) in ("", _basis(row.basis)) or _basis(
                row.basis
            ).endswith(_basis(c.scope))
            return (HIT, "") if ok else ("BASIS_DIFFERS", f"scope={c.scope}")
    if exact:
        got = ", ".join("NIL" if c.is_nil else str(c.value) for c in exact)
        return (
            "NIL_MISMATCH" if row.value.upper() == "NIL" else "VALUE_DIFFERS"
        ), f"got {got}"
    other_page = [
        c for c in same_key if c.period_end == row.period_end and c.value == want
    ]
    if other_page:
        return "WRONG_PAGE", f"pages {sorted({c.page_index for c in other_page})}"
    other_period = [c for c in same_key if c.value == want and c.page_index == row.page]
    if other_period:
        return (
            "WRONG_PERIOD",
            f"periods {sorted({str(c.period_end) for c in other_period})}",
        )
    return "NOT_EXTRACTED", ""


def judge(row: Gold, candidates: list[Candidate], annex: set[str]) -> tuple[str, str]:
    cls, note = classify(row, candidates)
    if cls == "NOT_EXTRACTED" and row.key not in annex:
        return OUT_OF_ANNEX, "gold key has no Annex A field"
    return cls, note


def read_pages(pdf: Path, pages: list[int]) -> list:
    reader = PlumberWords(str(pdf))
    tables = []
    for page in pages:
        width, height = reader.page_size(page)
        tables += read_tables(
            reader.words(page), page_index=page, page_width=width, page_height=height
        )
    return tables


def main() -> None:
    gold_path = Path(sys.argv[1]) if len(sys.argv) > 1 else GOLD
    pdf = Path(sys.argv[2]) if len(sys.argv) > 2 else PDF
    all_gold_rows = load_all_gold(gold_path)
    gold = load_gold(gold_path)
    pages = sorted({g.page for g in gold})
    window = sorted({p + d for p in pages for d in (-1, 0, 1)})
    result = extract_financials(read_pages(pdf, window))
    candidates = to_dictionary(list(result.candidates))
    with PdfFile(pdf) as pdf_file, PlumberWords(pdf) as words:
        all_texts = pdf_file.all_text()
        facts = extract_facts(all_texts, words.words)
    fin_gold_rows = [r for r in all_gold_rows if r["key"].startswith(PREFIXES)]
    fact_gold_rows = [r for r in all_gold_rows if not r["key"].startswith(PREFIXES)]
    write_predictions_file(
        PRED_OUT,
        {
            **build_financial_predictions(
                fin_gold_rows, result.candidates, page_texts=all_texts
            ),
            **build_fact_predictions(fact_gold_rows, facts),
        },
    )
    annex = annex_a_keys()
    verdicts = [(g, *judge(g, candidates, annex)) for g in gold]
    hits = sum(1 for _, cls, _ in verdicts if cls == HIT)
    in_scope = sum(1 for _, cls, _ in verdicts if cls != OUT_OF_ANNEX)
    by_class = Counter(cls for _, cls, _ in verdicts if cls != HIT)
    by_key: dict[str, list[int]] = defaultdict(lambda: [0, 0])
    for g, cls, _ in verdicts:
        by_key[g.key][0] += int(cls == HIT)
        by_key[g.key][1] += 1
    report = {
        "note": NOTE, "pages_read": window, "gold_rows": len(gold), "hits": hits,
        "hit_rate": f"{hits}/{len(gold)}", "hit_rate_annex_a_only": f"{hits}/{in_scope}",
        "by_class": dict(by_class),
        "by_key": {k: f"{h}/{n}" for k, (h, n) in sorted(by_key.items())},
        "misses": [
            {"id": g.id, "key": g.key, "period": str(g.period_end), "page": g.page,
             "gold": g.value, "class": cls, "found": note}
            for g, cls, note in verdicts if cls != HIT
        ],
        "unmapped": sorted({f"p{u.page_index}: {u.label}" for u in result.unmapped}),
    }  # fmt: skip
    OUT_JSON.parent.mkdir(parents=True, exist_ok=True)
    OUT_JSON.write_text(
        json.dumps(report, indent=1, ensure_ascii=False), encoding="utf-8"
    )
    OUT_MD.write_text(render(report), encoding="utf-8")
    print(NOTE)
    print(report["hit_rate"], report["hit_rate_annex_a_only"], dict(by_class))


def render(report: dict) -> str:
    lines = [
        "# HDB dev-set misses (extractor vs the DRAFT gold)", "", report["note"], "",
        f"Gold rows: {report['gold_rows']}. Hits: {report['hit_rate']}"
        f" (Annex A fields only: {report['hit_rate_annex_a_only']}). Judged on value, period,",
        "basis and page. Pages read: gold pages plus one page either side.", "",
        "## Miss classes", "", "| Class | Rows |", "| --- | --- |",
    ]  # fmt: skip
    lines += [
        f"| {c} | {n} |"
        for c, n in sorted(report["by_class"].items(), key=lambda t: -t[1])
    ]
    lines += ["", "## Hits by field", "", "| Field | Hits |", "| --- | --- |"]
    lines += [f"| {k} | {v} |" for k, v in report["by_key"].items()]
    lines += ["", "## Misses (first 60)", "", "| Id | Field | Period | Page | Gold | Class | Found |",
              "| --- | --- | --- | --- | --- | --- | --- |"]  # fmt: skip
    for m in report["misses"][:60]:
        lines.append(
            f"| {m['id']} | {m['key']} | {m['period']} | {m['page']} | {m['gold']} | "
            f"{m['class']} | {m['found']} |"
        )
    lines += ["", "## Unmapped labels on the gold pages", ""]
    lines += [f"- {u}" for u in report["unmapped"][:80]]
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    main()
