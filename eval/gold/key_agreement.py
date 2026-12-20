"""Two-reviewer answer keys (ADR-0056): keep a key row only when reviewer A and reviewer B agree.

Reviewer A: the spec written from page text (eval/gold/specs_<set>/<stem>.txt), anchored by the
builder. Reviewer B: LLM_MODEL_JUDGE, blind (eval/gold/judge_<set>/<stem>.json, eval/gold/blind_judge.py).
A row is AGREED when B printed the same value for the same key and period (commas, brackets and case
ignored; a two-value conflict row agrees when B gave either value). Agreed rows go to a filtered spec
that the builder anchors on the page; a row the builder cannot anchor is dropped there. Everything
else (different value, B silent, B-only values) is listed in reports/key_disputes.md for a person.
Blank and not-in-type lines are kept from A (B is not asked about blanks).

Run from backend/:  PYTHONPATH=. python ../eval/gold/key_agreement.py --set w7
AI review (two independent reviewers), not a bank person.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))

REVIEWER = "AI review (two independent reviewers), not a bank person"


@dataclass(frozen=True)
class SpecRow:
    kind: str
    key: str
    period: str
    values: tuple[str, ...]
    line: str


def number(text: str) -> Decimal | None:
    raw = str(text).strip().replace(",", "").replace("₹", "").strip()
    negative = raw.startswith("(") and raw.endswith(")") or raw.startswith("-")
    raw = raw.strip("()-").strip()
    try:
        value = Decimal(raw)
    except InvalidOperation:
        return None
    return -value if negative else value


def name(text: str) -> str:
    return " ".join(re.sub(r"[^a-z0-9]+", " ", str(text).lower()).split())


_SHARE_COUNT = re.compile(r"(\d[\d,]*)\*?\s*(?:Equity|equity|EQUITY)|(?i:up\s*to)\s+(\d[\d,]*)\b")
MIN_SHARE_COUNT = Decimal(1000)  # a face value (Rs 1, 2, 10) is never a share count


def share_counts(text: str) -> set[Decimal]:
    """Share counts printed in a sentence ('Up to 5,00,400 Equity Shares'): format, not value, tolerance."""
    out = set()
    for match in _SHARE_COUNT.finditer(str(text)):
        value = number(match.group(1) or match.group(2))
        if value is not None and value >= MIN_SHARE_COUNT:
            out.add(value)
    return out


_MILLION_WORD = re.compile(r"\s*million\s*$", re.I)


def unit_of(row: SpecRow) -> str:
    """The unit column of a spec line (fact: 5th field, conflict: 6th, static: 4th)."""
    parts = [p.strip() for p in row.line.split(" :: ")]
    index = {"fact": 4, "conflict": 5, "static": 3}.get(row.kind)
    return parts[index] if index is not None and len(parts) > index else ""


def same(a: str, b: str, key: str = "", unit: str = "") -> bool:
    if unit == "INR_MILLION":  # "Rs 87,087.90 million" is the key's own unit written out: format only
        b = _MILLION_WORD.sub("", str(b))
    na, nb = number(a), number(b)
    if na is not None and nb is not None:
        return na == nb
    if key.endswith("_shares") and na is not None and na in share_counts(b):
        return True
    return bool(name(a)) and name(a) == name(b)


def parse_spec(path: Path) -> list[SpecRow]:
    rows = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip() or line.startswith("#"):
            continue
        kind, *rest = [p.strip() for p in line.split(" :: ")]
        if kind == "static":
            rows.append(SpecRow(kind, rest[0], "STATIC", (rest[1],), line))
        elif kind == "fact":
            rows.append(SpecRow(kind, rest[0], rest[1], (rest[2],), line))
        elif kind == "conflict":
            rows.append(SpecRow(kind, rest[0], rest[1], (rest[2], rest[3]), line))
        else:
            rows.append(SpecRow(kind, rest[0], "", (), line))
    return rows


def b_values(judge: dict, key: str, period: str) -> list[str]:
    out = []
    for row in judge.get("answers", {}).get(key, []):
        if not isinstance(row, dict):
            continue
        p = str(row.get("period_end") or "STATIC").strip() or "STATIC"
        if p.upper() == "STATIC" or key.startswith(("issue.", "issuer.")):
            p = "STATIC"
        if p == period:
            out.append(str(row.get("value", "")))
    return out


def compare(spec: list[SpecRow], judge: dict) -> tuple[list[SpecRow], list[str]]:
    """(rows to keep, dispute lines)."""
    keep: list[SpecRow] = []
    disputes: list[str] = []
    asked = set(judge.get("answers", {}))
    for row in spec:
        if row.kind in ("blank", "not_in_type"):
            keep.append(row)
            continue
        if row.key not in asked:
            disputes.append(f"| {row.key} | {row.period} | {' or '.join(row.values)} | not asked | B was not asked this field |")
            continue
        seen = b_values(judge, row.key, row.period)
        if any(same(v, b, row.key, unit_of(row)) for v in row.values for b in seen):
            keep.append(row)
        else:
            shown = "; ".join(seen) if seen else "nothing"
            disputes.append(f"| {row.key} | {row.period} | {' or '.join(row.values)} | {shown} | disagree |")
    a_slots = {(r.key, r.period) for r in spec}
    for key, rows in judge.get("answers", {}).items():
        for brow in rows if isinstance(rows, list) else []:
            if not isinstance(brow, dict):
                continue
            period = "STATIC" if key.startswith(("issue.", "issuer.")) else str(brow.get("period_end") or "")
            value = str(brow.get("value") or "")
            repeats_a = any(r.key == key and any(same(v, value, key, unit_of(r)) for v in r.values) for r in spec)
            if (key, period) not in a_slots and value and not repeats_a:
                disputes.append(f"| {key} | {period} | (A wrote nothing) | {value} | B only |")
    return keep, disputes


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--set", required=True)
    args = parser.parse_args()
    from build_verified_w5 import build  # noqa: PLC0415
    import build_verified_w5 as w5  # noqa: PLC0415

    w5.REVIEWER = REVIEWER
    specs = ROOT / "eval" / "gold" / f"specs_{args.set}"
    judges = ROOT / "eval" / "gold" / f"judge_{args.set}"
    agreed_dir = ROOT / "eval" / "gold" / f"specs_{args.set}_agreed"
    out = ROOT / "eval" / "gold" / f"verified_unseen_{args.set}"
    agreed_dir.mkdir(parents=True, exist_ok=True)
    report = [
        f"# Answer-key disputes: {args.set.upper()}",
        "",
        f"{REVIEWER}. Reviewer A wrote values from page text; reviewer B (LLM_MODEL_JUDGE) wrote its own",
        "values blind, from page text only, before any reader output existed. Only rows where both agree",
        "and the builder anchors the value on its page are in the answer key. The rows below need a person.",
        "",
    ]
    total_a = total_agreed = total_anchored = 0
    for spec_path in sorted(specs.glob("*.txt")):
        judge_path = judges / f"{spec_path.stem}.json"
        if not judge_path.exists():
            print(f"no reviewer B answers for {spec_path.stem}")
            return 1
        spec = parse_spec(spec_path)
        keep, disputes = compare(spec, json.loads(judge_path.read_text(encoding="utf-8")))
        header = [ln for ln in spec_path.read_text(encoding="utf-8").splitlines() if ln.startswith("#")]
        agreed = agreed_dir / spec_path.name
        agreed.write_text("\n".join([*header, *(r.line for r in keep)]) + "\n", encoding="utf-8")
        written, failed = build(agreed, out)
        valued_a = sum(r.kind not in ("blank", "not_in_type") for r in spec)
        valued_keep = sum(r.kind not in ("blank", "not_in_type") for r in keep)
        total_a += valued_a
        total_agreed += valued_keep
        total_anchored += valued_keep - failed
        report += [
            f"## {spec_path.stem}",
            "",
            f"Reviewer A rows: {valued_a}; agreed with B: {valued_keep}; not anchored by the builder: {failed}.",
            "",
        ]
        if disputes:
            report += ["| Key | Period | Reviewer A | Reviewer B | Why |", "|---|---|---|---|---|", *disputes, ""]
    rate = (Decimal(total_agreed) / Decimal(total_a) * 100) if total_a else Decimal(0)
    report[6:6] = [
        f"**Agreement: {total_agreed} of {total_a} reviewer-A rows ({rate:.1f}%) agreed with reviewer B; "
        f"{total_anchored} agreed rows anchored on their page are the answer key.**",
        "",
    ]
    target = ROOT / "reports" / f"key_disputes_{args.set}.md"
    target.write_text("\n".join(report) + "\n", encoding="utf-8")
    print(report[6])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
