"""T1 red-first security tests for routes_conflicts.py."""

from __future__ import annotations

from collections.abc import Iterator
from decimal import Decimal
from pathlib import Path

import pytest
from app.api.routes_conflicts import router
from app.db import get_db
from app.errors import AppError
from app.models import Base
from app.models.conflicts import Conflict, ConflictDecision, ConflictMember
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
def security_env(tmp_path: Path) -> Iterator[tuple[TestClient, object]]:
    engine = create_engine(
        f"sqlite:///{tmp_path / 'sec_conflict.sqlite'}",
        connect_args={"check_same_thread": False},
    )
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        db.add_all(
            [
                User(
                    id="maker-1",
                    display_name="Maker 1",
                    role_set=["MAKER"],
                    active=True,
                ),
                User(
                    id="maker-2",
                    display_name="Maker 2",
                    role_set=["MAKER"],
                    active=True,
                ),
                User(
                    id="checker-1",
                    display_name="Checker 1",
                    role_set=["CHECKER"],
                    active=True,
                ),
                User(
                    id="ai-maker",
                    display_name="AI Maker",
                    role_set=["AI", "MAKER"],
                    active=True,
                ),
                Deal(
                    id="deal-pub",
                    name="SYNTHETIC Public",
                    issuer="SYNTHETIC",
                    board="MAINBOARD",
                    created_by="maker-1",
                ),
                Deal(
                    id="deal-conf",
                    name="SYNTHETIC Conf",
                    issuer="SYNTHETIC",
                    board="MAINBOARD",
                    created_by="maker-1",
                ),
                Deal(
                    id="deal-unk",
                    name="SYNTHETIC Unknown Label",
                    issuer="SYNTHETIC",
                    board="MAINBOARD",
                    created_by="maker-1",
                ),
                Document(
                    id="doc-pub",
                    deal_id="deal-pub",
                    filename="pub.pdf",
                    doc_type="RHP",
                    confidentiality="PUBLIC",
                    sha256="a" * 64,
                    size_bytes=100,
                    storage_path="pub.pdf",
                ),
                Document(
                    id="doc-conf",
                    deal_id="deal-conf",
                    filename="conf.pdf",
                    doc_type="EXPOSURE",
                    confidentiality="CONFIDENTIAL",
                    sha256="b" * 64,
                    size_bytes=100,
                    storage_path="conf.pdf",
                ),
                Document(
                    id="doc-unk",
                    deal_id="deal-unk",
                    filename="unk.pdf",
                    doc_type="OTHER",
                    confidentiality="SECRET_UNLISTED",
                    sha256="c" * 64,
                    size_bytes=100,
                    storage_path="unk.pdf",
                ),
                FieldCandidate(
                    id="c-pub-1",
                    deal_id="deal-pub",
                    source_document_id="doc-pub",
                    field_key="fin.pat",
                    reader="A",
                    value_decimal=Decimal("50.88"),
                ),
                FieldCandidate(
                    id="c-pub-2",
                    deal_id="deal-pub",
                    source_document_id="doc-pub",
                    field_key="fin.pat",
                    reader="B",
                    value_decimal=Decimal("52.90"),
                ),
                FieldCandidate(
                    id="c-conf-1",
                    deal_id="deal-conf",
                    source_document_id="doc-conf",
                    field_key="pol.issuer_limit",
                    reader="A",
                    value_decimal=Decimal("500"),
                ),
                FieldCandidate(
                    id="c-conf-2",
                    deal_id="deal-conf",
                    source_document_id="doc-conf",
                    field_key="pol.issuer_limit",
                    reader="B",
                    value_decimal=Decimal("450"),
                ),
                FieldCandidate(
                    id="c-unk-1",
                    deal_id="deal-unk",
                    source_document_id="doc-unk",
                    field_key="fin.pat",
                    reader="A",
                    value_decimal=Decimal("10"),
                ),
                FieldCandidate(
                    id="c-unk-2",
                    deal_id="deal-unk",
                    source_document_id="doc-unk",
                    field_key="fin.pat",
                    reader="B",
                    value_decimal=Decimal("12"),
                ),
                Conflict(id="conf-pub", deal_id="deal-pub", field_key="fin.pat", kind="VALUE"),
                Conflict(
                    id="conf-conf",
                    deal_id="deal-conf",
                    field_key="pol.issuer_limit",
                    kind="VALUE",
                ),
                Conflict(id="conf-unk", deal_id="deal-unk", field_key="fin.pat", kind="VALUE"),
                ConflictMember(conflict_id="conf-pub", candidate_id="c-pub-1", ladder_rank=1),
                ConflictMember(conflict_id="conf-pub", candidate_id="c-pub-2", ladder_rank=2),
                ConflictMember(conflict_id="conf-conf", candidate_id="c-conf-1", ladder_rank=1),
                ConflictMember(conflict_id="conf-conf", candidate_id="c-conf-2", ladder_rank=2),
                ConflictMember(conflict_id="conf-unk", candidate_id="c-unk-1", ladder_rank=1),
                ConflictMember(conflict_id="conf-unk", candidate_id="c-unk-2", ladder_rank=2),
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
        return JSONResponse(status_code=exc.http_status, content={"code": exc.code})

    app.dependency_overrides[get_db] = session_override
    with TestClient(app) as client:
        yield client, engine
    engine.dispose()


def test_resolution_appends_valid_audit_chain_event(
    security_env: tuple[TestClient, object],
) -> None:
    client, engine = security_env
    res = client.post(
        "/api/v1/conflicts/conf-pub/decision",
        headers={"X-Acting-User": "maker-1"},
        json={
            "chosen_candidate_id": "c-pub-1",
            "reason": "Verified against RHP page 93 table.",
            "version": 1,
        },
    )
    assert res.status_code == 200
    body = res.json()["result"]
    assert body["audit_seq"] == 1
    assert body["version"] == 1
    assert set(body["retained_candidate_ids"]) == {"c-pub-1", "c-pub-2"}

    with Session(engine) as db:  # type: ignore[arg-type]
        events = db.scalars(select(AuditEvent).where(AuditEvent.deal_id == "deal-pub")).all()
        # The resolution, then the chosen value becoming the accepted value of the fact.
        assert [e.action for e in events] == ["CONFLICT_RESOLVED", "EVIDENCE_ACCEPT"]
        assert events[0].ref_id == "conf-pub"
        assert events[1].after_json["candidate_id"] == body["chosen_candidate_id"]
        assert verify_chain(db, "deal-pub")["valid"] is True
        accepted = db.scalars(
            select(AcceptedValue).where(AcceptedValue.deal_id == "deal-pub")
        ).all()
        assert [(a.candidate_id, a.version) for a in accepted] == [(body["chosen_candidate_id"], 1)]


def test_confidentiality_and_deal_ownership_enforced(
    security_env: tuple[TestClient, object],
) -> None:
    client, _ = security_env
    # Another MAKER cannot resolve maker-1's deal
    r_other_maker = client.post(
        "/api/v1/conflicts/conf-pub/decision",
        headers={"X-Acting-User": "maker-2"},
        json={
            "chosen_candidate_id": "c-pub-1",
            "reason": "Other maker attempt",
            "version": 1,
        },
    )
    assert r_other_maker.status_code == 403
    assert r_other_maker.json()["code"] == "ROLE_FORBIDDEN"

    # MAKER cannot resolve CONFIDENTIAL conflict
    r_maker_conf = client.post(
        "/api/v1/conflicts/conf-conf/decision",
        headers={"X-Acting-User": "maker-1"},
        json={
            "chosen_candidate_id": "c-conf-1",
            "reason": "Maker on confidential",
            "version": 1,
        },
    )
    assert r_maker_conf.status_code == 403
    assert r_maker_conf.json()["code"] == "ROLE_FORBIDDEN"

    # Unknown confidentiality label fails closed even for CHECKER
    r_unk = client.post(
        "/api/v1/conflicts/conf-unk/decision",
        headers={"X-Acting-User": "checker-1"},
        json={
            "chosen_candidate_id": "c-unk-1",
            "reason": "Checker on unknown label",
            "version": 1,
        },
    )
    assert r_unk.status_code == 403
    assert r_unk.json()["code"] == "ROLE_FORBIDDEN"

    # CHECKER can resolve CONFIDENTIAL conflict
    r_checker_conf = client.post(
        "/api/v1/conflicts/conf-conf/decision",
        headers={"X-Acting-User": "checker-1"},
        json={
            "chosen_candidate_id": "c-conf-1",
            "reason": "Checker verified limit",
            "version": 1,
        },
    )
    assert r_checker_conf.status_code == 200


def test_input_bounds_and_optimistic_concurrency(
    security_env: tuple[TestClient, object],
) -> None:
    client, engine = security_env

    # Oversized reason (>2000) -> 422
    r_long_reason = client.post(
        "/api/v1/conflicts/conf-pub/decision",
        headers={"X-Acting-User": "maker-1"},
        json={"chosen_candidate_id": "c-pub-1", "reason": "x" * 2001, "version": 1},
    )
    assert r_long_reason.status_code == 422

    # Invalid conflict_id chars or length -> 422
    r_bad_id = client.post(
        "/api/v1/conflicts/" + ("a" * 65) + "/decision",
        headers={"X-Acting-User": "maker-1"},
        json={
            "chosen_candidate_id": "c-pub-1",
            "reason": "Valid reason length",
            "version": 1,
        },
    )
    assert r_bad_id.status_code == 422

    # Wrong optimistic version -> 409 STATE_INVALID
    r_wrong_ver = client.post(
        "/api/v1/conflicts/conf-pub/decision",
        headers={"X-Acting-User": "maker-1"},
        json={
            "chosen_candidate_id": "c-pub-1",
            "reason": "Valid reason length",
            "version": 2,
        },
    )
    assert r_wrong_ver.status_code == 409
    assert r_wrong_ver.json()["code"] == "STATE_INVALID"

    # First valid decision succeeds, second with version=1 fails 409
    r_ok = client.post(
        "/api/v1/conflicts/conf-pub/decision",
        headers={"X-Acting-User": "maker-1"},
        json={
            "chosen_candidate_id": "c-pub-1",
            "reason": "Valid reason length",
            "version": 1,
        },
    )
    assert r_ok.status_code == 200

    r_stale = client.post(
        "/api/v1/conflicts/conf-pub/decision",
        headers={"X-Acting-User": "checker-1"},
        json={
            "chosen_candidate_id": "c-pub-2",
            "reason": "Concurrent stale post",
            "version": 1,
        },
    )
    assert r_stale.status_code == 409
    assert r_stale.json()["code"] == "STATE_INVALID"

    with Session(engine) as db:  # type: ignore[arg-type]
        decisions = db.scalars(
            select(ConflictDecision).where(ConflictDecision.conflict_id == "conf-pub")
        ).all()
        assert len(decisions) == 1
        members = db.scalars(
            select(ConflictMember).where(ConflictMember.conflict_id == "conf-pub")
        ).all()
        assert len(members) == 2
