"""Score the reader against verified answers (eval/gold/verified/*.csv).

Metric (docs/ACCURACY_PLAN.md): a mandatory field counts as correct only if value, period and page
all match. Columns: document, key, period (ISO year-end date, or STATIC), value, pages (PDF pages,
1-based, "|" separated: every page that prints the figure), verified_by, note.
Outcome per row: CORRECT, WRONG_PAGE (right value and period, page not anchored), WRONG_SCALE_SIGN
(value is the answer times a power of ten, or its negative), WRONG_VALUE (another number in the right
period), WRONG_PERIOD (the right value, filed under another period), MISSING (nothing shown).
Recall = correct of all rows. Precision = correct of the rows where a value was shown.
Hold-out documents (eval/gold/verified_holdout) are scored only with --holdout, once, at the end.
Run from backend/:
    PYTHONPATH=. python ../eval/extract/score_verified.py [--split train|dev|all] [--out file.md]
"""

from __future__ import annotations

import argparse
import csv
import re
import sys
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for extra in (ROOT, ROOT / "backend"):
    if str(extra) not in sys.path:
        sys.path.insert(0, str(extra))

from app.extract.bank_fields import load_key_aliases  # noqa: E402
from app.reading.pipeline import FOUND, ExtractedCandidate  # noqa: E402

VERIFIED_DIR = ROOT / "eval" / "gold" / "verified"
HOLDOUT_DIR = ROOT / "eval" / "gold" / "verified_holdout"
SEALED_W5_DIR = ROOT / "eval" / "gold" / "verified_holdout_w5"
DEV2_DIR = (
    SEALED_W5_DIR  # the former wave-5 sealed set, burnt and now a dev set (ADR-0053)
)
RESERVE_DIR = ROOT / "eval" / "gold" / "verified_reserve"
UNSEEN_W6_DIR = ROOT / "eval" / "gold" / "verified_unseen_w6"
UNSEEN_W6_SET = ROOT / "datasets" / "UNSEEN_W6.yaml"
UNSEEN_W7_DIR = ROOT / "eval" / "gold" / "verified_unseen_w7"
UNSEEN_W7_SET = ROOT / "datasets" / "UNSEEN_W7.yaml"
UNSEEN_W8_DIR = ROOT / "eval" / "gold" / "verified_unseen_w8"
UNSEEN_W8_SET = ROOT / "datasets" / "UNSEEN_W8.yaml"
UNSEEN_W9_DIR = ROOT / "eval" / "gold" / "verified_unseen_w9"
UNSEEN_W9_SET = ROOT / "datasets" / "UNSEEN_W9.yaml"
AI_CACHE = Path(".local_data/ai-cache")
SEALED_W5_REPORT = ROOT / "reports" / "accuracy_sealed_w5.md"
SAMPLES = ROOT / "samples"


OUTCOMES = (
    "CORRECT",
    "WRONG_PAGE",
    "WRONG_SCALE_SIGN",
    "WRONG_VALUE",
    "WRONG_PERIOD",
    "MISSING",
)
TEN = Decimal(10)


@dataclass(frozen=True)
class GoldRow:
    document: str
    key: str
    period: str
    value: str
    pages: frozenset[int]
    verified_by: str
    unit: str = ""  # the key's printed unit (newer keys only), e.g. INR_LAKH


@dataclass(frozen=True)
class Outcome:
    row: GoldRow
    outcome: str  # see OUTCOMES
    shown: tuple[ExtractedCandidate, ...] = ()  # the candidates shown in the asked slot


def _dec(text: str | None) -> Decimal | None:
    try:
        return Decimal(str(text).replace(",", "")) if text not in (None, "") else None
    except InvalidOperation:
        return None


_PARENS = re.compile(r"\([^)]*\)")


def _name_set(text: str) -> frozenset[str]:
    """Names in a ';' list, compared without case, punctuation or a "(formerly ...)" note."""
    names = (
        " ".join(re.sub(r"[^a-z0-9]+", " ", _PARENS.sub(" ", part.lower())).split())
        for part in text.split(";")
    )
    return frozenset(n for n in names if n)


# Cover amounts are stored in INR million by the reader; a key may record the printed unit instead.
TO_MILLION = {
    "INR_LAKH": Decimal("0.1"),
    "INR_CRORE": Decimal(10),
    "INR_MILLION": Decimal(1),
}


