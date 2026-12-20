"""T-OUT-21..40: synthetic report, audit, state-hash and cross-output checks."""

import json
from decimal import Decimal
from pathlib import Path

import pytest
from app.outputs.excel import (
    ExcelBuild,
    MetricSpec,
    SourceInput,
    build_workbook,
    save_workbook,
)
from app.outputs.factory import (
    AuditRecord,
    BuildState,
    CrossOutputMismatch,
    build_audit_pack,
    build_exception_report,
    cross_output_check,
    save_audit_pack,
    save_exception_report,
    save_working_verified,
    state_hash,
)
from app.outputs.note import Claim, NoteBuild, build_note, load_template
from app.readiness.gates import ExceptionRecord
from openpyxl import load_workbook


def state(**changes: object) -> BuildState:
    values: dict[str, object] = dict(
        accepted_values={"price": Decimal("700")},
        policy_pack_digest="SYNTHETIC.pack",
        formula_versions={"FM-16": "annex-b-1"},
        template_version="1",
        model_version="deterministic",
        prompt_version="none",
    )
    values.update(changes)
    return BuildState(**values)  # type: ignore[arg-type]


def exception() -> ExceptionRecord:
    return ExceptionRecord(
        "MISSING",
        "SYNTHETIC.ref",
        "MISSING_INPUT",
        "SYNTHETIC.price",
        12,
        "Review source",
        "analyst",
        "HIGH",
    )


def working(path: Path) -> tuple[ExcelBuild, NoteBuild]:
    build = build_workbook(
        (
            SourceInput(
                "post_issue_shares",
                Decimal("57282100"),
                "SYNTHETIC.rhp.pdf",
                140,
                "128",
                "A1",
            ),
            SourceInput("price", Decimal("700"), "SYNTHETIC.rhp.pdf", 15, "3", "B2"),
        ),
        (
            MetricSpec(
                "market_cap",
                "FM-16",
                {"post_issue_shares": "post_issue_shares", "price": "price"},
                "Valuation",
            ),
        ),
    )
    save_workbook(build, path)
    template = load_template(Path(__file__).parents[4] / "templates/ic_note_mainboard.yaml")
    note = build_note(
        template,
        {
            "market_cap": Claim(
                "market_cap",
                "Market cap {value} INR.",
                "CALC",
                "SYNTHETIC.rhp.pdf",
                140,
                "128",
                "m1",
                Decimal("40097470000"),
                "market_cap",
            )
        },
    )
    return build, note


def records() -> tuple[AuditRecord, ...]:
    names = (
        "Extracted Field Record",
        "Calculated Metric Record",
        "Compliance Test Record",
        "IC Note Section",
        "Audit Event",
    )
    return tuple(
        AuditRecord(name, f"SYNTHETIC-{index}", {"value": Decimal(index)})
        for index, name in enumerate(names, start=1)
    )


def test_t_out_21_hash_deterministic() -> None:
    assert state_hash(state()) == state_hash(state())


def test_t_out_22_hash_changes_with_accepted_value() -> None:
    assert state_hash(state()) != state_hash(state(accepted_values={"price": Decimal("701")}))


def test_t_out_23_hash_changes_with_policy() -> None:
    assert state_hash(state()) != state_hash(state(policy_pack_digest="SYNTHETIC.changed"))


def test_t_out_24_hash_changes_with_formula_version() -> None:
    assert state_hash(state()) != state_hash(state(formula_versions={"FM-16": "annex-b-2"}))


def test_t_out_25_hash_changes_with_template() -> None:
    assert state_hash(state()) != state_hash(state(template_version="2"))


def test_t_out_26_hash_changes_with_model_and_prompt() -> None:
    assert state_hash(state()) != state_hash(state(model_version="SYNTHETIC.model"))
    assert state_hash(state()) != state_hash(state(prompt_version="SYNTHETIC.prompt"))


def test_t_out_27_exception_workbook(tmp_path: Path) -> None:
    report = build_exception_report((exception(),), state_hash(state()))
    xlsx, pdf = tmp_path / "exceptions.xlsx", tmp_path / "exceptions.pdf"
    save_exception_report(report, xlsx, pdf)
    book = load_workbook(xlsx)
    assert book["Exceptions"]["B4"].value == "MISSING"
    assert book["Exceptions"]["A1"].value == state_hash(state())


def test_t_out_28_exception_pdf(tmp_path: Path) -> None:
    report = build_exception_report((exception(),), state_hash(state()))
    xlsx, pdf = tmp_path / "exceptions.xlsx", tmp_path / "exceptions.pdf"
    save_exception_report(report, xlsx, pdf)
    assert pdf.read_bytes().startswith(b"%PDF")


def test_t_out_29_audit_json_five_records(tmp_path: Path) -> None:
    pack = build_audit_pack(records(), state_hash(state()))
    xlsx, json_path = tmp_path / "audit.xlsx", tmp_path / "audit.json"
    save_audit_pack(pack, xlsx, json_path)
    data = json.loads(json_path.read_text())
    assert len(data["records"]) == 5
    assert data["records"][0]["payload"]["value"] == "1"


