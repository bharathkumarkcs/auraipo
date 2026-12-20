"""Workflow HTTP contracts on a synthetic deal."""

import time
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any, cast

import pytest
from app.main import create_app
from app.models.base import utc_now
from app.models.deals import Deal
from app.models.fields import AcceptedValue, FieldCandidate
from app.models.policy import ComplianceResult, ComplianceRun, PolicyPack, PolicyRule
from app.models.review import User
from fastapi import FastAPI
from fastapi.testclient import TestClient

DEAL = "/api/v1/deals/synthetic-workflow"


def _next_millisecond(after: datetime | None = None) -> datetime:
    """Advance past `after` (or current ms) so utc_now()-stamped events sort strictly later."""
    baseline = after if after is not None else utc_now()
    while utc_now() <= baseline:
        time.sleep(0.001)
    return utc_now()


def _headers(role: str) -> dict[str, str]:
    return {"X-Acting-User": f"u-{role}"}


@pytest.fixture
def workflow_client() -> Iterator[TestClient]:
    app = create_app()
    with TestClient(app) as client:
        with app.state.session_factory() as db:
            db.add(
                Deal(
                    id="synthetic-workflow",
                    name="SYNTHETIC",
                    issuer="SYNTHETIC",
                    board="MAINBOARD",
                    created_by="u-maker",
                    state="DRAFT_READY",
                )
            )
            maker = db.get(User, "u-maker")
            assert maker is not None
            maker.role_set = ["MAKER", "CHECKER"]
            db.add(
                PolicyPack(
                    id="synthetic-workflow-pack",
                    name="SYNTHETIC",
                    board="MAINBOARD",
                    status="APPROVED",
                    sha256="a" * 64,
                )
            )
            db.flush()
            db.add(
                FieldCandidate(
                    id="synthetic-workflow-field",
                    deal_id="synthetic-workflow",
                    field_key="pat",
                    value_decimal=Decimal(1),
                    unit_canonical="INR",
                    pdf_page_index=1,
                    reader="RULE",
                )
            )
            db.add(
                PolicyRule(
                    id="synthetic-workflow-rule",
                    pack_id="synthetic-workflow-pack",
                    rule_key="SYNTHETIC",
                    input_ref="pat",
                    operator="GT",
                    threshold=Decimal(0),
                )
            )
            db.add(
                ComplianceRun(
                    id="synthetic-workflow-run",
                    deal_id="synthetic-workflow",
                    pack_id="synthetic-workflow-pack",
                )
            )
            db.flush()
            db.add(
                AcceptedValue(
                    deal_id="synthetic-workflow",
                    field_key="pat",
                    candidate_id="synthetic-workflow-field",
                    accepted_by="u-maker",
                )
            )
            db.add(
                ComplianceResult(
                    run_id="synthetic-workflow-run",
                    rule_id="synthetic-workflow-rule",
                    verdict="PASS",
                )
            )
            db.commit()
        yield client


@pytest.mark.parametrize(
    ("method", "path", "params", "body"),
    [
        ("POST", "/transition", {}, {"action": "submit_maker"}),
        ("POST", "/replay", {"as_of": datetime.now(UTC).isoformat()}, None),
        ("GET", "/versions", {}, None),
        ("GET", "/diff", {"a": "v1.0", "b": "v1.1"}, None),
        ("GET", "/conflicts", {}, None),
    ],
)
def test_workflow_rejects_ai_and_fences_deal_access(
    workflow_client: TestClient,
    method: str,
    path: str,
    params: dict[str, str],
    body: dict[str, Any] | None,
) -> None:
    response = workflow_client.request(
        method, DEAL + path, params=params, json=body, headers=_headers("ai")
    )
    assert response.status_code == 403
    response = workflow_client.request(
        method,
        DEAL.replace("synthetic-workflow", "unknown") + path,
        params=params,
        json=body,
        headers=_headers("maker"),
    )
    assert response.status_code == 404