def alternatives(row: GoldRow) -> list[str]:
    """The key's accepted values: "a | b" lists two printed values (the key's note says why);
    a STATIC amount keyed in lakh or crore is also accepted in INR million."""
    values = (
        [v.strip() for v in row.value.split(" | ")]
        if " | " in row.value
        else [row.value]
    )
    factor = TO_MILLION.get(row.unit)
    if row.period == "STATIC" and factor not in (None, Decimal(1)):
        assert factor is not None
        values += [
            format((d * factor).normalize(), "f")
            for v in values
            if (d := _dec(v)) is not None
        ]
    return values


def _same(candidate: ExtractedCandidate, value: str) -> bool:
    want, have = _dec(value), candidate.value_decimal
    if want is not None:
        if have is None:
            have = _dec(candidate.value_text)
        return have is not None and have == want
    shown = (candidate.value_text or "").strip()
    return shown.lower() == value.strip().lower() or (
        bool(shown) and _name_set(shown) == _name_set(value)
    )


def _normal(
    candidate: ExtractedCandidate, aliases: Mapping[str, str]
) -> tuple[str, str]:
    base, _, rest = candidate.field_key.partition("[")
    if candidate.kind == "fact":
        period = rest.rstrip("]") if rest else "STATIC"
    else:
        period = candidate.period_end.isoformat() if candidate.period_end else "OTHER"
    return aliases.get(base, base), period


def _is_scale_or_sign(candidate: ExtractedCandidate, value: str) -> bool:
    """The shown number is the answer times 10^k (k != 0) or the answer with its sign flipped."""
    want, have = _dec(value), candidate.value_decimal
    if want is None or have is None or want == 0 or have == 0:
        return False
    if have == -want:
        return True
    return any(have == want * TEN**k for k in range(-9, 10) if k != 0)


def score_document(
    gold: Sequence[GoldRow],
    candidates: Sequence[ExtractedCandidate],
    aliases: Mapping[str, str],
) -> list[Outcome]:
    found = [(c, *_normal(c, aliases)) for c in candidates if c.status == FOUND]
    out: list[Outcome] = []
    for row in gold:
        asked = aliases.get(row.key, row.key)
        same_slot = [
            c for c, key, period in found if key == asked and period == row.period
        ]
        wanted = alternatives(row)
        right = [c for c in same_slot if any(_same(c, v) for v in wanted)]
        elsewhere = [
            c
            for c, key, period in found
            if key == asked
            and period != row.period
            and any(_same(c, v) for v in wanted)
        ]
        if any(c.page_index0 + 1 in row.pages for c in right):
            outcome = "CORRECT"
        elif right:
            outcome = "WRONG_PAGE"
        elif any(_is_scale_or_sign(c, v) for c in same_slot for v in wanted):
            outcome = "WRONG_SCALE_SIGN"
        elif same_slot:
            outcome = "WRONG_VALUE"
        elif elsewhere:
            outcome = "WRONG_PERIOD"
        else:
            outcome = "MISSING"
        out.append(Outcome(row, outcome, tuple(same_slot)))
    return out


DOUBT_FLAGS = frozenset(
    {
        "CROSS_CHECK_FAIL",
        "FOOTING_FAIL",
        "UNIT_DOUBT",
        "PERIOD_DOUBT",
        "OCR_TEXT",
        "SCANNED_PAGE",
        "SECOND_READER_DISAGREE",
        "CALCULATED_FOR_REVIEW",
        "SCOPE_NOT_STATED",
        "TEXT_LINE_ONLY",
        "NET_WORTH_DEFINITIONS_DIFFER",
    }
)


def is_flagged(outcome: Outcome) -> bool:
    """A wrong value shown to the reviewer carries a doubt flag (confidence is not used: rules
    claim no score, so every candidate has confidence 0)."""
    return any(DOUBT_FLAGS.intersection(c.flags) for c in outcome.shown)


def flag_coverage(outcomes: Sequence[Outcome]) -> tuple[int, int]:
    """(wrong rows shown with a doubt flag, wrong rows shown)."""
    wrong = [o for o in outcomes if o.outcome not in ("CORRECT", "MISSING") and o.shown]
    return sum(is_flagged(o) for o in wrong), len(wrong)


def counts(outcomes: Sequence[Outcome]) -> dict[str, int]:
    return {k: sum(o.outcome == k for o in outcomes) for k in OUTCOMES}


def recall(outcomes: Sequence[Outcome]) -> Decimal | None:
    """Correct rows over all rows."""
    return accuracy(outcomes)


