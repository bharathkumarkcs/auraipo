"""A19: bank mandatory field map, confidence basis mapping, and missing CRITICAL warnings."""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path

import yaml

from app.extract.field_dictionary import FieldDictionary

BANK_MAP_PATH = Path(__file__).resolve().parents[3] / "fields" / "bank_field_map.yaml"
KEY_ALIASES_PATH = Path(__file__).resolve().parents[3] / "fields" / "key_aliases.yaml"
REQUIRE_VALUES = frozenset({"all", "any"})
FOUND = "FOUND"
MISSING = "MISSING"
NOT_IN_DOCUMENT_TYPE = "NOT_IN_DOCUMENT_TYPE"  # this kind of document never holds the field
BLANK_IN_DOCUMENT = "BLANK_IN_DOCUMENT"  # the document prints the label with [●]

CONFIDENCE_BY_BASIS: dict[str, Decimal] = {
    "table_validation": Decimal("0.95"),
    "second_reader_agrees": Decimal("0.95"),
    "rule": Decimal("0.90"),
    "ai_assisted_verified": Decimal("0.70"),  # AI proposed, code found it printed (ADR-0055)
    "ai_only": Decimal("0.60"),
}


@dataclass(frozen=True)
class BankFieldMapping:
    bank_name: str
    dictionary_keys: tuple[str, ...]
    severity: str  # CRITICAL | NON_CRITICAL
    require: str = "all"  # all: every key must be read; any: one key is enough
    not_in_document_types: tuple[str, ...] = ()  # e.g. a DRHP has no price band


@dataclass(frozen=True)
class BankFieldStatus:
    """Coverage of one bank field in one document (counts only, no value): FOUND, MISSING,
    NOT_IN_DOCUMENT_TYPE or BLANK_IN_DOCUMENT."""

    bank_name: str
    severity: str
    status: str
    found_keys: tuple[str, ...]
    missing_keys: tuple[str, ...]


@dataclass(frozen=True)
class MissingCriticalFieldWarning:
    field_key: str
    bank_field: str
    severity: str = "CRITICAL"
    message: str = ""


def confidence_for_basis(basis: str) -> Decimal:
    """Return canonical Decimal confidence score for an extraction basis."""
    if basis not in CONFIDENCE_BY_BASIS:
        raise ValueError(f"unknown confidence basis: {basis!r}")
    return CONFIDENCE_BY_BASIS[basis]


def load_bank_field_map(path: Path = BANK_MAP_PATH) -> tuple[BankFieldMapping, ...]:
    raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    entries = []
    for item in raw.get("fields", []):
        severity = str(item.get("severity", "NON_CRITICAL")).upper()
        if severity not in {"CRITICAL", "NON_CRITICAL"}:
            raise ValueError(f"invalid severity {severity!r} for {item.get('bank_name')!r}")
        entries.append(
            BankFieldMapping(
                bank_name=str(item["bank_name"]),
                dictionary_keys=tuple(str(k) for k in item.get("dictionary_keys", [])),
                severity=severity,
                require=_require(item),
                not_in_document_types=tuple(
                    str(t).upper() for t in item.get("not_in_document_types", [])
                ),
            )
        )
    return tuple(entries)


def _require(item: dict[str, object]) -> str:
    require = str(item.get("require", "all")).lower()
    if require not in REQUIRE_VALUES:
        raise ValueError(f"invalid require {require!r} for {item.get('bank_name')!r}")
    return require


def load_key_aliases(path: Path = KEY_ALIASES_PATH) -> dict[str, str]:
    """Reader key -> dictionary key, for keys the reader names differently (same meaning only)."""
    raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    return {str(k): str(v["dictionary_key"]) for k, v in (raw.get("aliases") or {}).items()}


def resolve_keys(keys: Iterable[str], aliases: Mapping[str, str]) -> frozenset[str]:
    """Base keys (period suffix dropped) plus the dictionary key each one stands for."""
    base = {k.split("[", 1)[0] for k in keys}
    return frozenset(base | {aliases[k] for k in base if k in aliases})


def bank_field_coverage(
    found_keys: Iterable[str],
    *,
    blank_keys: Iterable[str] = (),
    document_type: str | None = None,
    mappings: Sequence[BankFieldMapping] | None = None,
    aliases: Mapping[str, str] | None = None,
) -> tuple[BankFieldStatus, ...]:
    """One status per bank field from the keys a document's reader FOUND. Never fills a value."""
    alias_map = load_key_aliases() if aliases is None else aliases
    present = resolve_keys(found_keys, alias_map)
    blank = resolve_keys(blank_keys, alias_map)
    doc_type = (document_type or "").upper()
    rows: list[BankFieldStatus] = []
    for entry in load_bank_field_map() if mappings is None else mappings:
        have = tuple(k for k in entry.dictionary_keys if k in present)
        lack = tuple(k for k in entry.dictionary_keys if k not in present)
        if _satisfied(entry, have, lack):
            status = FOUND
        elif doc_type and doc_type in entry.not_in_document_types:
            status = NOT_IN_DOCUMENT_TYPE
        elif any(k in blank for k in lack):
            status = BLANK_IN_DOCUMENT
        else:
            status = MISSING
        rows.append(BankFieldStatus(entry.bank_name, entry.severity, status, have, lack))
    return tuple(rows)


def _satisfied(entry: BankFieldMapping, have: Sequence[str], lack: Sequence[str]) -> bool:
    return bool(have) if entry.require == "any" else not lack


def unmapped_bank_fields(
    mappings: Sequence[BankFieldMapping], dictionary: FieldDictionary
) -> list[str]:
    """Return bank fields that either have zero mapped keys or reference keys not in dictionary."""
    missing: list[str] = []
    for entry in mappings:
        if not entry.dictionary_keys or any(k not in dictionary for k in entry.dictionary_keys):
            missing.append(entry.bank_name)
    return missing


def check_mandatory_fields(
    extracted_keys: Iterable[str],
    *,
    mappings: Sequence[BankFieldMapping] | None = None,
    aliases: Mapping[str, str] | None = None,
    document_types: Iterable[str] | None = None,
) -> list[MissingCriticalFieldWarning]:
    """Emit structured warnings for missing CRITICAL fields; never invent or fill values.

    No warning for a field when every document given is of a type that never holds it (for
    example the price band when the deal has only a DRHP)."""
    present = resolve_keys(extracted_keys, load_key_aliases() if aliases is None else aliases)
    resolved = load_bank_field_map() if mappings is None else mappings
    types = {t.upper() for t in document_types or ()}
    warnings: list[MissingCriticalFieldWarning] = []
    seen: set[str] = set()
    for entry in resolved:
        if entry.severity != "CRITICAL":
            continue
        have = tuple(k for k in entry.dictionary_keys if k in present)
        lack = tuple(k for k in entry.dictionary_keys if k not in present)
        if _satisfied(entry, have, lack):
            continue
        if types and types <= set(entry.not_in_document_types):
            continue
        for key in lack:
            if key not in seen:
                seen.add(key)
                warnings.append(
                    MissingCriticalFieldWarning(
                        field_key=key,
                        bank_field=entry.bank_name,
                        severity="CRITICAL",
                        message=f"Missing critical mandatory field '{entry.bank_name}' ({key})",
                    )
                )
    return warnings
