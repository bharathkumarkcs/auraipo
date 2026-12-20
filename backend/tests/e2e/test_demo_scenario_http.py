"""P18: the organiser's demonstration, in order, over HTTP on a SYNTHETIC deal.

1. Extracted-table validation  2. Valuation calculation  3. Policy-limit check
4. Source conflict             5. Reviewer override (correct, then regenerate the outputs)

Each step uses the running application through the FastAPI test client. A step whose route does
not exist yet is marked xfail with the route name listed in `web/docs/API_NEEDS.md`; when the
route lands the step passes without edits. Every value here is SYNTHETIC.
"""

from __future__ import annotations

import io
from collections.abc import Iterator
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any, cast

import pytest
from app.models.conflicts import Conflict, ConflictMember
from app.models.fields import FieldCandidate
from app.models.policy import PolicyPack, PolicyRule
from app.reading.job import get_worker
from fastapi import FastAPI
from fastapi.testclient import TestClient
from reportlab.pdfgen import canvas

MAKER = {"X-Acting-User": "u-maker"}
CHECKER = {"X-Acting-User": "u-checker"}
AI = {"X-Acting-User": "u-ai"}

# Statement-table rows as an extractor would read them: (field, value, unit, page).
TABLE_ROWS: tuple[tuple[str, str, str, int], ...] = (
    ("revenue", "500", "INR", 1),
    ("pat", "25", "INR", 1),
    ("post_issue_shares", "1000", "SHARES", 2),
    ("price", "50", "INR_PER_SHARE", 2),
)
PERIOD = "FY25"


def _synthetic_pdf() -> bytes:
    buf = io.BytesIO()
    pdf = canvas.Canvas(buf)
    pdf.drawString(72, 760, "SYNTHETIC DEMO LTD - RESTATED STATEMENT OF PROFIT AND LOSS")
    pdf.drawString(72, 730, "Particulars                     FY25")
    pdf.drawString(72, 712, "Revenue from operations         500")
    pdf.drawString(72, 694, "Profit after tax                 25")
    pdf.showPage()
    pdf.drawString(72, 760, "SYNTHETIC OFFER DETAILS")
    pdf.drawString(72, 730, "Price per equity share: 50; Post-issue shares: 1000")
    pdf.showPage()
    pdf.save()
    return buf.getvalue()


def _result(response: Any, status: int = 200) -> dict[str, Any]:
    assert response.status_code == status, response.text
    body = response.json()
    assert set(body) == {"status", "result", "evidence", "exceptions", "meta"}
    return dict(body["result"])


@dataclass
class Demo:
    client: TestClient
    deal_id: str = ""
    doc_id: str = ""
    candidates: dict[str, str] = field(default_factory=dict)
    first_build: dict[str, Any] = field(default_factory=dict)


@pytest.fixture(scope="module")
def demo(tmp_path_factory: pytest.TempPathFactory) -> Iterator[Demo]:
    """One synthetic deal shared by the five steps, which run in file order."""
    tmp = tmp_path_factory.mktemp("demo")
    with pytest.MonkeyPatch.context() as patch:
        patch.setenv("DATABASE_URL", f"sqlite:///{tmp / 'demo.sqlite'}")
        patch.setenv("ARTIFACT_DIR", str(tmp / "artifacts"))
        patch.setenv("ALLOW_ACTING_USER_HEADER", "true")
        patch.setenv("LLM_MODE", "off")
        from app.main import create_app

        app = create_app(init_on_create=True)
        app.state.extract_autorun = False
        with TestClient(app) as client:
            yield Demo(client)


def _seed_table_candidates(demo: Demo) -> None:
    app = demo.client.app
    with app.state.session_factory() as db:  # type: ignore[attr-defined]
        for key, value, unit, page in TABLE_ROWS:
            cid = f"demo.{key}"
            db.add(
                FieldCandidate(
                    id=cid,
                    deal_id=demo.deal_id,
                    source_document_id=demo.doc_id,
                    field_key=key,
                    period_key=PERIOD,
                    value_decimal=Decimal(value),
                    unit_canonical=unit,
                    pdf_page_index=page,
                    printed_page_label=str(page),
                    display_value=f"SYNTHETIC {value}",
                    reader="RULE",
                    validation_status="PENDING",
                )
            )
            demo.candidates[key] = cid
        db.commit()


