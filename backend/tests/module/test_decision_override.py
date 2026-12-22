"""R22: a reviewer overrides a value with a reason and the outputs are regenerated (SYNTHETIC)."""

import csv
import hashlib
from collections.abc import Iterator
from decimal import Decimal
from pathlib import Path
from typing import Any, cast

import pytest
from app.main import create_app
from app.models.deals import Deal
from app.models.fields import AcceptedValue, FieldCandidate
from app.models.outputs import OutputBuild
from app.models.review import AuditEvent
from fastapi import FastAPI
from fastapi.testclient import TestClient
from openpyxl import load_workbook
from sqlalchemy import select
from tests.module.test_decision_walkthrough import FACTS

DEAL = "synthetic-override"
BASE = f"/api/v1/deals/{DEAL}"
MAKER = {"X-Acting-User": "u-maker"}
REASON = "SYNTHETIC restated revenue from the audited table"


@pytest.fixture
def client() -> Iterator[TestClient]:
    app = create_app()
    with TestClient(app) as test_client:
        with app.state.session_factory() as db:
            db.add(
                Deal(
                    id=DEAL,
                    name="SYNTHETIC",
                    issuer="SYNTHETIC",
                    board="MAINBOARD",
                    created_by="u-maker",
                )
            )
            db.flush()
            for field, (value, unit) in FACTS.items():
                db.add(
                    FieldCandidate(
                        id=f"override.{field}",
                        deal_id=DEAL,
                        field_key=field,
                        value_decimal=Decimal(value),
                        unit_canonical=unit,
                        pdf_page_index=2,
                        printed_page_label="3",
                        reader="RULE",
                    )
                )
                db.flush()
                db.add(
                    AcceptedValue(
                        deal_id=DEAL,
                        field_key=field,
                        candidate_id=f"override.{field}",
                        accepted_by="u-maker",
                    )
                )
            db.commit()
        yield test_client


def _build(client: TestClient) -> dict[str, Any]:
    response = client.post(
        f"{BASE}/outputs/all", headers=MAKER, json={"mandatory_fields": list(FACTS)}
    )
    assert response.status_code == 200, response.text
    result: dict[str, Any] = response.json()["result"]
    return result


def _row(client: TestClient, output_id: str) -> OutputBuild:
    with cast(FastAPI, client.app).state.session_factory() as db:
        row: OutputBuild | None = db.get(OutputBuild, output_id)
        assert row is not None
        db.expunge(row)
        return row


def _source_value(path: Path, key: str) -> str:
    sheet = load_workbook(path)["Sources"]
    return next(
        str(row[1]) for row in sheet.iter_rows(min_row=2, values_only=True) if row[0] == key
    )


def test_override_keeps_source_versions_value_audits_and_regenerates(
    client: TestClient,
) -> None:
    first = _build(client)
    first_excel = _row(client, first["builds"]["excel"]["output_id"])
    assert _source_value(Path(first_excel.path), "revenue") == "500"

    corrected = client.post(
        f"{BASE}/evidence/fields/revenue/correct",
        headers=MAKER,
        json={"value": "400", "unit": "INR", "reason": REASON},
    )
    assert corrected.status_code == 200, corrected.text
    assert corrected.json()["result"]["version"] == 2

    with cast(FastAPI, client.app).state.session_factory() as db:
        source = db.get(FieldCandidate, "override.revenue")
        assert source is not None and source.value_decimal == Decimal(500)  # source untouched
        assert source.validation_status == "PENDING"
        versions = db.scalars(
            select(AcceptedValue)
            .where(AcceptedValue.deal_id == DEAL, AcceptedValue.field_key == "revenue")
            .order_by(AcceptedValue.version)
        ).all()
        assert [row.version for row in versions] == [1, 2]
        assert versions[1].supersedes_id == versions[0].id
        human = db.get(FieldCandidate, versions[1].candidate_id)
        assert human is not None and human.value_decimal == Decimal(400)
        assert human.reader == "HUMAN"
        event = db.scalars(
            select(AuditEvent).where(
                AuditEvent.deal_id == DEAL, AuditEvent.action == "EVIDENCE_CORRECT"
            )
        ).one()
        assert event.before_json["candidate_id"] == "override.revenue"
        assert event.after_json["candidate_id"] == human.id
        assert event.reason == REASON

    second = _build(client)
    second_excel = _row(client, second["builds"]["excel"]["output_id"])
    assert second_excel.version == first_excel.version + 1
    assert second["built_from_state_hash"] != first["built_from_state_hash"]
    assert _source_value(Path(second_excel.path), "revenue") == "400"
    assert second["cross_check_status"] == "PASS"
    # The earlier build is kept unchanged.
    assert hashlib.sha256(Path(first_excel.path).read_bytes()).hexdigest() == first_excel.sha256
    assert _source_value(Path(first_excel.path), "revenue") == "500"

    audit_csv = _row(client, second["builds"]["audit_csv"]["output_id"])
    with Path(audit_csv.path).open(encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))
    change = next(row for row in rows if row["reason"] == REASON)
    assert (change["original_value"], change["revised_value"]) == ("500", "400")
    assert change["reviewer"] == "u-maker"
    assert change["version"] == "2"
    # Every accepted field row names its source document and page for the audit trail.
    fields = [row for row in rows if "PDF page" in row["page_or_section"]]
    assert fields and all(row["source_file"] for row in fields)