def test_versioned_transitions_separate_roles_and_support_replay(
    workflow_client: TestClient,
) -> None:
    client = workflow_client
    transition = DEAL + "/transition"
    assert (
        client.post(
            transition, headers=_headers("checker"), json={"action": "submit_maker"}
        ).status_code
        == 403
    )
    assert (
        client.post(transition, headers=_headers("maker"), json={"action": "unknown"}).status_code
        == 422
    )
    headers = {**_headers("maker"), "Idempotency-Key": "synthetic-submit"}
    body = {"action": "submit_maker", "comment": "Synthetic review complete"}
    submitted = client.post(transition, headers=headers, json=body)
    assert submitted.status_code == 200, submitted.text
    assert client.post(transition, headers=headers, json=body).json() == submitted.json()
    before = _next_millisecond()
    self_approval = client.post(
        transition, headers=_headers("maker"), json={"action": "sign_checker"}
    )
    assert self_approval.status_code == 403
    assert self_approval.json()["exceptions"][0]["code"] == "SELF_APPROVAL"
    _next_millisecond(before)
    signed = client.post(transition, headers=_headers("checker"), json={"action": "sign_checker"})
    assert signed.status_code == 200
    approved = client.post(transition, headers=_headers("approver"), json={"action": "approve"})
    assert approved.status_code == 200
    assert approved.json()["result"]["to"] == "IC_READY"
    versions = client.get(DEAL + "/versions", headers=_headers("maker")).json()["result"]["items"]
    assert [item["version"] for item in versions] == ["v1.0", "v1.1", "v1.2"]
    diff = client.get(DEAL + "/diff", params={"a": "v1.0", "b": "v1.2"}, headers=_headers("maker"))
    assert diff.json()["result"]["changes"] == {"state": ["MAKER_APPROVED", "IC_READY"]}
    cutoff = client.post(
        DEAL + "/replay",
        params={"as_of": before.isoformat()},
        headers=_headers("maker"),
    )
    assert cutoff.json()["result"]["state"] == "MAKER_APPROVED"
    assert (
        client.post(
            DEAL + "/replay", params={"as_of": "invalid"}, headers=_headers("maker")
        ).status_code
        == 422
    )
    assert (
        client.get(DEAL + "/diff", params={"a": "invalid"}, headers=_headers("maker")).status_code
        == 422
    )
    assert (
        client.get(DEAL + "/conflicts", headers=_headers("maker")).json()["result"]["items"] == []
    )
    audit = client.get(DEAL + "/audit/verify", headers=_headers("maker")).json()["result"]
    assert audit["valid"] and audit["count"] == 4


def test_replay_excludes_evidence_before_deal_exists(
    workflow_client: TestClient,
) -> None:
    before = datetime.now(UTC) - timedelta(days=1)
    response = workflow_client.post(
        DEAL + "/replay",
        params={"as_of": before.isoformat()},
        headers=_headers("maker"),
    )
    assert response.status_code == 404


def test_replay_does_not_use_state_from_a_later_transition(
    workflow_client: TestClient,
) -> None:
    client = workflow_client
    cutoff = _next_millisecond()
    _next_millisecond(cutoff)
    submitted = client.post(
        DEAL + "/transition", headers=_headers("maker"), json={"action": "submit_maker"}
    )
    assert submitted.status_code == 200
    replayed = client.post(
        DEAL + "/replay",
        params={"as_of": cutoff.isoformat()},
        headers=_headers("maker"),
    )
    assert replayed.json()["result"]["state"] == "CREATED"
    assert replayed.json()["result"]["version"] is None


def test_checker_can_reject_and_requires_a_reason(workflow_client: TestClient) -> None:
    client = workflow_client
    path = DEAL + "/transition"
    submitted = client.post(path, headers=_headers("maker"), json={"action": "submit_maker"})
    assert submitted.status_code == 200
    missing = client.post(path, headers=_headers("checker"), json={"action": "reject"})
    assert missing.status_code == 422
    assert missing.json()["exceptions"][0]["code"] == "REASON_REQUIRED"
    rejected = client.post(
        path,
        headers=_headers("checker"),
        json={"action": "reject", "comment": "Recheck evidence"},
    )
    assert rejected.status_code == 200
    assert rejected.json()["result"]["to"] == "DRAFT_READY"
    readiness = client.get(DEAL + "/readiness", headers=_headers("maker"))
    assert "MAKER_CHECKER" in readiness.json()["result"]["open_gates"]