@pytest.mark.e2e
def test_step1_extracted_table_validation(demo: Demo) -> None:
    client = demo.client
    deal = _result(
        client.post(
            "/api/v1/deals",
            json={
                "name": "SYNTHETIC Demo",
                "issuer": "SYNTHETIC Demo Ltd",
                "board": "MAINBOARD",
            },
            headers=MAKER,
        ),
        201,
    )
    demo.deal_id = deal["deal_id"]
    upload = _result(
        client.post(
            f"/api/v1/deals/{demo.deal_id}/documents",
            files={"file": ("synthetic_demo_rhp.pdf", _synthetic_pdf(), "application/pdf")},
            data={
                "doc_type": "RHP",
                "confidentiality": "PUBLIC",
                "licence_note": "SYNTHETIC",
            },
            headers=MAKER,
        ),
        201,
    )
    demo.doc_id = upload["doc_id"]
    assert _result(client.post(f"/api/v1/documents/{demo.doc_id}/extract", headers=MAKER), 202)
    get_worker(cast(FastAPI, client.app)).run_once()
    done = _result(client.get(f"/api/v1/documents/{demo.doc_id}/extraction", headers=MAKER))
    assert done["status"] == "DONE"

    _seed_table_candidates(demo)
    base = f"/api/v1/deals/{demo.deal_id}/evidence/fields"
    for key, value, _, page in TABLE_ROWS:
        listed = _result(client.get(f"{base}/{key}/candidates", headers=MAKER))
        row = next(c for c in listed["candidates"] if c["candidate_id"] == demo.candidates[key])
        assert (row["value"], row["page"]) == (value, page)  # value and its cited page
        accepted = client.post(
            f"{base}/{key}/accept",
            json={"candidate_id": demo.candidates[key], "period_key": PERIOD},
            headers=MAKER,
        )
        _result(accepted)
    refused = client.post(
        f"{base}/revenue/accept",
        json={"candidate_id": demo.candidates["revenue"], "period_key": PERIOD},
        headers=AI,
    )
    assert refused.status_code == 403  # the AI account never accepts a value


@pytest.mark.e2e
def test_step2_valuation_calculation(demo: Demo) -> None:
    run = _result(
        demo.client.post(
            f"/api/v1/deals/{demo.deal_id}/calculations/run",
            json={"price_basis": "cap", "formulas": ["FM-04", "FM-16"]},
            headers=MAKER,
        )
    )
    rows = {r["formula_id"]: (r["status"], Decimal(r["value"])) for r in run["results"]}
    # FM-16 market capitalisation = price x post-issue shares; FM-04 PAT margin = PAT / revenue.
    assert rows == {"FM-04": ("OK", Decimal("5")), "FM-16": ("OK", Decimal("50000"))}


@pytest.mark.e2e
def test_step3_policy_limit_check(demo: Demo) -> None:
    with demo.client.app.state.session_factory() as db:  # type: ignore[attr-defined]
        db.add(
            PolicyPack(
                id="demo-pack",
                name="SYNTHETIC_DEMO_LIMITS",
                board="MAINBOARD",
                status="APPROVED",
                sha256="d" * 64,
                created_by="u-policy",
                approved_by="u-admin",
            )
        )
        db.flush()
        db.add(
            PolicyRule(
                id="demo-rule-pat",
                pack_id="demo-pack",
                rule_key="SYNTHETIC.PAT_POSITIVE",
                input_ref="pat",
                operator="GT",
                threshold=Decimal("0"),
            )
        )
        db.add(
            PolicyRule(
                id="demo-rule-revenue",
                pack_id="demo-pack",
                rule_key="SYNTHETIC.REVENUE_FLOOR",
                input_ref="revenue",
                operator="GTE",
                threshold=Decimal("1000"),
            )
        )
        db.commit()
    run = _result(
        demo.client.post(
            f"/api/v1/deals/{demo.deal_id}/compliance/run",
            json={"policy_pack_id": "demo-pack"},
            headers=MAKER,
        )
    )
    verdicts = {r["rule_key"]: r["verdict"] for r in run["results"]}
    assert verdicts == {
        "SYNTHETIC.PAT_POSITIVE": "PASS",
        "SYNTHETIC.REVENUE_FLOOR": "FAIL",
    }


