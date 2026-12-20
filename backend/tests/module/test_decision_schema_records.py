"""R25: one JSON file per deal with the five brief records, each with every field (SYNTHETIC)."""

import json
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
from app.api.routes_calculations import CalculationRunBody, run_deal_calculations
from app.api.routes_outputs import OutputBuildBody, build_deal_outputs
from app.api.routes_policy import ComplianceRunBody, run_deal_compliance
from app.models.outputs import OutputBuild
from app.outputs.schema_records import RECORD_FIELDS, record, validate_schema_records
from sqlalchemy.orm import Session
from tests.module.test_decision_walkthrough import DEAL, FACTS, _actor
from tests.module.test_decision_walkthrough import (
    decision_db as decision_db,
)  # noqa: F401

# The brief, section 5, "Output object / Required components".
BRIEF_COMPONENTS = {
    "extracted_field_records": 8,
    "calculated_metric_records": 7,
    "compliance_test_records": 6,
    "ic_note_sections": 6,
    "audit_events": 7,  # user/system action is split into action and actor
}


def _schema_file(db: Session) -> dict[str, Any]:
    maker = _actor(db, "maker")
    run_deal_calculations(DEAL, CalculationRunBody(formulas=["FM-04", "FM-16"]), db, maker)
    run_deal_compliance(DEAL, ComplianceRunBody(), db, maker)
    body = OutputBuildBody(mandatory_fields=list(FACTS))
    result = build_deal_outputs(DEAL, "all", db, maker, body)["result"]
    row = db.get(OutputBuild, result["builds"]["schema_records"]["output_id"])
    assert row is not None and row.kind == "schema_records"
    document: dict[str, Any] = json.loads(Path(row.path).read_text(encoding="utf-8"))
    assert document["built_from_state_hash"] == result["built_from_state_hash"]
    return document


def test_every_record_has_every_field(decision_db: Session) -> None:
    document = _schema_file(decision_db)
    assert document["deal_id"] == DEAL
    validate_schema_records(document)
    for kind, fields in RECORD_FIELDS.items():
        assert len(fields) == BRIEF_COMPONENTS[kind]
        assert document["record_fields"][kind] == list(fields)
        assert document[kind], f"no {kind} exported"
        for item in document[kind]:
            assert list(item) == list(fields), kind
            assert all(value not in (None, "") for value in item.values()), item


def test_records_carry_real_state(decision_db: Session) -> None:
    document = _schema_file(decision_db)
    fields = {item["field_name"]: item for item in document["extracted_field_records"]}
    assert set(fields) == set(FACTS)
    assert fields["revenue"]["value"] == "500"
    assert fields["revenue"]["page_or_section"] == "PDF page 2, printed 3"
    metrics = {item["metric"]: item for item in document["calculated_metric_records"]}
    assert Decimal(metrics["FM-04"]["result"]) == Decimal(5)
    assert metrics["FM-04"]["exception_status"] == "OK"
    assert set(metrics["FM-04"]["inputs"]) == {"pat", "revenue"}
    rules = {item["rule"]: item for item in document["compliance_test_records"]}
    assert rules["SYNTHETIC.fail"]["status"] == "FAIL"
    assert rules["SYNTHETIC.fail"]["policy_clause"] == "TO_BE_MAPPED"  # never invented
    sections = [item["section_name"] for item in document["ic_note_sections"]]
    assert "Recommendation Fields" in sections
    actions = [item["action"] for item in document["audit_events"]]
    assert actions[:2] == ["CALCULATIONS_RUN", "COMPLIANCE_RUN"]
    assert all(item["actor"] == "USER:u-maker" for item in document["audit_events"])


def test_record_rejects_missing_or_extra_fields() -> None:
    with pytest.raises(ValueError):
        record("compliance_test_records", rule="r")
    good = record(
        "compliance_test_records",
        rule="r",
        policy_clause=None,
        threshold=None,
        actual_value=None,
        status="MANUAL_REVIEW",
        reviewer_note="",
    )
    assert good["policy_clause"] == "Not available"
    broken: dict[str, list[dict[str, str]]] = {kind: [] for kind in RECORD_FIELDS}
    broken["compliance_test_records"] = [{"rule": "r"}]
    with pytest.raises(ValueError):
        validate_schema_records(broken)