def precision(outcomes: Sequence[Outcome]) -> Decimal | None:
    """Correct rows over the rows where the reader showed a value."""
    shown = [o for o in outcomes if o.outcome != "MISSING"]
    if not shown:
        return None
    return Decimal(sum(o.outcome == "CORRECT" for o in shown)) / Decimal(len(shown))


def shown_on_blank(
    blanks: Sequence[tuple[str, str]],
    candidates: Sequence[ExtractedCandidate],
    aliases: Mapping[str, str],
) -> list[str]:
    """Keys the document leaves blank (or never holds) for which the reader still showed a value.

    `blanks` is (key, period) with period "" for any period."""
    found = [(c, *_normal(c, aliases)) for c in candidates if c.status == FOUND]
    hits: list[str] = []
    for key, period in blanks:
        asked = aliases.get(key, key)
        if any(k == asked and (not period or p == period) for _, k, p in found):
            hits.append(f"{key}{'[' + period + ']' if period else ''}")
    return hits


def accuracy(outcomes: Sequence[Outcome]) -> Decimal | None:
    if not outcomes:
        return None
    return Decimal(sum(o.outcome == "CORRECT" for o in outcomes)) / Decimal(
        len(outcomes)
    )


def load_gold(path: Path) -> list[GoldRow]:
    with path.open(encoding="utf-8", newline="") as handle:
        lines = (
            line for line in handle if not line.startswith("#")
        )  # a key may open with a note
        return [
            GoldRow(
                r["document"],
                r["key"],
                r["period"],
                r["value"],
                frozenset(int(p) for p in r["pages"].split("|")),
                r["verified_by"],
                (r.get("unit") or "").strip(),
            )
            for r in csv.DictReader(lines)
        ]


def _find_pdf(name: str) -> Path:
    hits = sorted(SAMPLES.rglob(name))
    if not hits:
        raise FileNotFoundError(name)
    return hits[0]


def load_blanks(path: Path) -> list[tuple[str, str]]:
    if not path.exists():
        return []
    with path.open(encoding="utf-8", newline="") as handle:
        keys = [
            r["key"]
            for r in csv.DictReader(line for line in handle if not line.startswith("#"))
        ]
    result: list[tuple[str, str]] = []
    for key in keys:
        base, _, rest = key.partition("[")
        result.append((base, rest.rstrip("]")))
    return result


def dev_documents() -> set[str]:
    """File stems named under `dev:` in datasets/DEV.yaml (empty when the file is absent)."""
    path = ROOT / "datasets" / "DEV.yaml"
    stems: set[str] = set()
    section = ""
    if not path.exists():
        return stems
    for line in path.read_text(encoding="utf-8").splitlines():
        if line and not line.startswith((" ", "#")) and line.endswith(":"):
            section = line[:-1]
        elif section == "dev" and line.strip().startswith("path:"):
            stems.add(Path(line.split(":", 1)[1].strip()).stem)
    return stems


RESERVE_REPORT = ROOT / "reports" / "accuracy_reserve.md"
UNSEEN_W6_REPORT = ROOT / "reports" / "accuracy_unseen_w6.md"
UNSEEN_W7_REPORT = ROOT / "reports" / "accuracy_unseen_w7.md"
UNSEEN_W8_REPORT = ROOT / "reports" / "accuracy_unseen_w8.md"
UNSEEN_W9_REPORT = ROOT / "reports" / "accuracy_unseen_w9.md"
ONCE_REPORTS = {
    "reserve": RESERVE_REPORT,
    "unseen_w6": UNSEEN_W6_REPORT,
    "unseen_w7": UNSEEN_W7_REPORT,
    "unseen_w8": UNSEEN_W8_REPORT,
    "unseen_w9": UNSEEN_W9_REPORT,
}


def lock_refusal(split: str, dataset: Path, key_dir: Path) -> str | None:
    """Why a locked unseen set may not be scored now (rules, prompt or key changed), or None."""
    from eval.extract.rules_hash import (
        keys_hash,
        locked_hash,
        locked_value,
        prompt_hash,
        rules_hash,
    )

    name = split.upper()
    if not dataset.exists() or locked_hash(dataset) != rules_hash():
        return (
            f"refused: {name} is not locked, or the rules changed since it was locked"
        )
    if locked_value(dataset, "prompt_sha256") != prompt_hash():
        return f"refused: the AI prompt changed since {name} was locked"
    if locked_value(dataset, "keys_sha256") != keys_hash(key_dir):
        return f"refused: the {name} answer key changed since it was locked"
    return None


