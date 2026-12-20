"""Score the P3.2 text-fact rules (issuer and offer fields) against the DRAFT gold file.

The gold file is an unverified draft. Every gold row not in the financial statements is scored;
rows with no rule are reported as NO_RULE (a miss, with the reason). Writes reports/bench/extract_facts.json.
"""

# ruff: noqa: E501

from __future__ import annotations

import csv
import json
import os
import re
import sys
from collections.abc import Sequence
from datetime import date
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))

from app.extract.facts import RULES, extract_facts  # noqa: E402
from app.extract.facts_common import Fact  # noqa: E402
from app.extract.facts_offer import OFFER_KEYS  # noqa: E402
from app.extract.facts_structural import STRUCTURAL_KEYS  # noqa: E402
from app.extract.facts_tables import TABLE_KEYS  # noqa: E402
from app.extract.facts_text import TEXT_RULES  # noqa: E402
from app.extract.prediction_export import (
    build_fact_predictions,
    write_predictions_file,
)  # noqa: E402
from app.extract.scoring import gold_period_end  # noqa: E402
from app.reading.pdf import PdfFile  # noqa: E402
from app.reading.plumber_words import PlumberWords  # noqa: E402

GOLD = ROOT / "eval" / "gold" / "tonbo_rhp_gold_draft.csv"
KEY_MAP = ROOT / "fields" / "gold_key_map.yaml"
PDF = Path(
    os.environ.get("AURA_TONBO_PDF")
    or ROOT / "samples" / "tonbo_imaging" / "Tonbo_RHP_2026-10_BSE.pdf"
)
OUT = ROOT / "reports" / "bench" / "extract_facts.json"
PRED_OUT = ROOT / "reports" / "bench" / "predictions_tonbo.json"
SKIP_PREFIXES = ("fin.", "bs.", "cf.")
DRAFT_NOTE = (
    "The gold file is an unverified draft (DRAFT_UNVERIFIED on every row). These hit rates are "
    "against that draft, not a final accuracy number. Rules were written with sight of the Tonbo text."
)


def _is_hit(status: str, value: str | None, gold: str) -> bool:
    if status == "NOT_DISCLOSED":
        return gold.startswith("NOT_DISCLOSED")
    return value == gold


def _norm_key(key: str) -> str:
    """Case, spacing and footnote marks ignored in the subject only; nothing else is relaxed."""
    return re.sub(r"[\s^%$@#*]+", " ", key).strip().lower()


def _load_key_map(path: Path = KEY_MAP) -> dict[str, str]:
    if not path.is_file():
        return {}
    mapped = yaml.safe_load(path.read_text(encoding="utf-8")).get("mapped", {})
    return {
        str(k): str(v["dictionary_key"])
        for k, v in mapped.items()
        if "dictionary_key" in v
    }


def _period_end(label: str) -> date | None:
    text = label.strip()
    if not text:
        return None
    try:
        return date.fromisoformat(text)
    except ValueError:
        return gold_period_end(text)


_PEER_KEY = re.compile(r"^peer\.([a-z0-9_]+)\.pe$")


def _resolve_peer(key: str, extracted: Sequence[Fact]) -> tuple[str, bool] | None:
    """Peer P/E rows: the peer rule reads each name as printed, so every such row has a rule.

    A gold row may carry a short form of the printed name. It matches when it is a whole-word
    prefix of exactly one printed name; two candidates, or a partial word, never match.
    """
    wanted = _PEER_KEY.match(key)
    if wanted is None:
        return None
    printed = [f.key for f in extracted if _PEER_KEY.match(f.key)]
    if key in printed:
        return key, True
    prefix = wanted.group(1) + "_"
    partial = [k for k in printed if k[len("peer.") :].startswith(prefix)]
    return (partial[0] if len(partial) == 1 else key), True


_PAREN_ALIAS = re.compile(r"^(?P<name>.*?)\s*\((?P<alias>[^()]+)\)\s*$")


def _alnum(text: str) -> str:
    return re.sub(r"[^0-9a-z]+", "", text.lower())


def _resolve_subject(key: str, extracted: Sequence[Fact]) -> str | None:
    """A bracketed subject that the document prints in another form.

    Tried in order, each only when exactly one printed subject of the same field matches:
    the same letters and digits (punctuation and spacing ignored); the alias in a closing
    parenthesis of the gold subject; the gold subject without that parenthesis. Returns the
    printed key, or None when no unique match exists.
    """
    base, bracket, rest = key.partition("[")
    if not bracket:
        return None
    subject = rest.rstrip("]")
    printed = {
        f.key: f.key.partition("[")[2].rstrip("]")
        for f in extracted
        if f.key.partition("[")[0] == base
    }
    wanted = [subject]
    paren = _PAREN_ALIAS.match(subject)
    if paren:
        wanted += [paren.group("alias"), paren.group("name")]
    for candidate in wanted:
        hits = [k for k, sub in printed.items() if _alnum(sub) == _alnum(candidate)]
        if len(hits) == 1:
            return hits[0]
    return None