@pytest.mark.e2e
def test_step4_source_conflict(demo: Demo) -> None:
    client = demo.client
    with client.app.state.session_factory() as db:  # type: ignore[attr-defined]
        db.add(
            FieldCandidate(
                id="demo.pat.notes",
                deal_id=demo.deal_id,
                source_document_id=demo.doc_id,
                field_key="pat",
                period_key=PERIOD,
                value_decimal=Decimal("24"),
                unit_canonical="INR",
                pdf_page_index=2,
                printed_page_label="2",
                display_value="SYNTHETIC 24",
                reader="B",
                validation_status="CONFLICT",
            )
        )
        db.flush()
        db.add(
            Conflict(
                id="demo-conflict",
                deal_id=demo.deal_id,
                field_key="pat",
                kind="VALUE",
                status="OPEN",
            )
        )
        db.flush()
        db.add_all(
            [
                ConflictMember(
                    conflict_id="demo-conflict",
                    candidate_id=demo.candidates["pat"],
                    ladder_rank=1,
                ),
                ConflictMember(
                    conflict_id="demo-conflict",
                    candidate_id="demo.pat.notes",
                    ladder_rank=2,
                ),
            ]
        )
        db.commit()
    listed = _result(client.get(f"/api/v1/deals/{demo.deal_id}/conflicts", headers=MAKER))
    assert [(c["id"], c["status"]) for c in listed["items"]] == [("demo-conflict", "OPEN")]

    body = {
        "chosen_candidate_id": demo.candidates["pat"],
        "reason": "SYNTHETIC: the restated statement is the primary source",
    }
    assert (
        client.post("/api/v1/conflicts/demo-conflict/decision", json=body, headers=AI).status_code
        == 403
    )
    no_reason = client.post(
        "/api/v1/conflicts/demo-conflict/decision",
        json={"chosen_candidate_id": demo.candidates["pat"], "reason": ""},
        headers=CHECKER,
    )
    assert no_reason.status_code == 422
    decided = _result(
        client.post("/api/v1/conflicts/demo-conflict/decision", json=body, headers=CHECKER)
    )
    assert decided["chosen_candidate_id"] == demo.candidates["pat"]


@pytest.mark.e2e
def test_step5_reviewer_override_and_regenerate(demo: Demo) -> None:
    client = demo.client
    mandatory = [key for key, *_ in TABLE_ROWS]
    outputs = f"/api/v1/deals/{demo.deal_id}/outputs/all"
    first = _result(client.post(outputs, json={"mandatory_fields": mandatory}, headers=MAKER))

    reason = "SYNTHETIC: restated revenue from the audited table"
    missing_reason = client.post(
        f"/api/v1/deals/{demo.deal_id}/evidence/fields/revenue/correct",
        json={"value": "480", "unit": "INR", "period_key": PERIOD, "reason": ""},
        headers=MAKER,
    )
    assert missing_reason.status_code == 422
    corrected = _result(
        client.post(
            f"/api/v1/deals/{demo.deal_id}/evidence/fields/revenue/correct",
            json={
                "value": "480",
                "unit": "INR",
                "period_key": PERIOD,
                "reason": reason,
            },
            headers=MAKER,
        )
    )
    assert corrected["version"] == 2

    second = _result(client.post(outputs, json={"mandatory_fields": mandatory}, headers=MAKER))
    assert second["built_from_state_hash"] != first["built_from_state_hash"]
    assert second["builds"]["excel"]["version"] == first["builds"]["excel"]["version"] + 1

    audit = _result(client.get(f"/api/v1/deals/{demo.deal_id}/audit", headers=MAKER))
    assert any(event.get("reason") == reason for event in audit["items"])
    assert (
        _result(client.get(f"/api/v1/deals/{demo.deal_id}/audit/verify", headers=MAKER))["valid"]
        is True
    )


@pytest.mark.e2e
def test_step5b_override_shows_field_lineage(demo: Demo) -> None:
    lineage = demo.client.get(
        "/api/v1/fields/revenue/lineage", params={"deal": demo.deal_id}, headers=MAKER
    )
    result = _result(lineage)
    assert [node["value"] for node in result["versions"]] == ["500", "480"]