def once_report(split: str, ai: bool) -> Path | None:
    """The one-shot report of a set; the AI-assisted run of a set has its own (`_ai`)."""
    base = ONCE_REPORTS.get(split)
    if base is None or not ai:
        return base
    return base.with_name(base.stem + "_ai.md")


def gold_paths(
    split: str, holdout: bool = False, sealed_w5: bool = False
) -> list[Path]:
    """Answer-key files for a split. dev2 is the burnt wave-5 set (ADR-0053)."""
    if sealed_w5:
        return sorted(SEALED_W5_DIR.glob("*.csv"))
    if holdout:
        return sorted(HOLDOUT_DIR.glob("*.csv"))
    if split == "reserve":
        return sorted(RESERVE_DIR.glob("*.csv"))
    if split in ("unseen_w6", "w6dev"):  # w6dev: the burnt W6 keys as development data
        return sorted(UNSEEN_W6_DIR.glob("*.csv"))
    if split in ("unseen_w7", "w7dev"):  # w7dev: the burnt W7 keys as development data
        return sorted(UNSEEN_W7_DIR.glob("*.csv"))
    if split in ("unseen_w8", "w8dev"):  # w8dev: the burnt W8 keys as development data
        return sorted(UNSEEN_W8_DIR.glob("*.csv"))
    if split in (
        "unseen_w9",
        "w9dev",
    ):  # w9dev: the W9 keys as development data, after scoring
        return sorted(UNSEEN_W9_DIR.glob("*.csv"))
    dev = dev_documents()
    verified = sorted(VERIFIED_DIR.glob("*.csv"))
    dev2 = sorted(DEV2_DIR.glob("*.csv"))
    if split == "dev":
        return [p for p in verified if p.stem in dev]
    if split == "train":
        return [p for p in verified if p.stem not in dev]
    if split == "dev2":
        return dev2
    if split == "pool":
        return verified + dev2
    return verified


def diag_line(o: Outcome) -> str:
    import json

    return json.dumps(
        {
            "document": o.row.document,
            "key": o.row.key,
            "period": o.row.period,
            "want": o.row.value,
            "pages": sorted(o.row.pages),
            "outcome": o.outcome,
            "shown": [
                {
                    "value": (
                        str(c.value_decimal)
                        if c.value_decimal is not None
                        else c.value_text
                    ),
                    "page": c.page_index0 + 1,
                    "flags": list(c.flags),
                    "conf": str(c.confidence),
                }
                for c in o.shown
            ][:4],
        }
    )


def _pct(value: Decimal | None) -> str:
    return "n/a" if value is None else f"{value * 100:.1f}%"


