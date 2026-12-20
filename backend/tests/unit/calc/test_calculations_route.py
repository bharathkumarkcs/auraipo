"""T2 red-first tests for routes_calculations.py."""

from __future__ import annotations

from collections.abc import Iterator
from decimal import Decimal
from pathlib import Path

import pytest
from app.api.routes_calculations import router
from app.db import get_db
from app.errors import AppError
from app.models import Base
from app.models.deals import Deal
from app.models.documents import Document
from app.models.fields import AcceptedValue, FieldCandidate
from app.models.review import AuditEvent, User
from app.review.audit_chain import verify_chain
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session


@pytest.fixture
def calc_client(tmp_path: Path) -> Iterator[tuple[TestClient, object]]:
    engine = create_engine(
        f"sqlite:///{tmp_path / 'calc.sqlite'}",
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
                    id="u-reviewer",
                    display_name="Reviewer",
                    role_set=["REVIEWER"],
                    active=True,
                ),
                User(id="u-ai", display_name="AI", role_set=["AI"], active=True),
                User(
                    id="u-ai-m",
                    display_name="AI Maker",
                    role_set=["AI", "MAKER"],
                    active=True,
                ),
                Deal(
                    id="deal-1",
                    name="SYNTHETIC Tonbo",
                    issuer="SYNTHETIC",
                    board="MAINBOARD",
                    created_by="u-maker",
                ),
                Deal(
                    id="deal-conf",
                    name="SYNTHETIC Conf",
                    issuer="SYNTHETIC",
                    board="MAINBOARD",
                    created_by="u-maker",
                ),
                Document(
                    id="doc-1",
                    deal_id="deal-1",
                    filename="rhp.pdf",
                    doc_type="RHP",
                    confidentiality="PUBLIC",
                    sha256="a" * 64,
                    size_bytes=1024,
                    storage_path="rhp.pdf",
                ),
                Document(
                    id="doc-conf",
                    deal_id="deal-conf",
                    filename="conf.pdf",
                    doc_type="EXPOSURE",
                    confidentiality="CONFIDENTIAL",
                    sha256="b" * 64,
                    size_bytes=1024,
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
                    id="cand-floor",
                    deal_id="deal-1",
                    source_document_id="doc-1",
                    field_key="issue.price_floor",
                    value_decimal=Decimal("650"),
                    unit_canonical="INR_PER_SHARE",
                    pdf_page_index=1,
                    printed_page_label="Cover",
                    reader="A",
                    validation_status="ACCEPTED",
                ),
                FieldCandidate(
                    id="cand-cap",
                    deal_id="deal-1",
                    source_document_id="doc-1",
                    field_key="issue.price_cap",
                    value_decimal=Decimal("700"),
                    unit_canonical="INR_PER_SHARE",
                    pdf_page_index=1,
                    printed_page_label="Cover",
                    reader="A",
                    validation_status="ACCEPTED",
                ),
                FieldCandidate(
                    id="cand-final",
                    deal_id="deal-1",
                    source_document_id="doc-1",
                    field_key="issue.price_final",
                    value_decimal=Decimal("680"),
                    unit_canonical="INR_PER_SHARE",
                    pdf_page_index=2,
                    printed_page_label="2",
                    reader="HUMAN",
                    validation_status="ACCEPTED",
                ),
                # Unaccepted PENDING candidate must NEVER be used by calculation engine
                FieldCandidate(
                    id="cand-pending-pat",
                    deal_id="deal-1",
                    source_document_id="doc-1",
                    field_key="pat",
                    value_decimal=Decimal("9999"),
                    unit_canonical="INR",
                    pdf_page_index=93,
                    printed_page_label="93",
                    reader="A",
                    validation_status="PENDING",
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
                    id="acc-floor",
                    deal_id="deal-1",
                    field_key="issue.price_floor",
                    candidate_id="cand-floor",
                    accepted_by="u-maker",
                    version=1,
                ),
                AcceptedValue(
                    id="acc-cap",
                    deal_id="deal-1",
                    field_key="issue.price_cap",
                    candidate_id="cand-cap",
                    accepted_by="u-maker",
                    version=1,
                ),
                AcceptedValue(
                    id="acc-final",
                    deal_id="deal-1",
                    field_key="issue.price_final",
                    candidate_id="cand-final",
                    accepted_by="u-maker",
                    version=1,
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
                "exceptions": [{"code": exc.code, "ref": exc.ref}],
            },
        )

    app.dependency_overrides[get_db] = session_override
    with TestClient(app) as client:
        yield client, engine
    engine.dispose()