def _resolve_lookup_key(
    key: str,
    period: str,
    rule_keys: set[str],
    key_map: dict[str, str],
) -> tuple[str, bool]:
    """Return (lookup_key, has_rule) resolving dictionary-mapped periodic keys when unruled."""
    base = key.split("[", 1)[0]
    if base in rule_keys:
        return key, True
    mapped = key_map.get(base)
    if mapped and mapped in rule_keys:
        end = _period_end(period)
        if end is not None:
            return f"{mapped}[{end.isoformat()}]", True
        return mapped, True
    return key, False


def evaluate_rows(
    rows: Sequence[dict[str, str]],
    extracted: Sequence[Fact],
    key_map: dict[str, str] | None = None,
) -> dict[str, Any]:
    resolved_map = _load_key_map() if key_map is None else key_map
    facts = {_norm_key(f.key): f for f in extracted}
    base_values: dict[str, set[str]] = {}
    for f in facts.values():
        base_values.setdefault(f.key.split("[", 1)[0], set()).add(str(f.value))
    rule_keys = (
        {rule[0] for rule in [*RULES, *TEXT_RULES]}
        | set(TABLE_KEYS)
        | set(STRUCTURAL_KEYS)
        | set(OFFER_KEYS)
    )
    hits = hits_ci = value_present = 0
    misses: list[dict[str, Any]] = []
    gold_pages_by_norm_key: dict[str, int] = {}
    page_by_id: dict[str, dict[str, Any]] = {}
    for r in rows:
        key = r["key"]
        base = key.split("[", 1)[0]
        peer = _resolve_peer(key, extracted)
        lookup_key, has_rule = peer or _resolve_lookup_key(
            key, r.get("period", ""), rule_keys, resolved_map
        )
        norm_lookup = _norm_key(lookup_key)
        fact = facts.get(norm_lookup)
        if fact is None and has_rule and not peer:
            alias = _resolve_subject(lookup_key, extracted)
            if alias is not None:
                norm_lookup = _norm_key(alias)
                fact = facts.get(norm_lookup)
        gold_page = int(r["pdf_page_index0"])
        gold_pages_by_norm_key.setdefault(norm_lookup, gold_page)
        got_page = fact.page_index if fact is not None else None
        page_by_id[r["id"]] = {
            "key": key,
            "got": got_page,
            "gold": gold_page,
            "agrees": got_page == gold_page,
        }
        if not has_rule:
            reason, got = "NO_RULE", ""
        elif fact is None:
            reason, got = (
                "SUBJECT_NOT_FOUND" if base in TABLE_KEYS or peer else "NOT_FOUND"
            ), ""
            value_present += r["value"] in base_values.get(base, set())
        elif _is_hit(fact.status, fact.value, r["value"]):
            hits += 1
            continue
        else:
            reason, got = "VALUE_DIFFERS", f"{fact.status}: {fact.value}"
            hits_ci += str(fact.value).lower() == r["value"].lower()
        misses.append(
            {
                "id": r["id"],
                "key": key,
                "gold": r["value"][:80],
                "got": got,
                "gold_page": gold_page,
                "reason": reason,
            }
        )
    by_reason: dict[str, int] = {}
    for m in misses:
        by_reason[m["reason"]] = by_reason.get(m["reason"], 0) + 1
    return {
        "gold_status": DRAFT_NOTE,
        "gold_rows": len(rows),
        "hits": hits,
        "hit_rate": f"{hits}/{len(rows)}",
        "also_equal_if_case_ignored": hits_ci,
        "table_rows_whose_value_was_extracted_under_another_subject": value_present,
        "rules": sorted(rule_keys),
        "not_disclosed": sorted(
            k for k, f in facts.items() if f.status == "NOT_DISCLOSED"
        ),
        "page_agrees_with_gold": {
            k: [f.page_index, gold_pages_by_norm_key.get(k)] for k, f in facts.items()
        },
        "page_agrees_with_gold_by_id": page_by_id,
        "misses_by_reason": by_reason,
        "misses": misses,
    }


def main() -> None:
    gold_path = Path(sys.argv[1]) if len(sys.argv) > 1 else GOLD
    pdf_path = Path(sys.argv[2]) if len(sys.argv) > 2 else PDF
    with gold_path.open(encoding="utf-8-sig", newline="") as handle:
        rows = [
            r for r in csv.DictReader(handle) if not r["key"].startswith(SKIP_PREFIXES)
        ]
    with PdfFile(pdf_path) as pdf, PlumberWords(pdf_path) as words:
        extracted = extract_facts(pdf.all_text(), words.words)
    report = evaluate_rows(rows, extracted)
    OUT.write_text(json.dumps(report, indent=1, ensure_ascii=False), encoding="utf-8")
    write_predictions_file(PRED_OUT, build_fact_predictions(rows, extracted))
    print(DRAFT_NOTE)
    print(
        report["hit_rate"],
        report["misses_by_reason"],
        "case-only:",
        report["also_equal_if_case_ignored"],
        "value under other subject:",
        report["table_rows_whose_value_was_extracted_under_another_subject"],
    )


if __name__ == "__main__":
    main()
