"""Real gold for the bank mandatory fields: file format, provisional pre-fill and the scorer.

WS1 of docs/ACCURACY_PLAN.md; scoring rules in ADR-0043. Gold files live in
`eval/gold_real/<name>.csv`, one per offer document. Only rows a person set to VERIFIED are
scored; PROVISIONAL rows (pre-filled by the reader) may train, never score. The draft files in
`eval/gold/` are never read or edited here.

Values are normalised: money in INR million, shares as a count, per-share amounts in INR,
text as printed, dates ISO. `pdf_page` is the 1-based page number a PDF viewer shows.

Run from backend/:  PYTHONPATH=. python ../eval/extract/real_gold.py [--out reports/real_gold.md]
"""

from __future__ import annotations

import argparse
import csv
import re
import sys
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, fields
from decimal import Decimal, InvalidOperation
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for extra in (ROOT, ROOT / "backend"):
    if str(extra) not in sys.path:
        sys.path.insert(0, str(extra))

from app.extract.bank_fields import (  # noqa: E402
    BankFieldMapping,
    load_bank_field_map,
    load_key_aliases,
)
from app.extract.facts_common import is_per_share_key  # noqa: E402

GOLD_DIR = ROOT / "eval" / "gold_real"
REPORT = ROOT / "reports" / "real_gold.md"
PRESENT = "PRESENT"
NOT_IN_DOCUMENT_TYPE = "NOT_IN_DOCUMENT_TYPE"
BLANK_IN_DOCUMENT = "BLANK_IN_DOCUMENT"
PRESENCES = frozenset({PRESENT, NOT_IN_DOCUMENT_TYPE, BLANK_IN_DOCUMENT})
PROVISIONAL = "PROVISIONAL"
VERIFIED = "VERIFIED"
STATUSES = frozenset({PROVISIONAL, VERIFIED})
FOUND = "FOUND"
NOT_DISCLOSED = "NOT_DISCLOSED"
MILLION = Decimal(1_000_000)
FIN_PERIODS_KEPT = 3
_DATE_SUFFIX = re.compile(r"\[(\d{4}-\d{2}-\d{2})\]$")
_APOSTROPHES = str.maketrans({"’": "'", "‘": "'", "`": "'", "´": "'"})
_NUMBER_NOISE = re.compile(r"[,₹\s]")


class GoldError(ValueError):
    """A gold file that breaks the format; the message names the row and the column."""


@dataclass(frozen=True)
class GoldRow:
    doc_sha256: str
    dictionary_key: str
    period: str  # ISO date for a dated value; empty for a static field
    presence: str  # PRESENT | NOT_IN_DOCUMENT_TYPE | BLANK_IN_DOCUMENT
    value: str
    unit: str  # INR_MILLION | SHARES | INR_PER_SHARE | DATE | TEXT
    pdf_page: str  # 1-based, as a PDF viewer shows it
    source: str  # EXTRACTOR | AGREEMENT | EXTERNAL | PERSON
    status: str  # PROVISIONAL | VERIFIED
    verified_by: str
    note: str


GOLD_COLUMNS = tuple(f.name for f in fields(GoldRow))


@dataclass(frozen=True)
class Prediction:
    dictionary_key: str
    period: str
    status: str  # FOUND | NOT_DISCLOSED
    value: str
    page_index: int  # 0-based


# ---------------------------------------------------------------- comparing values


def _as_decimal(text: str) -> Decimal | None:
    cleaned = _NUMBER_NOISE.sub("", text)
    if cleaned.startswith("(") and cleaned.endswith(")"):
        cleaned = "-" + cleaned[1:-1]
    try:
        return Decimal(cleaned) if cleaned else None
    except InvalidOperation:
        return None


def _as_text(text: str) -> str:
    return " ".join(text.translate(_APOSTROPHES).lower().split())


def same_value(gold: str, predicted: str) -> bool:
    """Numbers compare as Decimal; text ignores case, spacing and the apostrophe glyph."""
    left, right = _as_decimal(gold), _as_decimal(predicted)
    if left is not None and right is not None:
        return left == right
    return _as_text(gold) == _as_text(predicted)


# ---------------------------------------------------------------- gold files


def write_gold_csv(path: Path, rows: Iterable[GoldRow]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=GOLD_COLUMNS, lineterminator="\n")
        writer.writeheader()
        for row in rows:
            writer.writerow(row.__dict__)


