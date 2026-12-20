"""The five output records of the brief (section 5), exported as one JSON file per deal (R25).

Field lists follow the brief's "Output object / Required components" table. A value that is
not known is written as "Not available"; nothing is invented.
"""

from __future__ import annotations

import json
from collections.abc import Mapping, Sequence
from decimal import Decimal
from pathlib import Path

from app.outputs.note import PLACEHOLDER, Claim, NoteTemplate, render_placeholder

NOT_AVAILABLE = "Not available"
RECORD_FIELDS: dict[str, tuple[str, ...]] = {
    "extracted_field_records": (
        "field_name",
        "value",
        "unit",
        "period",
        "source_file",
        "page_or_section",
        "confidence",
        "validation_status",
    ),
    "calculated_metric_records": (
        "metric",
        "result",
        "formula",
        "inputs",
        "period",
        "unit",
        "exception_status",
    ),
    "compliance_test_records": (
        "rule",
        "policy_clause",
        "threshold",
        "actual_value",
        "status",
        "reviewer_note",
    ),
    "ic_note_sections": (
        "section_name",
        "verified_facts",
        "calculated_facts",
        "narrative",
        "sources",
        "reviewer_status",
    ),
    "audit_events": (
        "action",
        "actor",
        "timestamp",
        "before_value",
        "after_value",
        "reason",
        "version",
    ),
}
_FACT_BADGES = {"FACT", "VERIFIED FACT"}
_CALC_BADGES = {"CALC", "SYSTEM CALCULATION"}


def text(value: object) -> object:
    """JSON-safe value: Decimal as exact text, empty or missing as "Not available"."""
    if value is None or value == "":
        return NOT_AVAILABLE
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, Mapping):
        return {str(key): text(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [text(item) for item in value]
    return value


def record(kind: str, **values: object) -> dict[str, object]:
    fields = RECORD_FIELDS[kind]
    if set(values) != set(fields):
        raise ValueError(f"{kind} needs exactly {fields}")
    return {name: text(values[name]) for name in fields}


def _citation(claim: Claim) -> str:
    return f"{claim.file_name}, PDF page {claim.pdf_page_index}, printed {claim.printed_page}"


def note_section_records(
    template: NoteTemplate,
    claims: Mapping[str, Claim],
    reviewer_status: Mapping[str, str],
) -> list[dict[str, object]]:
    rows: list[dict[str, object]] = []
    for section in template.sections:
        keys = [
            *PLACEHOLDER.findall(" ".join(section.blocks)),
            *(key for _, key in section.table),
        ]
        used = [claims[key] for key in dict.fromkeys(keys) if key in claims]
        facts = [claim.key for claim in used if claim.badge in _FACT_BADGES]
        calcs = [claim.key for claim in used if claim.badge in _CALC_BADGES]
        narrative = " ".join(render_placeholder(block, claims) for block in section.blocks)
        rows.append(
            record(
                "ic_note_sections",
                section_name=section.title,
                verified_facts=facts,
                calculated_facts=calcs,
                narrative=narrative,
                sources=sorted({_citation(claim) for claim in used}),
                reviewer_status=reviewer_status.get(section.title, "DRAFT"),
            )
        )
    return rows


def validate_schema_records(document: Mapping[str, object]) -> None:
    for kind, fields in RECORD_FIELDS.items():
        items = document.get(kind)
        if not isinstance(items, Sequence):
            raise ValueError(f"Missing record list: {kind}")
        for item in items:
            if not isinstance(item, Mapping) or tuple(item) != fields:
                raise ValueError(f"{kind} record does not have every field: {item}")


def save_schema_records(
    path: Path,
    *,
    deal_id: str,
    built_from_state_hash: str,
    records: Mapping[str, Sequence[Mapping[str, object]]],
) -> None:
    document: dict[str, object] = {
        "deal_id": deal_id,
        "built_from_state_hash": built_from_state_hash,
        "record_fields": {kind: list(fields) for kind, fields in RECORD_FIELDS.items()},
        **{kind: [dict(item) for item in records.get(kind, ())] for kind in RECORD_FIELDS},
    }
    validate_schema_records(document)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(document, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