def render(
    title: str,
    note: str,
    per_doc: Sequence[tuple[str, Sequence[Outcome], list[str]]],
) -> str:
    lines = [
        f"# {title}",
        "",
        note,
        "",
        "Correct = value, period and page all match. Reviewer of the answer key: AI review, not a bank person.",
        "Recall = correct of all rows. Precision = correct of the rows where a value was shown.",
        "",
        "| Document | Rows | Correct | Wrong value | Wrong page | Wrong period | Wrong scale/sign | Missing | Recall | Precision | Shown on blank |",
        "|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    total: list[Outcome] = []
    blank_hits = 0
    for name, outcomes, blanks in per_doc:
        c = counts(outcomes)
        total += outcomes
        blank_hits += len(blanks)
        lines.append(
            f"| {name} | {len(outcomes)} | {c['CORRECT']} | {c['WRONG_VALUE']} | {c['WRONG_PAGE']} "
            f"| {c['WRONG_PERIOD']} | {c['WRONG_SCALE_SIGN']} | {c['MISSING']} "
            f"| {_pct(recall(outcomes))} | {_pct(precision(outcomes))} | {len(blanks)} |"
        )
    c = counts(total)
    lines.append(
        f"| **All ({len(per_doc)} documents)** | {len(total)} | {c['CORRECT']} | {c['WRONG_VALUE']} "
        f"| {c['WRONG_PAGE']} | {c['WRONG_PERIOD']} | {c['WRONG_SCALE_SIGN']} | {c['MISSING']} "
        f"| **{_pct(recall(total))}** | **{_pct(precision(total))}** | {blank_hits} |"
    )
    flagged, wrong_shown = flag_coverage(total)
    lines += [
        "",
        f"Wrong values shown in the asked slot: {wrong_shown}; of these, carrying a doubt flag: {flagged}.",
    ]
    by_key: dict[str, dict[str, int]] = {}
    for o in total:
        if o.outcome != "CORRECT":
            by_key.setdefault(o.row.key, {}).setdefault(o.outcome, 0)
            by_key[o.row.key][o.outcome] += 1
    lines += [
        "",
        "## Misses by field and type",
        "",
        "| Field | Misses | Types |",
        "|---|---|---|",
    ]
    for key, kinds in sorted(by_key.items(), key=lambda kv: -sum(kv[1].values())):
        lines.append(
            f"| {key} | {sum(kinds.values())} | {', '.join(f'{k} {v}' for k, v in sorted(kinds.items()))} |"
        )
    lines += ["", "## Not correct (row level)", ""]
    for name, outcomes, blanks in per_doc:
        lines += [
            f"- {name}: {o.row.key} {o.row.period} = {o.row.value}: {o.outcome}"
            for o in outcomes
            if o.outcome != "CORRECT"
        ]
        lines += [f"- {name}: value shown on a blank field: {b}" for b in blanks]
    return "\n".join(lines) + "\n"


class _AiRun:
    """AI-assisted scoring: rules first, then the AI fallback reader on what the rules left empty."""

    def __init__(self) -> None:
        self.docs: list[tuple[str, int, int, int, int, Decimal]] = []

    @classmethod
    def start(cls, env_file: Path) -> _AiRun:
        from app.config import load_dotenv_if_present

        load_dotenv_if_present(env_file)
        return cls()

    def apply(
        self, pdf: Path, candidates: Sequence[ExtractedCandidate]
    ) -> tuple[ExtractedCandidate, ...]:
        import hashlib

        from app.llm.contracts import Role
        from app.llm.factory import router_from_env
        from app.reading.ai_fallback import (
            FallbackCache,
            FallbackSettings,
            SpendLedger,
            run_ai_fallback,
        )
        from app.reading.pdf import PdfFile

        with PdfFile(pdf) as handle:
            texts = handle.all_text()
        outcome = run_ai_fallback(
            candidates,
            texts,
            doc_sha256=hashlib.sha256(pdf.read_bytes()).hexdigest(),
            router=router_from_env(Role.EXTRACTION),
            cache=FallbackCache(AI_CACHE / "answers"),
            settings=FallbackSettings.from_env(),
            ledger=SpendLedger(AI_CACHE / "spend.json"),
        )
        self.docs.append(
            (
                pdf.name,
                outcome.calls,
                outcome.cache_hits,
                outcome.accepted,
                outcome.rejected,
                outcome.cost_usd,
            )
        )
        if outcome.stopped not in (None, "DETERMINISTIC"):
            print(f"{pdf.name}: AI stopped ({outcome.stopped})", flush=True)
        elif outcome.stopped == "DETERMINISTIC":
            print(f"{pdf.name}: AI off, deterministic only", flush=True)
        return outcome.candidates

    def summary(
        self, per_doc: Sequence[tuple[str, Sequence[Outcome], list[str]]]
    ) -> str:
        from app.reading.ai_fallback import AI_FLAG

        cost = sum((d[5] for d in self.docs), Decimal("0"))
        ai_shown = [
            o
            for _, outs, _ in per_doc
            for o in outs
            if any(AI_FLAG in c.flags for c in o.shown)
        ]
        ai_right = sum(o.outcome == "CORRECT" for o in ai_shown)
        lines = [
            "",
            "## AI fallback reader (this run)",
            "",
            "| Document | AI calls | Cache hits | Verified and added | Rejected by code | Cost (USD) |",
            "|---|---|---|---|---|---|",
        ]
        lines += [
            f"| {n} | {c} | {h} | {a} | {r} | {k:.4f} |"
            for n, c, h, a, r, k in self.docs
        ]
        count = max(len(self.docs), 1)
        lines += [
            "",
            f"Total cost of new AI calls this run: {cost:.4f} USD; per document: "
            f"{(cost / count):.4f} USD (cached answers cost nothing).",
            f"Keyed rows where an AI-assisted value was shown: {len(ai_shown)}; correct: {ai_right}.",
            "Every AI value is labelled AI_ASSISTED_VERIFIED for the reviewer; none is auto-approved.",
        ]
        return "\n".join(lines) + "\n"


def main(argv: Sequence[str] | None = None) -> int:
    from app.reading.pipeline import read_text_layer

    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=Path, default=None)
    parser.add_argument(
        "--split",
        choices=(
            "train",
            "dev",
            "all",
            "dev2",
            "pool",
            "reserve",
            "unseen_w6",
            "w6dev",
            "unseen_w7",
            "w7dev",
            "unseen_w8",
            "w8dev",
            "unseen_w9",
            "w9dev",
        ),
        default="all",
        help="pool = train + dev + dev2 (all development documents)",
    )
    parser.add_argument(
        "--docs", default="", help="comma-separated file stems to keep (folds)"
    )
    parser.add_argument(
        "--diag", type=Path, default=None, help="write row-level JSON lines here"
    )
    parser.add_argument("--title", default="")
    parser.add_argument(
        "--cache", type=Path, default=None, help="reuse raw page reads from this folder"
    )
    parser.add_argument(
        "--holdout", action="store_true", help="score the sealed hold-out once"
    )
    parser.add_argument(
        "--sealed-w5",
        action="store_true",
        help="score the wave-5 sealed set once (datasets/SEALED_W5.yaml); refuses to run twice",
    )
    parser.add_argument(
        "--ai",
        action="store_true",
        help="AI-assisted mode: the AI fallback reader (ADR-0055) fills empty mandatory fields",
    )
    parser.add_argument(
        "--env-file",
        type=Path,
        default=ROOT / ".env",
        help="settings file (LLM_*; key never printed)",
    )
    args = parser.parse_args(argv)
    if args.cache:
        sys.path.insert(0, str(ROOT / "eval" / "extract"))
        from read_cache import install

        install(args.cache)
    if args.sealed_w5 and SEALED_W5_REPORT.exists():
        print(
            f"refused: the wave-5 sealed set was already scored once ({SEALED_W5_REPORT.name})"
        )
        return 2
    aliases = load_key_aliases()
    paths = gold_paths(args.split, args.holdout, args.sealed_w5)
    once = once_report(args.split, args.ai)
    if once is not None and once.exists() and not args.docs:
        print(f"refused: the {args.split} set was already scored once ({once.name})")
        return 2
    if args.split == "unseen_w6":
        from eval.extract.rules_hash import locked_hash, rules_hash

        frozen = locked_hash(UNSEEN_W6_SET)
        if frozen is None or frozen != rules_hash():
            print(
                "refused: UNSEEN_W6 is not locked, or the rules changed since it was locked"
            )
            return 2
    locked_sets = {
        "unseen_w7": (UNSEEN_W7_SET, UNSEEN_W7_DIR),
        "unseen_w8": (UNSEEN_W8_SET, UNSEEN_W8_DIR),
        "unseen_w9": (UNSEEN_W9_SET, UNSEEN_W9_DIR),
    }
    if args.split in locked_sets:
        refusal = lock_refusal(args.split, *locked_sets[args.split])
        if refusal:
            print(refusal)
            return 2
    ai_run = _AiRun.start(args.env_file) if args.ai else None
    keep = {s.strip() for s in args.docs.split(",") if s.strip()}
    per_doc: list[tuple[str, Sequence[Outcome], list[str]]] = []
    diag_lines: list[str] = []
    for path in paths:
        if keep and path.stem not in keep:
            continue
        directory = path.parent
        rows = load_gold(path)
        pdf = _find_pdf(rows[0].document)
        candidates = read_text_layer(pdf).candidates
        if ai_run is not None:
            candidates = ai_run.apply(pdf, candidates)
        outcomes = score_document(rows, candidates, aliases)
        blanks = shown_on_blank(
            load_blanks(directory / "blanks" / path.name), candidates, aliases
        )
        per_doc.append((rows[0].document, outcomes, blanks))
        diag_lines += [diag_line(o) for o in outcomes]
        print(rows[0].document, counts(outcomes), flush=True)
    label = args.title or (
        "wave-5 sealed set (scored once)"
        if args.sealed_w5
        else "sealed hold-out" if args.holdout else args.split.upper()
    )
    mode = (
        "AI-assisted (AI fallback reader, code-verified)"
        if args.ai
        else "deterministic (rules only)"
    )
    text = render(
        f"Accuracy against verified answers: {label}",
        f"Set: {label}. Mode: {mode}. Rows are the keyed fields only (not all 25), so the "
        "denominator is the rows shown below.",
        per_doc,
    )
    if ai_run is not None:
        text += ai_run.summary(per_doc)
    if args.sealed_w5:
        SEALED_W5_REPORT.write_text(text, encoding="utf-8")
    if once is not None and not keep:
        once.write_text(text, encoding="utf-8")
    if args.diag:
        args.diag.write_text("\n".join(diag_lines) + "\n", encoding="utf-8")
    if args.out:
        args.out.write_text(text, encoding="utf-8")
    print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