def load_gold_csv(path: Path) -> list[GoldRow]:
    with path.open(encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        if tuple(reader.fieldnames or ()) != GOLD_COLUMNS:
            raise GoldError(f"{path.name}: columns must be {','.join(GOLD_COLUMNS)}")
        rows = [
            GoldRow(**{k: (v or "").strip() for k, v in raw.items()}) for raw in reader
        ]
    for number, row in enumerate(rows, start=2):
        _check_row(path.name, number, row)
    return rows


def _check_row(name: str, number: int, row: GoldRow) -> None:
    where = f"{name} line {number} ({row.dictionary_key})"
    if row.status not in STATUSES:
        raise GoldError(f"{where}: status must be PROVISIONAL or VERIFIED")
    if row.presence not in PRESENCES:
        raise GoldError(f"{where}: presence must be one of {sorted(PRESENCES)}")
    if row.status != VERIFIED:
        return
    if not row.verified_by:
        raise GoldError(
            f"{where}: a VERIFIED row needs verified_by (the person who checked it)"
        )
    if row.presence == PRESENT and not (row.value and row.pdf_page.isdigit()):
        raise GoldError(
            f"{where}: a VERIFIED present row needs a value and its pdf_page"
        )


# ---------------------------------------------------------------- predictions


def predictions_from_candidates(
    candidates: Iterable[object], aliases: Mapping[str, str] | None = None
) -> list[Prediction]:
    """Reader candidates (app.reading.pipeline.ExtractedCandidate) as dictionary-key predictions."""
    alias_map = load_key_aliases() if aliases is None else aliases
    out: list[Prediction] = []
    for c in candidates:
        key: str = getattr(c, "field_key")
        status: str = getattr(c, "status")
        if status not in {FOUND, NOT_DISCLOSED}:
            continue
        base, period = _split_key(key)
        if getattr(c, "kind") == "financial":
            end = getattr(c, "period_end")
            if end is None:
                continue  # a column with no period (for example a percentage column)
            period, value = end.isoformat(), _financial_value(base, c)
        else:
            value = getattr(c, "value_text") or ""
        out.append(
            Prediction(
                alias_map.get(base, base),
                period,
                status,
                value,
                getattr(c, "page_index0"),
            )
        )
    return out


def _split_key(key: str) -> tuple[str, str]:
    match = _DATE_SUFFIX.search(key)
    if match:
        return key[: match.start()], match.group(1)
    return key.split("[", 1)[0], ""


def _financial_value(base: str, candidate: object) -> str:
    value: Decimal | None = getattr(candidate, "value_decimal")
    scale: int | None = getattr(candidate, "unit_scale")
    if value is None:
        return ""
    if scale and not is_per_share_key(base):
        value = value * Decimal(scale) / MILLION
    return str(value)


# ---------------------------------------------------------------- scoring


@dataclass(frozen=True)
class DocScore:
    name: str
    split: str
    scored_rows: int
    present_rows: int
    correct: int
    wrong: int
    wrong_present: int
    missed: int
    correct_abstain: int
    page_wrong: int

    @property
    def precision(self) -> Decimal | None:
        filled = self.correct + self.wrong
        return Decimal(self.correct) / Decimal(filled) if filled else None

    @property
    def coverage(self) -> Decimal | None:
        filled = self.correct + self.wrong_present
        return (
            Decimal(filled) / Decimal(self.present_rows) if self.present_rows else None
        )

    @property
    def accuracy(self) -> Decimal | None:
        good = self.correct + self.correct_abstain
        cost = good + self.missed + 2 * self.wrong
        return Decimal(good) / Decimal(cost) if cost else None


def score_document(
    name: str, split: str, gold: Sequence[GoldRow], predictions: Sequence[Prediction]
) -> DocScore:
    """ADR-0043: wrong value costs double a blank; abstention counts only where gold is absent."""
    found: dict[tuple[str, str], Prediction] = {}
    for p in predictions:
        if p.status == FOUND:
            found.setdefault((p.dictionary_key, p.period), p)
    counts = dict.fromkeys(
        (
            "rows",
            "present",
            "correct",
            "wrong",
            "wrong_present",
            "missed",
            "abstain",
            "page",
        ),
        0,
    )
    for row in (r for r in gold if r.status == VERIFIED):
        counts["rows"] += 1
        pred = found.get((row.dictionary_key, row.period))
        if row.presence != PRESENT:
            counts["wrong" if pred else "abstain"] += 1
            continue
        counts["present"] += 1
        if pred is None:
            counts["missed"] += 1
        elif same_value(row.value, pred.value):
            counts["correct"] += 1
            counts["page"] += int(pred.page_index + 1 != int(row.pdf_page))
        else:
            counts["wrong"] += 1
            counts["wrong_present"] += 1
    return DocScore(
        name, split, counts["rows"], counts["present"], counts["correct"], counts["wrong"],
        counts["wrong_present"], counts["missed"], counts["abstain"], counts["page"],
    )  # fmt: skip


# ---------------------------------------------------------------- pre-fill


def _unit_of(key: str) -> str:
    name = key.rsplit(".", 1)[-1]
    if is_per_share_key(key):
        return "INR_PER_SHARE"
    if name.endswith("shares"):
        return "SHARES"
    if name.endswith("date") or name.endswith("_dates"):
        return "DATE"
    if key.startswith("fin.") or any(
        w in name for w in ("amount", "value", "size", "total")
    ):
        return "INR_MILLION"
    return "TEXT"


def _bank_keys(
    mappings: Sequence[BankFieldMapping],
) -> list[tuple[str, tuple[str, ...]]]:
    seen: dict[str, tuple[str, ...]] = {}
    for entry in mappings:
        for key in entry.dictionary_keys:
            seen.setdefault(key, entry.not_in_document_types)
    return list(seen.items())


def prefill_rows(
    sha256: str,
    document_type: str,
    predictions: Sequence[Prediction],
    mappings: Sequence[BankFieldMapping] | None = None,
) -> list[GoldRow]:
    """PROVISIONAL rows for every bank field key, with the reader's value and why it is there."""
    rows: list[GoldRow] = []
    doc_type = document_type.upper()
    for key, not_in in _bank_keys(
        load_bank_field_map() if mappings is None else mappings
    ):
        mine = [p for p in predictions if p.dictionary_key == key]

        def row(presence: str, value: str = "", page: str = "", source: str = "EXTRACTOR",
                period: str = "", note: str = "", k: str = key) -> GoldRow:  # fmt: skip
            return GoldRow(sha256, k, period, presence, value, _unit_of(k), page, source,
                           PROVISIONAL, "", note)  # fmt: skip

        if doc_type in not_in:
            rows.append(
                row(NOT_IN_DOCUMENT_TYPE, source="PERSON", note="document type")
            )
            continue
        hits = [p for p in mine if p.status == FOUND]
        if hits:
            rows += [_found_row(row, period, hits) for period in _periods(hits)]
        elif mine:
            rows.append(row(BLANK_IN_DOCUMENT, page=str(mine[0].page_index + 1),
                            note="reader saw the label printed blank"))  # fmt: skip
        else:
            rows.append(row(PRESENT, note="not found by the reader; a person fills the value "
                            "with its page, or marks it absent"))  # fmt: skip
    return rows


def _periods(hits: Sequence[Prediction]) -> list[str]:
    periods = sorted({p.period for p in hits}, reverse=True)
    return periods[:FIN_PERIODS_KEPT] if periods != [""] else [""]


def _found_row(
    make: Callable[..., GoldRow], period: str, hits: Sequence[Prediction]
) -> GoldRow:
    same_period = [p for p in hits if p.period == period]
    first = same_period[0]
    pages = {p.page_index for p in same_period if same_value(first.value, p.value)}
    source = "AGREEMENT" if len(pages) > 1 else "EXTRACTOR"
    note = f"{len(pages)} pages print this value" if len(pages) > 1 else "one page"
    return make(PRESENT, first.value, str(first.page_index + 1), source, period, note)


# ---------------------------------------------------------------- report


def _pct(value: Decimal | None) -> str:
    return "n/a" if value is None else f"{(value * 100).quantize(Decimal('0.1'))}%"


def render_report(scores: Sequence[DocScore]) -> str:
    lines = ["# Real gold: bank mandatory fields (person-verified rows only)", ""]
    if not scores or not any(s.scored_rows for s in scores):
        lines += [
            "No verified real gold yet. Nothing here is an accuracy number.",
            "Pre-fill with `tools/gold/prefill.py`, have a person verify rows, then re-run.",
        ]
        return "\n".join(lines) + "\n"
    lines += [
        "| Split | Document | Rows | Precision (filled) | Coverage | Accuracy (wrong x2) "
        "| Wrong | Missed | Page wrong |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    for split in ("holdout", "validation", "train"):
        for s in (x for x in scores if x.split == split):
            lines.append(
                f"| {s.split} | {s.name} | {s.scored_rows} | {_pct(s.precision)} "
                f"| {_pct(s.coverage)} | {_pct(s.accuracy)} | {s.wrong} | {s.missed} "
                f"| {s.page_wrong} |"
            )
    lines += [
        "",
        "Rules: ADR-0043. Quote only hold-out numbers in public (ACCURACY_PLAN section 7).",
    ]
    return "\n".join(lines) + "\n"


def main(argv: Sequence[str] | None = None) -> int:
    from app.reading.pipeline import read_text_layer
    from eval.extract.splits import load_splits

    parser = argparse.ArgumentParser(
        description="Score the reader against real verified gold"
    )
    parser.add_argument("--out", type=Path, default=REPORT)
    args = parser.parse_args(argv)
    registered = {d.sha256: d for d in load_splits()}
    scores: list[DocScore] = []
    for path in sorted(GOLD_DIR.glob("*.csv")):
        gold = load_gold_csv(path)
        if not any(r.status == VERIFIED for r in gold):
            continue
        doc = registered.get(gold[0].doc_sha256)
        if doc is None or not (ROOT / doc.path).is_file():
            print(
                f"{path.name}: document not registered or not downloaded",
                file=sys.stderr,
            )
            continue
        preds = predictions_from_candidates(read_text_layer(ROOT / doc.path).candidates)
        scores.append(score_document(Path(doc.path).name, doc.split, gold, preds))
    text = render_report(scores)
    args.out.write_text(text, encoding="utf-8")
    print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
