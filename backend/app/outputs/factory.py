"""Pure output records, exact cross-checks and deterministic build-state hash."""

from __future__ import annotations

import csv
import hashlib
import json
from collections.abc import Mapping
from dataclasses import dataclass
from decimal import Decimal
from html import escape
from pathlib import Path

from openpyxl import Workbook
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate

from app.outputs.excel import ExcelBuild, save_workbook
from app.outputs.note import NoteBuild
from app.outputs.reproducible import normalise_ooxml
from app.outputs.twin import TwinMismatch, _xml_decimal, verify_workbook
from app.readiness.gates import ExceptionRecord

AUDIT_KINDS = (
    "Extracted Field Record",
    "Calculated Metric Record",
    "Compliance Test Record",
    "IC Note Section",
    "Audit Event",
)
AUDIT_EXPORT_COLUMNS = (
    "source_file",
    "page_or_section",
    "original_value",
    "revised_value",
    "reviewer",
    "reason",
    "timestamp",
    "version",
)


@dataclass(frozen=True)
class BuildState:
    accepted_values: Mapping[str, Decimal]
    policy_pack_digest: str
    formula_versions: Mapping[str, str]
    template_version: str
    model_version: str
    prompt_version: str

    def __post_init__(self) -> None:
        if not all(
            isinstance(value, Decimal) and value.is_finite()
            for value in self.accepted_values.values()
        ):
            raise TypeError("Accepted values must be finite Decimal")


def state_hash(state: BuildState) -> str:
    payload = {
        "accepted_values": {key: str(value) for key, value in state.accepted_values.items()},
        "policy_pack_digest": state.policy_pack_digest,
        "formula_versions": dict(state.formula_versions),
        "template_version": state.template_version,
        "model_version": state.model_version,
        "prompt_version": state.prompt_version,
    }
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class ExceptionReport:
    records: tuple[ExceptionRecord, ...]
    built_from_state_hash: str
    workbook: Workbook


def build_exception_report(
    records: tuple[ExceptionRecord, ...], built_from_state_hash: str
) -> ExceptionReport:
    book = Workbook()
    sheet = book.active
    sheet.title = "Exceptions"
    sheet.append((built_from_state_hash,))
    sheet.append(("Exception Report",))
    sheet.append(
        (
            "ID",
            "Type",
            "Field",
            "Detail",
            "Source",
            "Page",
            "Severity",
            "Owner",
            "Status",
        )
    )
    for index, record in enumerate(records, start=1):
        sheet.append(
            (
                f"exception-{index}",
                record.category,
                record.field_key,
                f"{record.code}: {record.action}",
                record.ref,
                record.pdf_page_index,
                record.severity,
                record.owner,
                record.status,
            )
        )
    return ExceptionReport(records, built_from_state_hash, book)


def save_exception_report(report: ExceptionReport, xlsx_path: Path, pdf_path: Path) -> None:
    xlsx_path.parent.mkdir(parents=True, exist_ok=True)
    pdf_path.parent.mkdir(parents=True, exist_ok=True)
    report.workbook.save(xlsx_path)
    normalise_ooxml(xlsx_path)
    styles = getSampleStyleSheet()
    story: list[object] = [Paragraph("Exception Report", styles["Heading1"])]
    story.append(Paragraph("State: " + report.built_from_state_hash, styles["BodyText"]))
    for index, record in enumerate(report.records, start=1):
        text = (
            f"exception-{index} | {record.category} | {record.field_key} | "
            f"{record.code}: {record.action} | {record.ref} | {record.pdf_page_index} | "
            f"{record.severity} | {record.owner} | {record.status}"
        )
        story.append(Paragraph(escape(text), styles["BodyText"]))
    SimpleDocTemplate(
        str(pdf_path), pagesize=A4, subject=report.built_from_state_hash, invariant=1
    ).build(story)


@dataclass(frozen=True)
class AuditRecord:
    kind: str
    ref: str
    payload: Mapping[str, object]

    def __post_init__(self) -> None:
        if self.kind not in AUDIT_KINDS or not self.ref:
            raise ValueError("Invalid audit record")


@dataclass(frozen=True)
class AuditPack:
    records: tuple[AuditRecord, ...]
    built_from_state_hash: str
    workbook: Workbook


def _json_value(value: object) -> object:
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, dict):
        return {str(key): _json_value(item) for key, item in value.items()}
    if isinstance(value, (tuple, list)):
        return [_json_value(item) for item in value]
    return value


def change_side_value(
    side: Mapping[str, object],
    fallback: object,
    candidate_values: Mapping[str, str],
) -> object:
    """The value on one side of a change: stated directly, or behind its candidate id."""
    if "value" in side:
        return side["value"]
    candidate_id = side.get("candidate_id")
    if isinstance(candidate_id, str) and candidate_id in candidate_values:
        return candidate_values[candidate_id]
    if side and "candidate_id" in side and candidate_id is None:
        return "Not available"
    return fallback