def test_calculations_auth_roles_and_wrong_deal(
    calc_client: tuple[TestClient, object],
) -> None:
    client, _ = calc_client
    payload = {"price_basis": "cap", "formulas": ["FM-16", "FM-04"]}

    # No user -> 403
    assert client.post("/api/v1/deals/deal-1/calculations/run", json=payload).status_code == 403
    # Read-only denied on POST -> 403 ROLE_FORBIDDEN
    r_ro = client.post(
        "/api/v1/deals/deal-1/calculations/run",
        headers={"X-Acting-User": "u-reviewer"},
        json=payload,
    )
    assert r_ro.status_code == 403
    assert r_ro.json()["exceptions"][0]["code"] == "ROLE_FORBIDDEN"

    # AI and hybrid AI denied -> 403 AI_ACTOR_FORBIDDEN
    for ai_id in ("u-ai", "u-ai-m"):
        r_ai = client.post(
            "/api/v1/deals/deal-1/calculations/run",
            headers={"X-Acting-User": ai_id},
            json=payload,
        )
        assert r_ai.status_code == 403
        assert r_ai.json()["exceptions"][0]["code"] == "AI_ACTOR_FORBIDDEN"

    # Wrong deal (unknown 404, other maker 403, confidential for maker 403)
    assert (
        client.post(
            "/api/v1/deals/no-such-deal/calculations/run",
            headers={"X-Acting-User": "u-maker"},
            json=payload,
        ).status_code
        == 404
    )
    assert (
        client.post(
            "/api/v1/deals/deal-1/calculations/run",
            headers={"X-Acting-User": "u-maker-2"},
            json=payload,
        ).status_code
        == 403
    )
    assert (
        client.post(
            "/api/v1/deals/deal-conf/calculations/run",
            headers={"X-Acting-User": "u-maker"},
            json=payload,
        ).status_code
        == 403
    )


def test_calculations_accepted_only_basis_lineage_and_audit(
    calc_client: tuple[TestClient, object],
) -> None:
    client, engine = calc_client

    expected_by_basis = {
        "floor": "37233365000",
        "cap": "40097470000",
        "final": "38951828000",
    }
    metric_id = ""
    for basis, expected in expected_by_basis.items():
        r = client.post(
            "/api/v1/deals/deal-1/calculations/run",
            headers={"X-Acting-User": "u-maker"},
            json={"price_basis": basis, "formulas": ["FM-16", "FM-04"]},
        )
        assert r.status_code == 200
        res = r.json()["result"]
        assert res["price_basis"] == basis
        by_formula = {item["formula_id"]: item for item in res["results"]}
        assert by_formula["FM-16"]["status"] == "OK"
        assert by_formula["FM-16"]["value"] == expected
        assert by_formula["FM-16"]["price_basis"] == basis
        lineage_roles = {entry["role"]: entry for entry in by_formula["FM-16"]["lineage"]}
        assert lineage_roles["post_issue_shares"]["accepted_value_id"] == "acc-shares"
        assert lineage_roles["price"]["pdf_page_index"] in {1, 2}
        # Pending PAT candidate must NOT be used -> FM-04 must be BLOCKED
        assert by_formula["FM-04"]["status"] == "BLOCKED"
        metric_id = by_formula["FM-16"]["metric_id"]

    # Read-only role can read metrics and lineage
    r_list = client.get("/api/v1/deals/deal-1/metrics", headers={"X-Acting-User": "u-reviewer"})
    assert r_list.status_code == 200
    assert len(r_list.json()["result"]["items"]) == 6

    r_lin = client.get(
        f"/api/v1/metrics/{metric_id}/lineage", headers={"X-Acting-User": "u-reviewer"}
    )
    assert r_lin.status_code == 200
    assert len(r_lin.json()["result"]["inputs"]) == 2

    # Invalid basis rejected with 422
    r_bad = client.post(
        "/api/v1/deals/deal-1/calculations/run",
        headers={"X-Acting-User": "u-maker"},
        json={"price_basis": "invented"},
    )
    assert r_bad.status_code == 422

    with Session(engine) as db:  # type: ignore[arg-type]
        events = db.scalars(select(AuditEvent).where(AuditEvent.deal_id == "deal-1")).all()
        assert len(events) == 3
        assert all(ev.action == "CALCULATIONS_RUN" for ev in events)
        assert verify_chain(db, "deal-1")["valid"] is True
