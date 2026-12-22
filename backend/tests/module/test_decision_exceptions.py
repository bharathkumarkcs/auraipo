"""R8: the six exception categories come from stored deal state, never from stubs (SYNTHETIC)."""

from decimal import Decimal
from pathlib import Path
from typing import Any

from app.api.routes_calculations import CalculationRunBody, run_deal_calculations
from app.api.routes_outputs import (
    OutputBuildBody,
    build_deal_outputs,
    get_deal_readiness,
)
from app.api.routes_policy import ComplianceRunBody, run_deal_compliance
from app.models.calc import MetricRun
from app.models.conflicts import Conflict
from app.models.documents import Document, Page
from app.models.fields import AcceptedValue, FieldCandidate
from app.models.outputs import OutputBuild
from app.readiness.gates import CATEGORIES
from openpyxl import load_workbook
from sqlalchemy.orm import Session
from tests.module.test_decision_walkthrough import DEAL, FACTS, _actor
from tests.module.test_decision_walkthrough import (
    decision_db as decision_db,
)  # noqa: F401


def _report_rows(db: Session, output_id: str) -> list[tuple[Any, ...]]:
    row = db.get(OutputBuild, output_id)
    assert row is not None
    sheet = load_workbook(Path(row.path))["Exceptions"]
    return [values for values in sheet.iter_rows(min_row=4, values_only=True)]


def _seed_every_category(db: Session) -> None:
    maker = _actor(db, "maker")
    run_deal_calculations(DEAL, CalculationRunBody(formulas=["FM-04", "FM-16"]), db, maker)
    run_deal_compliance(DEAL, ComplianceRunBody(), db, maker)
    db.add(
        MetricRun(
            id="synthetic-blocked-metric",
            deal_id=DEAL,
            formula_key="FM-10",
            unit="RATIO",
            status="BLOCKED",
            exception_code="MISSING_INPUT",
            engine_version="synthetic",
        )
    )
    db.add(
        Document(
            id="synthetic-scan",
            deal_id=DEAL,
            filename="synthetic_scan.pdf",
            doc_type="RHP",
            sha256="b" * 64,
            size_bytes=1,
            storage_path="synthetic/scan.pdf",
        )
    )
    db.flush()
    db.add(
        Page(
            id="synthetic-page",
            document_id="synthetic-scan",
            pdf_page_index=7,
            status="UNREADABLE",
        )
    )
    db.add(
        Conflict(
            id="synthetic-open-conflict",
            deal_id=DEAL,
            field_key="issue.fees",
            kind="VALUE",
        )
    )
    db.add(
        FieldCandidate(
            id="candidate.pat-restated",
            deal_id=DEAL,
            field_key="pat",
            value_decimal=Decimal(26),
            unit_canonical="INR",
            pdf_page_index=3,
            reader="HUMAN",
        )
    )
    db.flush()
    db.add(
        AcceptedValue(
            deal_id=DEAL,
            field_key="pat",
            candidate_id="candidate.pat-restated",
            version=2,
            accepted_by=maker.id,
            reason="SYNTHETIC restated profit",
        )
    )
    db.commit()


def test_exception_report_derives_all_six_categories_from_state(
    decision_db: Session,
) -> None:
    db = decision_db
    _seed_every_category(db)
    body = OutputBuildBody(mandatory_fields=[*FACTS, "synthetic.never_accepted"])
    result = build_deal_outputs(DEAL, "exceptions", db, _actor(db, "maker"), body)["result"]
    rows = _report_rows(db, result["builds"]["exceptions"]["output_id"])

    assert {row[1] for row in rows} == set(CATEGORIES)
    by_code = {row[10]: row for row in rows}  # column K holds the exception code
    assert by_code["MISSING_DOC"][1] == "MISSING"  # stored row, mapped to the spec category
    assert by_code["MANDATORY_FIELD_MISSING"][11] == "synthetic.never_accepted"  # field key
    assert by_code["OPEN_CONFLICT_VALUE"][4] == "synthetic-open-conflict"
    assert "FM-04" in by_code["STALE_INPUT"][2]  # depends on the restated profit
    assert (by_code["MISSING_INPUT"][1], by_code["MISSING_INPUT"][11]) == ("UNSUPPORTED", "FM-10")
    assert by_code["OCR_UNREADABLE"][1] == "LOW_CONFIDENCE"
    assert by_code["OCR_UNREADABLE"][5] == 7
    breach = [row for row in rows if row[1] == "POLICY_BREACH"]
    assert [row[11] for row in breach] == ["SYNTHETIC.fail"]
    assert breach[0][7] == "CHECKER"


def test_clean_state_raises_no_derived_exceptions(decision_db: Session) -> None:
    db = decision_db
    maker = _actor(db, "maker")
    run_deal_calculations(DEAL, CalculationRunBody(formulas=["FM-04", "FM-16"]), db, maker)
    body = OutputBuildBody(mandatory_fields=list(FACTS))
    result = build_deal_outputs(DEAL, "exceptions", db, maker, body)["result"]
    rows = _report_rows(db, result["builds"]["exceptions"]["output_id"])
    # The stored synthetic item, and a note that the policy checks have not run: no compliance
    # run, so no breach is invented, but the report says no breach can be ruled out yet.
    assert [(row[1], row[10]) for row in rows] == [
        ("MISSING", "MISSING_DOC"),
        ("UNSUPPORTED", "POLICY_CHECKS_NOT_RUN"),
    ]
    assert "RULES_RUN" in get_deal_readiness(DEAL, db, maker)["result"]["open_gates"]


def test_a_policy_source_conflict_is_an_exception_for_the_checker(
    decision_db: Session,
) -> None:
    from app.models.policy import ComplianceResult
    from sqlalchemy import select

    db = decision_db
    maker = _actor(db, "maker")
    run_deal_compliance(DEAL, ComplianceRunBody(), db, maker)
    first = db.scalars(select(ComplianceResult).order_by(ComplianceResult.id)).first()
    assert first is not None
    # Results are write-once: add a conflicting result to the same run.
    db.add(
        ComplianceResult(
            id="synthetic-conflict-result",
            run_id=first.run_id,
            rule_id=first.rule_id,
            verdict="MANUAL_REVIEW",
            reason_code="POLICY_CONFLICT",
            inputs_json={"alternatives": []},
        )
    )
    db.commit()
    body = OutputBuildBody(mandatory_fields=list(FACTS))
    result = build_deal_outputs(DEAL, "exceptions", db, maker, body)["result"]
    rows = _report_rows(db, result["builds"]["exceptions"]["output_id"])
    conflict = [row for row in rows if row[10] == "POLICY_SOURCE_CONFLICT"]
    assert len(conflict) == 1
    assert conflict[0][1] == "CONFLICTING"
    assert conflict[0][7] == "CHECKER"
