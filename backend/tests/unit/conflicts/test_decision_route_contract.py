"""P5.3 route authorization and error contract on SQLite."""

from collections.abc import Iterator
from decimal import Decimal
from pathlib import Path

import pytest
from app.api.routes_conflicts import router
from app.db import get_db
from app.errors import AppError
from app.models import Base
from app.models.conflicts import Conflict, ConflictMember
from app.models.deals import Deal
from app.models.fields import FieldCandidate
from app.models.review import User
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.testclient import TestClient
from httpx2 import Response
from sqlalchemy import create_engine
from sqlalchemy.orm import Session


@pytest.fixture
def client(tmp_path: Path) -> Iterator[TestClient]:
    engine = create_engine(
        f"sqlite:///{tmp_path / 'route.sqlite'}",
        connect_args={"check_same_thread": False},
    )
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        db.add_all(
            [
                User(id="maker", display_name="Maker", role_set=["MAKER"], active=True),
                User(
                    id="checker",
                    display_name="Checker",
                    role_set=["CHECKER"],
                    active=True,
                ),
                User(id="ai", display_name="AI", role_set=["AI"], active=True),
                User(
                    id="ai-maker",
                    display_name="AI Maker",
                    role_set=["AI", "MAKER"],
                    active=True,
                ),
                User(
                    id="auditor",
                    display_name="Auditor",
                    role_set=["AUDITOR"],
                    active=True,
                ),
                User(
                    id="inactive",
                    display_name="Inactive",
                    role_set=["MAKER"],
                    active=False,
                ),
                Deal(
                    id="deal",
                    name="SYNTHETIC",
                    issuer="SYNTHETIC",
                    board="MAINBOARD",
                    created_by="maker",
                ),
                FieldCandidate(
                    id="a",
                    deal_id="deal",
                    field_key="pat",
                    reader="A",
                    value_decimal=Decimal("50.88"),
                ),
                FieldCandidate(
                    id="b",
                    deal_id="deal",
                    field_key="pat",
                    reader="B",
                    value_decimal=Decimal("52.9"),
                ),
                FieldCandidate(
                    id="other",
                    deal_id="deal",
                    field_key="pat",
                    reader="B",
                    value_decimal=Decimal("99"),
                ),
                Conflict(id="open", deal_id="deal", field_key="pat", kind="VALUE"),
                Conflict(
                    id="closed",
                    deal_id="deal",
                    field_key="pat",
                    kind="VALUE",
                    status="RESOLVED",
                ),
                ConflictMember(conflict_id="open", candidate_id="a", ladder_rank=1),
                ConflictMember(conflict_id="open", candidate_id="b", ladder_rank=2),
                ConflictMember(conflict_id="closed", candidate_id="a", ladder_rank=1),
                ConflictMember(conflict_id="closed", candidate_id="b", ladder_rank=2),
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
    with TestClient(app) as test_client:
        yield test_client
    engine.dispose()


def post(
    client: TestClient,
    conflict_id: str = "open",
    actor: str | None = "maker",
    candidate: str = "a",
    reason: str = "Verified source page",
) -> Response:
    headers = {"X-Acting-User": actor} if actor is not None else {}
    return client.post(
        f"/api/v1/conflicts/{conflict_id}/decision",
        headers=headers,
        json={"chosen_candidate_id": candidate, "reason": reason},
    )


@pytest.mark.parametrize(
    "actor,code",
    [
        (None, "ROLE_FORBIDDEN"),
        ("missing", "ROLE_FORBIDDEN"),
        ("inactive", "ROLE_FORBIDDEN"),
        ("ai", "AI_ACTOR_FORBIDDEN"),
        ("ai-maker", "AI_ACTOR_FORBIDDEN"),
        ("auditor", "ROLE_FORBIDDEN"),
    ],
)
def test_auth_and_role_denials(client: TestClient, actor: str | None, code: str) -> None:
    result = post(client, actor=actor)
    assert result.status_code == 403
    assert result.json()["code"] == code


def test_checker_can_decide_and_values_remain(client: TestClient) -> None:
    result = post(client, actor="checker")
    assert result.status_code == 200
    assert set(result.json()["result"]["retained_candidate_ids"]) == {"a", "b"}


@pytest.mark.parametrize(
    "conflict_id,candidate,reason,code,status",
    [
        ("missing", "a", "Verified source page", "NOT_FOUND", 404),
        ("closed", "a", "Verified source page", "STATE_INVALID", 409),
        ("open", "other", "Verified source page", "VALIDATION_ERROR", 422),
        ("open", "a", "            ", "REASON_REQUIRED", 422),
    ],
)
def test_decision_error_cases(
    client: TestClient,
    conflict_id: str,
    candidate: str,
    reason: str,
    code: str,
    status: int,
) -> None:
    result = post(client, conflict_id=conflict_id, candidate=candidate, reason=reason)
    assert result.status_code == status
    assert result.json()["code"] == code


def test_short_reason_schema_error(client: TestClient) -> None:
    result = post(client, reason="short")
    assert result.status_code == 422