def test_t_out_30_audit_xlsx_five_sheets(tmp_path: Path) -> None:
    pack = build_audit_pack(records(), state_hash(state()))
    xlsx, json_path = tmp_path / "audit.xlsx", tmp_path / "audit.json"
    save_audit_pack(pack, xlsx, json_path)
    assert load_workbook(xlsx).sheetnames == [item.kind for item in records()] + ["Audit Export"]


def test_t_out_31_cross_output_passes(tmp_path: Path) -> None:
    path = tmp_path / "working.xlsx"
    build, note = working(path)
    assert cross_output_check(path, build, note).status == "PASS"


def test_t_out_32_note_excel_mismatch_fails(tmp_path: Path) -> None:
    path = tmp_path / "working.xlsx"
    build, _ = working(path)
    template = load_template(Path(__file__).parents[4] / "templates/ic_note_mainboard.yaml")
    note = build_note(
        template,
        {
            "market_cap": Claim(
                "market_cap",
                "Market cap {value} INR.",
                "CALC",
                "SYNTHETIC.rhp.pdf",
                140,
                "128",
                "m1",
                Decimal("40097470001"),
                "market_cap",
            )
        },
    )
    with pytest.raises(CrossOutputMismatch):
        cross_output_check(path, build, note)


def test_t_out_33_source_value_mismatch_fails(tmp_path: Path) -> None:
    path = tmp_path / "working.xlsx"
    build, _ = working(path)
    template = load_template(Path(__file__).parents[4] / "templates/ic_note_mainboard.yaml")
    note = build_note(
        template,
        {
            "market_cap": Claim(
                "market_cap",
                "Market cap {value} INR.",
                "CALC",
                "SYNTHETIC.rhp.pdf",
                140,
                "128",
                "m1",
                Decimal("40097470000"),
                "market_cap",
            ),
            "issue_details": Claim(
                "issue_details",
                "Price is {value} INR.",
                "FACT",
                "SYNTHETIC.rhp.pdf",
                15,
                "3",
                "e1",
                Decimal("701"),
                "price",
            ),
        },
    )
    with pytest.raises(CrossOutputMismatch):
        cross_output_check(path, build, note)


def test_t_out_34_unknown_note_number_fails(tmp_path: Path) -> None:
    path = tmp_path / "working.xlsx"
    build, _ = working(path)
    template = load_template(Path(__file__).parents[4] / "templates/ic_note_mainboard.yaml")
    note = build_note(
        template,
        {
            "market_cap": Claim(
                "market_cap",
                "Unknown {value}.",
                "CALC",
                "SYNTHETIC.rhp.pdf",
                140,
                "128",
                "m1",
                Decimal(1),
                "unknown",
            )
        },
    )
    with pytest.raises(CrossOutputMismatch):
        cross_output_check(path, build, note)


def test_t_out_35_visible_note_number_is_checked(tmp_path: Path) -> None:
    path = tmp_path / "working.xlsx"
    build, note = working(path)
    note.document.paragraphs[-1].text = "tampered"
    with pytest.raises(CrossOutputMismatch):
        cross_output_check(path, build, note)


def test_t_out_36_verified_working_stamped(tmp_path: Path) -> None:
    path = tmp_path / "working.xlsx"
    build, _ = working(path)
    save_working_verified(build, path, state())
    book = load_workbook(path)
    assert book["Sources"]["E2"].value == "PASS"
    assert book["Sources"]["F2"].value == state_hash(state())


def test_t_out_37_tampered_workbook_cross_check_fails(tmp_path: Path) -> None:
    path = tmp_path / "working.xlsx"
    build, note = working(path)
    book = load_workbook(path)
    book["Valuation"]["B2"] = "=Sources!$B$2+Sources!$B$3"
    book.save(path)
    with pytest.raises(CrossOutputMismatch):
        cross_output_check(path, build, note)


def test_t_out_38_exception_report_keeps_records() -> None:
    signal = exception()
    assert build_exception_report((signal,), state_hash(state())).records == (signal,)


def test_t_out_39_audit_pack_stamped() -> None:
    assert build_audit_pack(records(), state_hash(state())).built_from_state_hash == state_hash(
        state()
    )


def test_t_out_40_audit_json_deterministic(tmp_path: Path) -> None:
    pack = build_audit_pack(records(), state_hash(state()))
    first, second = tmp_path / "first.json", tmp_path / "second.json"
    save_audit_pack(pack, tmp_path / "first.xlsx", first)
    save_audit_pack(pack, tmp_path / "second.xlsx", second)
    assert first.read_bytes() == second.read_bytes()


def test_note_build_stamps_hash_and_draft(tmp_path: Path) -> None:
    from app.outputs.note import save_docx, save_pdf

    template = load_template(Path(__file__).parents[4] / "templates/ic_note_mainboard.yaml")
    note = build_note(
        template,
        {},
        draft_watermark="DRAFT: gates open (CLAIMS_CITED)",
        built_from_state_hash=state_hash(state()),
    )
    docx, pdf = tmp_path / "note.docx", tmp_path / "note.pdf"
    save_docx(note, docx)
    save_pdf(note, pdf)
    from docx import Document

    saved = Document(str(docx))
    assert saved.core_properties.keywords == state_hash(state())
    assert saved.paragraphs[0].text.startswith("DRAFT: gates open")
    assert b"DRAFT" in pdf.read_bytes()