def _accept(client: TestClient, candidate_id: str, field: str, value: str, version: int) -> None:
    with cast(FastAPI, client.app).state.session_factory() as db:
        db.add(
            FieldCandidate(
                id=candidate_id,
                deal_id="synthetic-workflow",
                field_key=field,
                value_decimal=Decimal(value),
                unit_canonical="INR",
                pdf_page_index=version + 4,
                reader="HUMAN",
            )
        )
        db.flush()
        db.add(
            AcceptedValue(
                deal_id="synthetic-workflow",
                field_key=field,
                candidate_id=candidate_id,
                version=version,
                accepted_by="u-maker",
                reason="SYNTHETIC correction",
            )
        )
        db.commit()


def test_replay_and_diff_across_three_versions_report_only_changed_fields(
    workflow_client: TestClient,
) -> None:
    """R13: three versions; each diff names only the fields that changed, with sources."""
    client = workflow_client
    path = DEAL + "/transition"
    assert client.post(path, headers=_headers("maker"), json={"action": "submit_maker"}).is_success
    _next_millisecond()
    _accept(client, "synthetic-pat-v2", "pat", "2", 2)
    middle = _next_millisecond()
    _next_millisecond(middle)  # the next transition is stamped after the cutoff
    assert client.post(
        path, headers=_headers("checker"), json={"action": "sign_checker"}
    ).is_success
    _next_millisecond()
    _accept(client, "synthetic-pat-v3", "pat", "3", 3)
    _accept(client, "synthetic-revenue", "revenue", "40", 1)
    _next_millisecond()
    assert client.post(path, headers=_headers("approver"), json={"action": "approve"}).is_success

    versions = client.get(DEAL + "/versions", headers=_headers("maker")).json()["result"]["items"]
    assert [item["version"] for item in versions] == ["v1.0", "v1.1", "v1.2"]

    def diff(a: str, b: str) -> dict[str, Any]:
        response = client.get(DEAL + "/diff", params={"a": a, "b": b}, headers=_headers("maker"))
        assert response.status_code == 200, response.text
        changes: dict[str, Any] = response.json()["result"]["changes"]
        return changes

    def source(candidate: str, value: str, page: int) -> dict[str, str]:
        return {
            "candidate_id": candidate,
            "document_id": "",
            "value": value,
            "unit": "INR",
            "page": str(page),
        }

    first = diff("v1.0", "v1.1")
    assert set(first) == {"state", "fields:pat@STATIC"}
    old, new = first["fields:pat@STATIC"]
    assert {k: v for k, v in old.items() if k != "accepted_value_id"} == source(
        "synthetic-workflow-field", "1", 1
    )
    assert {k: v for k, v in new.items() if k != "accepted_value_id"} == source(
        "synthetic-pat-v2", "2", 6
    )
    second = diff("v1.1", "v1.2")
    assert set(second) == {"state", "fields:pat@STATIC", "fields:revenue@STATIC"}
    assert second["fields:revenue@STATIC"][0] is None  # added, not changed
    assert second["fields:revenue@STATIC"][1]["candidate_id"] == "synthetic-revenue"
    assert second["fields:pat@STATIC"][1]["value"] == "3"
    whole = diff("v1.0", "v1.2")
    assert set(whole) == {"state", "fields:pat@STATIC", "fields:revenue@STATIC"}
    assert whole["fields:pat@STATIC"][0]["value"] == "1"
    assert whole["fields:pat@STATIC"][1]["value"] == "3"
    assert diff("v1.1", "v1.1") == {}
    assert "verdicts:SYNTHETIC" not in whole  # the unchanged verdict is not reported

    replayed = client.post(
        DEAL + "/replay",
        params={"as_of": middle.isoformat()},
        headers=_headers("maker"),
    ).json()["result"]
    assert replayed["version"] == "v1.0"
    assert replayed["fields"]["pat@STATIC"]["value"] == "2"
    assert "revenue@STATIC" not in replayed["fields"]
