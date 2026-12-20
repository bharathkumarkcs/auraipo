"""T2 red-first tests for routes_outputs.py."""

from __future__ import annotations

from collections.abc import Iterator
from decimal import Decimal
from pathlib import Path
from typing import cast

import pytest
from app.api.routes_outputs import router
from app.db import get_db
from app.errors import AppError
from app.models import Base
from app.models.deals import Deal
from app.models.documents import Document
from app.models.fields import AcceptedValue, FieldCandidate
from app.models.policy import ComplianceResult, ComplianceRun, PolicyPack, PolicyRule
from app.models.review import AuditEvent, Review, User
from app.review.audit_chain import verify_chain
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.testclient import TestClient
from sqlalchemy import Engine, create_engine, select
from sqlalchemy.orm import Session


@pytest.fixture
def outputs_client(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> Iterator[tuple[TestClient, object]]:
    monkeypatch.setenv("ARTIFACT_DIR", str(tmp_path / "artifacts"))
    engine = create_engine(
        f"sqlite:///{tmp_path / 'outputs.sqlite'}",
        connect_args={"check_same_thread": False},
    )
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        db.add_all(
            [
                User(id="u-maker", display_name="Maker", role_set=["MAKER"], active=True),
                User(
                    id="u-maker-2",
                    display_name="Maker 2",
                    role_set=["MAKER"],
                    active=True,
                ),
                User(
                    id="u-checker",
                    display_name="Checker",
                    role_set=["CHECKER"],
                    active=True,
                ),
                User(
                    id="u-auditor",
                    display_name="Auditor",
                    role_set=["AUDITOR"],
                    active=True,
                ),
                User(id="u-ai", display_name="AI", role_set=["AI"], active=True),
                Deal(
                    id="deal-1",
                    name="SYNTHETIC Outputs Deal",
                    issuer="SYNTHETIC",
                    board="MAINBOARD",
                    created_by="u-maker",
                ),
                Deal(
                    id="deal-conf",
                    name="SYNTHETIC Conf Outputs",
                    issuer="SYNTHETIC",
                    board="MAINBOARD",
                    created_by="u-maker",
                ),
                Document(
                    id="doc-1",
                    deal_id="deal-1",
                    filename="SYNTHETIC_rhp.pdf",
                    doc_type="RHP",
                    confidentiality="PUBLIC",
                    sha256="a" * 64,
                    size_bytes=500,
                    storage_path="SYNTHETIC_rhp.pdf",
                ),
                Document(
                    id="doc-conf",
                    deal_id="deal-conf",
                    filename="conf.pdf",
                    doc_type="EXPOSURE",
                    confidentiality="CONFIDENTIAL",
                    sha256="b" * 64,
                    size_bytes=500,
                    storage_path="conf.pdf",
                ),
                FieldCandidate(
                    id="cand-shares",
                    deal_id="deal-1",
                    source_document_id="doc-1",
                    field_key="post_issue_shares",
                    value_decimal=Decimal("57282100"),
                    unit_canonical="SHARES",
                    pdf_page_index=88,
                    printed_page_label="80",
                    reader="A",
                    validation_status="ACCEPTED",
                ),
                FieldCandidate(
                    id="cand-price",
                    deal_id="deal-1",
                    source_document_id="doc-1",
                    field_key="price",
                    value_decimal=Decimal("700"),
                    unit_canonical="INR_PER_SHARE",
                    pdf_page_index=1,
                    printed_page_label="1",
                    reader="A",
                    validation_status="ACCEPTED",
                ),
                AcceptedValue(
                    id="acc-shares",
                    deal_id="deal-1",
                    field_key="post_issue_shares",
                    candidate_id="cand-shares",
                    accepted_by="u-maker",
                    version=1,
                ),
                AcceptedValue(
                    id="acc-price",
                    deal_id="deal-1",
                    field_key="price",
                    candidate_id="cand-price",
                    accepted_by="u-maker",
                    version=1,
                ),
                PolicyPack(
                    id="pack-app",
                    name="AU_MAINBOARD_SYNTHETIC",
                    board="MAINBOARD",
                    version=1,
                    status="APPROVED",
                    created_by="u-maker",
                    approved_by="u-checker",
                    sha256="e" * 64,
                ),
                PolicyRule(
                    id="rule-mcap",
                    pack_id="pack-app",
                    rule_key="IPO.MARKET_CAP.001",
                    clause_ref="TO_BE_MAPPED",
                    input_ref="calc.FM-16",
                    operator="GTE",
                    threshold=Decimal("20000000000"),
                    unit="INR",
                ),
                ComplianceRun(id="crun-1", deal_id="deal-1", pack_id="pack-app"),
                ComplianceResult(
                    id="cres-1",
                    run_id="crun-1",
                    rule_id="rule-mcap",
                    actual_decimal=Decimal("40097470000"),
                    threshold_decimal=Decimal("20000000000"),
                    verdict="PASS",
                    reason_code="OK",
                ),
            ]
        )
        db.commit()

    app = FastAPI()
    app.include_router(router)

    def session_override() -> Iterator[Session]:
        with Session(engine) as db:
            yield db

    @app.exception_handler(AppError)
    def app_error(_request: Request, exc: AppError) -> JSONResponse:
        return JSONResponse(
            status_code=exc.http_status,
            content={
                "status": "ERROR",
                "result": {"details": exc.details},
                "exceptions": [{"code": exc.code, "ref": exc.ref}],
            },
        )

    app.dependency_overrides[get_db] = session_override
    with TestClient(app) as client:
        yield client, engine
    engine.dispose()


def test_outputs_auth_roles_and_wrong_deal(
    outputs_client: tuple[TestClient, object],
) -> None:
    client, _ = outputs_client
    assert client.post("/api/v1/deals/deal-1/outputs/excel").status_code == 403
    assert (
        client.post(
            "/api/v1/deals/deal-1/outputs/excel",
            headers={"X-Acting-User": "u-auditor"},
        ).status_code
        == 403
    )
    r_ai = client.post(
        "/api/v1/deals/deal-1/outputs/excel",
        headers={"X-Acting-User": "u-ai"},
    )
    assert r_ai.status_code == 403
    assert r_ai.json()["exceptions"][0]["code"] == "AI_ACTOR_FORBIDDEN"
    assert (
        client.post(
            "/api/v1/deals/wrong-deal/outputs/excel",
            headers={"X-Acting-User": "u-maker"},
        ).status_code
        == 404
    )
    assert (
        client.post(
            "/api/v1/deals/deal-1/outputs/excel",
            headers={"X-Acting-User": "u-maker-2"},
        ).status_code
        == 403
    )
    assert (
        client.post(
            "/api/v1/deals/deal-conf/outputs/excel",
            headers={"X-Acting-User": "u-maker"},
        ).status_code
        == 403
    )


def test_outputs_open_gate_refuses_final_download_and_closed_gate_allows(
    outputs_client: tuple[TestClient, object],
) -> None:
    client, engine = outputs_client

    # Build all four outputs as MAKER (MAKER_CHECKER gate is still open)
    r_all = client.post(
        "/api/v1/deals/deal-1/outputs/all",
        headers={"X-Acting-User": "u-maker"},
    )
    assert r_all.status_code == 200
    res = r_all.json()["result"]
    assert set(res["builds"].keys()) == {
        "excel",
        "note_docx",
        "note_pdf",
        "exceptions",
        "audit",
        "audit_xlsx",
        "audit_csv",
        "schema_records",
    }
    assert res["cross_check_status"] == "PASS"
    excel_id = res["builds"]["excel"]["output_id"]
    for kind, media_type in (
        ("audit_xlsx", "spreadsheetml.sheet"),
        ("audit_csv", "text/csv"),
    ):
        artifact = client.get(
            f"/api/v1/outputs/{res['builds'][kind]['output_id']}/download?final=false",
            headers={"X-Acting-User": "u-auditor"},
        )
        assert artifact.status_code == 200
        assert media_type in artifact.headers["content-type"]
        assert (
            client.get(
                f"/api/v1/outputs/{res['builds'][kind]['output_id']}/download?final=false",
                headers={"X-Acting-User": "u-ai"},
            ).status_code
            == 403
        )

    # No raw local path leaked in metadata
    assert "artifacts" not in str(res)

    # Final download refused with 409 GATE_OPEN while MAKER_CHECKER gate is open
    r_final = client.get(
        f"/api/v1/outputs/{excel_id}/download?final=true",
        headers={"X-Acting-User": "u-auditor"},
    )
    assert r_final.status_code == 409
    assert r_final.json()["exceptions"][0]["code"] == "GATE_OPEN"
    assert "MAKER_CHECKER" in r_final.json()["result"]["details"]["open_gates"]

    # Draft download (?final=false) allowed for read-only Auditor
    r_draft = client.get(
        f"/api/v1/outputs/{excel_id}/download?final=false",
        headers={"X-Acting-User": "u-auditor"},
    )
    assert r_draft.status_code == 200

    # Sign off as MAKER then CHECKER to close MAKER_CHECKER gate
    with Session(engine) as db:  # type: ignore[arg-type]
        db.add_all(
            [
                Review(
                    deal_id="deal-1",
                    version=1,
                    role="MAKER",
                    user_id="u-maker",
                    decision="APPROVED",
                    comment="Maker verified",
                ),
                Review(
                    deal_id="deal-1",
                    version=1,
                    role="CHECKER",
                    user_id="u-checker",
                    decision="APPROVED",
                    comment="Checker verified",
                ),
            ]
        )
        db.commit()

    r_final_ok = client.get(
        f"/api/v1/outputs/{excel_id}/download?final=true",
        headers={"X-Acting-User": "u-auditor"},
    )
    assert r_final_ok.status_code == 200

    with Session(engine) as db:  # type: ignore[arg-type]
        events = db.scalars(select(AuditEvent).where(AuditEvent.deal_id == "deal-1")).all()
        assert len(events) >= 1
        assert all(ev.action == "OUTPUT_BUILT" for ev in events)
        assert verify_chain(db, "deal-1")["valid"] is True


def test_outputs_review_signoff_self_approval_and_guards(
    outputs_client: tuple[TestClient, object],
) -> None:
    from app.outputs.numeric_guard import (
        NumericUnsupported,
        validate_prose,
        validate_sentence,
    )

    client, engine = outputs_client
    r_m = client.post(
        "/api/v1/deals/deal-1/reviews",
        headers={"X-Acting-User": "u-maker"},
        json={
            "role": "MAKER",
            "decision": "APPROVED",
            "comment": "Maker verified inputs",
        },
    )
    assert r_m.status_code == 200
    assert r_m.json()["result"]["audit_seq"] == 1

    # Checker cannot be same user as maker (403 SELF_APPROVAL)
    with Session(engine) as db:  # type: ignore[arg-type]
        db.add(
            User(
                id="u-dual-2",
                display_name="Dual",
                role_set=["MAKER", "CHECKER"],
                active=True,
            )
        )
        db.commit()
    client.post(
        "/api/v1/deals/deal-1/reviews",
        headers={"X-Acting-User": "u-dual-2"},
        json={"role": "MAKER", "decision": "APPROVED", "comment": "Dual maker sign"},
    )
    r_self = client.post(
        "/api/v1/deals/deal-1/reviews",
        headers={"X-Acting-User": "u-dual-2"},
        json={
            "role": "CHECKER",
            "decision": "APPROVED",
            "comment": "Self check attempt",
        },
    )
    assert r_self.status_code == 403
    assert r_self.json()["exceptions"][0]["code"] == "SELF_APPROVAL"

    # Numeric guard and recommendation phrase guard reject unbacked/advisory text
    with pytest.raises(NumericUnsupported):
        validate_sentence("Unbacked profit is 999 crore.", {}, ())
    with pytest.raises(NumericUnsupported, match="UNSAFE_PROSE"):
        validate_prose("We recommend investors subscribe to this IPO.")


def test_note_lists_limit_rows_and_bank_figures_with_their_clauses(
    outputs_client: tuple[TestClient, object],
) -> None:
    """A limit result and the bank figures reach the note as cited rows (SYNTHETIC figures)."""
    import datetime as dt
    import io

    from app.models.policy import ExposureSnapshot
    from docx import Document as WordDocument

    client, engine = outputs_client
    crore = 10_000_000
    with Session(cast(Engine, engine)) as db:
        db.add_all(
            [
                PolicyRule(
                    id="rule-lim",
                    pack_id="pack-app",
                    rule_key="SYN.LIMIT.INTERNAL_IPO.001",
                    clause_ref="SYNTHETIC policy, page 9",
                    input_ref="bank.net_worth_rs",
                    operator="LTE",
                    unit="INR",
                ),
                ComplianceResult(
                    id="cres-lim",
                    run_id="crun-1",
                    rule_id="rule-lim",
                    verdict="PASS",
                    reason_code="OK",
                    inputs_json={
                        "limit": {
                            "limit_amount": str(150 * crore),
                            "used": str(100 * crore),
                            "headroom_after": str(30 * crore),
                        }
                    },
                ),
                ExposureSnapshot(
                    id="snap-1",
                    deal_id="deal-1",
                    as_on_date=dt.date(2020, 1, 1),
                    rows=[
                        {
                            "key": "bank.proposed_application_rs",
                            "value": str(20 * crore),
                        },
                        {"key": "bank.net_worth_rs", "value": str(1000 * crore)},
                    ],
                ),
            ]
        )
        db.commit()
    response = client.post("/api/v1/deals/deal-1/outputs/all", headers={"X-Acting-User": "u-maker"})
    assert response.status_code == 200, response.text
    output_id = response.json()["result"]["builds"]["note_docx"]["output_id"]
    download = client.get(
        f"/api/v1/outputs/{output_id}/download?final=false",
        headers={"X-Acting-User": "u-maker"},
    )
    word = WordDocument(io.BytesIO(download.content))
    text = "\n".join(
        [p.text for p in word.paragraphs]
        + [cell.text for table in word.tables for row in table.rows for cell in row.cells]
    )
    assert "Limit Internal IPO" in text and "SYNTHETIC policy, page 9" in text
    assert "INR 150.00 crore" in text and "Proposed application" in text


def test_build_all_succeeds_when_deal_name_contains_a_digit(
    outputs_client: tuple[TestClient, object],
) -> None:
    """A deal named "Tonbo test 1" passes the numeric guard: its name is a label, not a claim."""
    client, engine = outputs_client
    with Session(cast(Engine, engine)) as db:
        deal = db.get(Deal, "deal-1")
        assert deal is not None
        deal.name = "Tonbo test 1"
        db.commit()

    r_all = client.post(
        "/api/v1/deals/deal-1/outputs/all",
        headers={"X-Acting-User": "u-maker"},
    )

    assert r_all.status_code == 200, r_all.json()
    assert r_all.json()["result"]["cross_check_status"] == "PASS"
