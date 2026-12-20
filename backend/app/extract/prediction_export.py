"""Unified per-row prediction export matching CONTRACTS.md section 3 (A2).

Builds and merges `{"predictions": {<gold_row_id>: {...}}}` for financial candidates and facts
so `eval/scoring/ipo_scorer.py` scores value, unit, period, basis, page, cell and quote.
"""

from __future__ import annotations

import json
import re
from collections.abc import Mapping, Sequence
from datetime import date
from pathlib import Path
from typing import Any

import yaml

from app.extract.citation_pages import find_verbatim_row_quote
from app.extract.facts_common import NOT_DISCLOSED, Fact
from app.extract.financials import Candidate
from app.extract.scoring import gold_period_end

KEY_MAP_PATH = Path(__file__).resolve().parents[3] / "fields" / "gold_key_map.yaml"


def load_key_map(path: Path = KEY_MAP_PATH) -> dict[str, str]:
    """Load `gold_key -> dictionary_key` from gold_key_map.yaml."""
    if not path.is_file():
        return {}
    raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    mapped = raw.get("mapped", {})
    return {str(k): str(v["dictionary_key"]) for k, v in mapped.items() if "dictionary_key" in v}


def _norm_key(key: str) -> str:
    spaced = re.sub(r"[\s^%$@#*()]+", " ", key)
    return re.sub(r"\s*([\[\]])\s*", r"\1", spaced).strip().lower()


_ISO_DATE = re.compile(r"\b(\d{4}-\d{2}-\d{2})\b")


def _parse_period_end(label: str) -> date | None:
    text = label.strip()
    if not text:
        return None
    try:
        return date.fromisoformat(text)
    except ValueError:
        iso = _ISO_DATE.search(text)
        if iso:
            return date.fromisoformat(iso.group(1))
        return gold_period_end(text)


def _prediction_record(
    *,
    value: str,
    unit: str,
    period: str,
    basis: str,
    page: str,
    cell: str,
    status: str,
    quote: str,
) -> dict[str, str]:
    return {
        "value": value,
        "unit": unit,
        "period": period,
        "basis": basis,
        "page": page,
        "cell": cell,
        "status": status,
        "quote": quote,
    }


def is_auto_acceptable(candidate: Candidate) -> bool:
    """Return False when a candidate is from low-confidence OCR or lacks unit/basis/period."""
    blocked = {"LOW_OCR_CONFIDENCE", "UNIT_UNKNOWN", "BASIS_UNKNOWN", "PERIOD_UNKNOWN"}
    return not any(f.code in blocked for f in candidate.flags)


def build_financial_predictions(
    gold_rows: Sequence[Mapping[str, str]],
    candidates: Sequence[Candidate],
    key_map: Mapping[str, str] | None = None,
    page_texts: Sequence[str] | Mapping[int, str] | None = None,
    *,
    include_unprinted: bool = False,
) -> dict[str, dict[str, str]]:
    """Export per-row predictions for financial gold rows matched to Candidates."""
    resolved_map = load_key_map() if key_map is None else key_map
    by_exact: dict[tuple[str, date | None, int], Candidate] = {}
    by_dict: dict[tuple[str, date | None, int], Candidate] = {}
    for item in candidates:
        by_exact.setdefault((item.key, item.period_end, item.page_index), item)
        dict_key = resolved_map.get(item.key, item.key)
        by_dict.setdefault((dict_key, item.period_end, item.page_index), item)

    out: dict[str, dict[str, str]] = {}
    for row in gold_rows:
        row_id = row["id"].strip()
        key = row["key"].strip()
        page_str = row.get("pdf_page_index0", row.get("page", "")).strip()
        if not row_id or not page_str.isdigit():
            continue
        end = _parse_period_end(row.get("period", ""))
        page = int(page_str)
        cand = by_exact.get((key, end, page)) or by_dict.get((key, end, page))
        if cand is None:
            if include_unprinted:
                out[row_id] = _prediction_record(
                    value="NOT_DISCLOSED",
                    unit="",
                    period="" if end is None else end.isoformat(),
                    basis=row.get("basis", ""),
                    page=str(page),
                    cell="",
                    status="NOT_DISCLOSED",
                    quote="",
                )
            continue
        # A printed dash or "Nil" is a nil amount (the app stores NIL), not a blank disclosure.
        is_nil = cand.is_nil
        is_nd = cand.value is None and not is_nil
        if is_nd:
            status = "NOT_DISCLOSED"
        elif any(f.code == "LOW_OCR_CONFIDENCE" for f in cand.flags):
            status = "PROPOSED"
        else:
            status = "FOUND"
        page_txt: str | None = None
        if isinstance(page_texts, Mapping):
            page_txt = page_texts.get(cand.page_index)
        elif isinstance(page_texts, Sequence) and 0 <= cand.page_index < len(page_texts):
            page_txt = page_texts[cand.page_index]
        quote = find_verbatim_row_quote(cand.label, cand.raw, page_txt)
        out[row_id] = _prediction_record(
            value="NOT_DISCLOSED" if is_nd else ("NIL" if is_nil else str(cand.value)),
            unit="" if is_nd else cand.unit,
            period="" if is_nd else cand.period,
            basis=cand.basis,
            page=str(cand.page_index),
            cell=cand.cell,
            status=status,
            quote=quote,
        )
    return out