def build_audit_pack(
    records: tuple[AuditRecord, ...],
    built_from_state_hash: str,
    candidate_values: Mapping[str, str] | None = None,
) -> AuditPack:
    """``candidate_values`` maps candidate ids to their values, so a correction that stores
    only candidate ids still shows the original and revised values in the export."""
    values = candidate_values or {}
    book = Workbook()
    book.remove(book.active)
    for kind in AUDIT_KINDS:
        sheet = book.create_sheet(kind)
        sheet.append((built_from_state_hash,))
        sheet.append(("Reference", "Payload JSON"))
        for record in records:
            if record.kind == kind:
                payload_json = json.dumps(
                    _json_value(dict(record.payload)),
                    sort_keys=True,
                    separators=(",", ":"),
                )
                sheet.append((record.ref, payload_json))
    export = book.create_sheet("Audit Export")
    export.append(AUDIT_EXPORT_COLUMNS)
    for record in records:
        record_payload = dict(record.payload)
        before_raw = record_payload.get("before_json")
        after_raw = record_payload.get("after_json")
        before: Mapping[str, object] = before_raw if isinstance(before_raw, Mapping) else {}
        after: Mapping[str, object] = after_raw if isinstance(after_raw, Mapping) else {}
        export.append(
            (
                record_payload.get("source_file", ""),
                record_payload.get(
                    "page_or_section",
                    record_payload.get("page", record_payload.get("section", record.kind)),
                ),
                _json_value(
                    change_side_value(before, record_payload.get("original_value", ""), values)
                ),
                _json_value(
                    change_side_value(after, record_payload.get("revised_value", ""), values)
                ),
                record_payload.get("reviewer", record_payload.get("actor_id", "")),
                record_payload.get("reason", ""),
                record_payload.get(
                    "timestamp",
                    record_payload.get("occurred_at", record_payload.get("created_at", "")),
                ),
                record_payload.get("version", after.get("version", "")),
            )
        )
    return AuditPack(records, built_from_state_hash, book)


def save_audit_pack(pack: AuditPack, xlsx_path: Path, json_path: Path) -> None:
    xlsx_path.parent.mkdir(parents=True, exist_ok=True)
    json_path.parent.mkdir(parents=True, exist_ok=True)
    pack.workbook.save(xlsx_path)
    normalise_ooxml(xlsx_path)
    data = {
        "built_from_state_hash": pack.built_from_state_hash,
        "records": [
            {
                "kind": item.kind,
                "ref": item.ref,
                "payload": _json_value(dict(item.payload)),
            }
            for item in pack.records
        ],
    }
    json_path.write_text(
        json.dumps(data, sort_keys=True, separators=(",", ":"), ensure_ascii=False),
        encoding="utf-8",
    )


def save_audit_csv(pack: AuditPack, csv_path: Path) -> None:
    csv_path.parent.mkdir(parents=True, exist_ok=True)
    sheet = pack.workbook["Audit Export"]
    with csv_path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerows(sheet.iter_rows(values_only=True))


class CrossOutputMismatch(ValueError):
    pass


@dataclass(frozen=True)
class CrossOutputResult:
    checked: tuple[str, ...]
    status: str = "PASS"


def cross_output_check(path: Path, build: ExcelBuild, note: NoteBuild) -> CrossOutputResult:
    try:
        verify_workbook(path, build)
    except TwinMismatch as exc:
        raise CrossOutputMismatch(str(exc)) from exc
    actual_paragraphs = {paragraph.text for paragraph in note.document.paragraphs}
    coverage = note.section_coverage_percent.quantize(Decimal("0.1"))
    expected_scorecard = f"[SYSTEM CALCULATION] Section coverage: {coverage}%"
    if expected_scorecard not in actual_paragraphs:
        raise CrossOutputMismatch("Note scorecard differs from measured section coverage")
    actual_table_values = {
        cell.text for table in note.document.tables for row in table.rows for cell in row.cells
    }
    for title, blocks, rows in note.rendered_sections:
        if title not in actual_paragraphs or any(
            block not in actual_paragraphs for block in blocks
        ):
            raise CrossOutputMismatch("Note text differs from rendered sections")
        if any(value not in actual_table_values for _, value in rows):
            raise CrossOutputMismatch("Note table differs from rendered sections")
    rendered_text = "\n".join((*actual_paragraphs, *actual_table_values))
    checked: list[str] = []
    for key, number in note.numeric_claims.items():
        if key in build.metric_cells:
            sheet, address = build.metric_cells[key]
            expected = build.expected[key]
            saved = _xml_decimal(path, build.workbook.sheetnames.index(sheet) + 1, address)
        elif key in build.input_cells:
            expected = build.inputs[key].value
            saved = _xml_decimal(
                path,
                build.workbook.sheetnames.index("Sources") + 1,
                build.input_cells[key],
            )
        else:
            raise CrossOutputMismatch(f"Unknown note number: {key}")
        if number != expected or saved != expected or str(number) not in rendered_text:
            raise CrossOutputMismatch(f"Number differs across outputs: {key}")
        checked.append(key)
    return CrossOutputResult(tuple(checked))


def save_working_verified(build: ExcelBuild, path: Path, state: BuildState) -> None:
    save_workbook(build, path)
    verify_workbook(path, build)
    sheet = build.workbook["Sources"]
    sheet["E1"] = "Formula Twin"
    sheet["E2"] = "PASS"
    sheet["F1"] = "built_from_state_hash"
    sheet["F2"] = state_hash(state)
    save_workbook(build, path)
    verify_workbook(path, build)
