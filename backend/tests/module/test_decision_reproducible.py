"""R9: output quality and reproducible SHA-256 hashes for the same build state (SYNTHETIC)."""

import hashlib
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
from app.api import routes_outputs
from app.api.routes_outputs import OutputBuildBody, build_deal_outputs
from app.models.fields import AcceptedValue, FieldCandidate
from app.models.outputs import OutputBuild
from app.outputs.excel import ExcelBuild
from openpyxl import load_workbook
from sqlalchemy.orm import Session
from tests.module.test_decision_walkthrough import DEAL, FACTS, _actor
from tests.module.test_decision_walkthrough import (
    decision_db as decision_db,
)  # noqa: F401

# The audit pack is excluded: each build appends an OUTPUT_BUILT event, so its input changes.
REPRODUCIBLE = ("excel", "note_docx", "note_pdf", "exceptions")


def _build(db: Session) -> dict[str, Any]:
    body = OutputBuildBody(mandatory_fields=list(FACTS))
    result: dict[str, Any] = build_deal_outputs(DEAL, "all", db, _actor(db, "maker"), body)[
        "result"
    ]
    return result


def _file_hash(db: Session, output_id: str) -> str:
    row = db.get(OutputBuild, output_id)
    assert row is not None
    digest = hashlib.sha256(Path(row.path).read_bytes()).hexdigest()
    assert digest == row.sha256  # the stored hash is the hash of the stored file
    return digest


def test_same_state_gives_same_output_hashes(decision_db: Session) -> None:
    first, second = _build(decision_db), _build(decision_db)
    assert first["built_from_state_hash"] == second["built_from_state_hash"]
    for kind in REPRODUCIBLE:
        one, two = first["builds"][kind], second["builds"][kind]
        assert one["output_id"] != two["output_id"]
        assert two["version"] == one["version"] + 1
        assert _file_hash(decision_db, one["output_id"]) == _file_hash(
            decision_db, two["output_id"]
        ), kind


def test_changed_value_changes_state_and_output_hashes(decision_db: Session) -> None:
    db = decision_db
    first = _build(db)
    db.add(
        FieldCandidate(
            id="candidate.revenue-restated",
            deal_id=DEAL,
            field_key="revenue",
            value_decimal=Decimal(400),
            unit_canonical="INR",
            pdf_page_index=2,
            printed_page_label="3",
            reader="HUMAN",
        )
    )
    db.flush()
    db.add(
        AcceptedValue(
            deal_id=DEAL,
            field_key="revenue",
            candidate_id="candidate.revenue-restated",
            version=2,
            accepted_by="u-maker",
            reason="SYNTHETIC restated revenue",
        )
    )
    db.commit()
    second = _build(db)
    assert second["built_from_state_hash"] != first["built_from_state_hash"]
    for kind in ("excel", "note_docx", "note_pdf"):
        assert _file_hash(db, first["builds"][kind]["output_id"]) != _file_hash(
            db, second["builds"][kind]["output_id"]
        ), kind


def test_workbook_uses_formulas_citations_and_draft_marker(
    decision_db: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    captured: list[ExcelBuild] = []
    original = routes_outputs.build_workbook  # type: ignore[attr-defined]

    def capture(*args: Any, **kwargs: Any) -> ExcelBuild:
        captured.append(original(*args, **kwargs))
        return captured[-1]

    monkeypatch.setattr(routes_outputs, "build_workbook", capture)
    result = _build(decision_db)
    row = decision_db.get(OutputBuild, result["builds"]["excel"]["output_id"])
    assert row is not None
    book = load_workbook(Path(row.path))
    build = captured[0]
    assert build.metric_cells
    for sheet, address in build.metric_cells.values():
        cell = book[sheet][address]
        assert cell.data_type == "f" and str(cell.value).startswith("="), (
            sheet,
            address,
        )
    sources = book["Sources"]
    assert sources["C1"].value == "Source"
    for address in build.input_cells.values():
        citation = sources[f"C{sources[address].row}"].value
        assert citation == "SYNTHETIC_SOURCE, PDF page 2, printed page 3", address
    assert result["open_gates"]
    assert book["Summary"]["A2"].value.startswith("DRAFT:")