_NAME_WITH_ALIAS = re.compile(r"^(?P<base>[^\[]+)\[(?P<name>.+?)\s*\((?P<alias>[^()]+)\)\]$")


def _named_key_variants(key: str) -> list[str]:
    """`base[Name (Alias)]` also matches `base[Name]` and `base[Alias]` (same holder, same row)."""
    match = _NAME_WITH_ALIAS.match(key)
    if match is None:
        return [key]
    base, name, alias = match.group("base"), match.group("name"), match.group("alias")
    return [key, f"{base}[{name}]", f"{base}[{alias}]"]


def _resolve_fact(
    row: Mapping[str, str],
    by_key: Mapping[str, Fact],
    key_map: Mapping[str, str],
) -> Fact | None:
    key = row["key"].strip()
    for candidate in _named_key_variants(key):
        direct = by_key.get(_norm_key(candidate))
        if direct is not None:
            return direct
    base = key.split("[", 1)[0]
    mapped = key_map.get(base)
    if not mapped:
        return None
    end = _parse_period_end(row.get("period", ""))
    lookup = f"{mapped}[{end.isoformat()}]" if end is not None else mapped
    return by_key.get(_norm_key(lookup))


def build_fact_predictions(
    gold_rows: Sequence[Mapping[str, str]],
    facts: Sequence[Fact],
    key_map: Mapping[str, str] | None = None,
) -> dict[str, dict[str, str]]:
    """Export per-row predictions for non-financial gold rows matched to Facts."""
    resolved_map = load_key_map() if key_map is None else key_map
    by_key = {_norm_key(fact.key): fact for fact in facts}
    out: dict[str, dict[str, str]] = {}
    for row in gold_rows:
        row_id = row["id"].strip()
        if not row_id:
            continue
        fact = _resolve_fact(row, by_key, resolved_map)
        if fact is None:
            continue
        is_nd = fact.status == NOT_DISCLOSED or fact.value is None
        status = "NOT_DISCLOSED" if is_nd else "FOUND"
        out[row_id] = _prediction_record(
            value="NOT_DISCLOSED" if is_nd else str(fact.value),
            unit="" if is_nd else fact.unit,
            period=fact.period,
            basis=fact.basis,
            page=str(fact.page_index),
            cell=fact.cell,
            status=status,
            quote=fact.evidence,
        )
    return out


def write_predictions_file(path: Path, updates: Mapping[str, Mapping[str, str]]) -> dict[str, Any]:
    """Merge `updates` into a `{"predictions": {...}}` JSON file and write sorted output."""
    existing: dict[str, Any] = {}
    if path.is_file():
        loaded = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(loaded, dict) and isinstance(loaded.get("predictions"), dict):
            existing = dict(loaded["predictions"])
    existing.update({k: dict(v) for k, v in updates.items()})
    payload = {"predictions": {k: existing[k] for k in sorted(existing)}}
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=1, ensure_ascii=False), encoding="utf-8")
    return payload
