"""The exception report names blocked calculations and their missing inputs in plain words."""

from __future__ import annotations

from app.outputs.exception_report import describe, field_name, source_text
from app.outputs.labels import field_label
from app.readiness.gates import ExceptionRecord


def _blocked(code: str) -> ExceptionRecord:
    return ExceptionRecord(
        "UNSUPPORTED",
        "00000000-0000-0000-0000-000000000000",
        code,
        "FM-31",
        None,
        "Supply the missing or comparable inputs and recalculate",
        "MAKER",
        "HIGH",
    )


def test_formula_ids_read_as_names_and_keep_the_id() -> None:
    assert field_name("FM-31") == "Stop-loss price (FM-31)"
    assert field_name("FM-999") == "FM-999"


def test_missing_input_names_the_input() -> None:
    detail = describe(_blocked("MISSING_INPUT:acquisition_price"))
    assert "the bank's purchase price per share" in detail
    assert "run the calculations again" in detail


def test_unit_and_period_problems_are_explained() -> None:
    assert "different units" in describe(_blocked("UNIT_MISMATCH"))
    assert "different periods" in describe(_blocked("NON_COMPARABLE_PERIOD"))


def test_internal_ids_are_not_shown_as_a_source() -> None:
    assert source_text("00000000-0000-0000-0000-000000000000") == "System calculation"
    assert source_text("field:fin.pat:STATIC") == "field:fin.pat:STATIC"


def test_brlm_is_an_acronym() -> None:
    assert field_label("issuer.brlm") == "BRLM"


def test_a_decided_conflict_shows_where_it_was_decided() -> None:
    uuid = "00000000-0000-0000-0000-000000000000"
    assert source_text(uuid, "CONFLICTING") == "Decision on Facts that disagree"
