"""Contract tests for PATCH /api/v1/deals/{deal_id}."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

MAKER = {"X-Acting-User": "u-maker"}
CHECKER = {"X-Acting-User": "u-checker"}
REVIEWER = {"X-Acting-User": "u-reviewer"}
AUDITOR = {"X-Acting-User": "u-auditor"}
AI = {"X-Acting-User": "u-ai"}


def _app(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> FastAPI:
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path / 'deals.db'}")
    monkeypatch.setenv("ALLOW_ACTING_USER_HEADER", "true")
    from app.main import create_app

    return create_app(init_on_create=True)


def _create_deal(client: TestClient) -> str:
    resp = client.post(
        "/api/v1/deals",
        json={
            "name": "SYNTHETIC Deal",
            "issuer": "SYNTHETIC Issuer Ltd",
            "board": "MAINBOARD",
        },
        headers=MAKER,
    )
    assert resp.status_code == 201, resp.text
    return str(resp.json()["result"]["deal_id"])


@pytest.mark.contract
def test_patch_deal_updates_board_policy_pack_and_template_with_audit(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    app = _app(monkeypatch, tmp_path)
    client = TestClient(app)
    deal_id = _create_deal(client)

    resp = client.patch(
        f"/api/v1/deals/{deal_id}",
        json={"board": "SME", "policy_pack_id": "pack-1", "template_id": "tpl-sme"},
        headers=MAKER,
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert set(body) == {"status", "result", "evidence", "exceptions", "meta"}
    res = body["result"]
    assert res["deal_id"] == deal_id
    assert res["board"] == "SME"
    assert res["policy_pack_id"] == "pack-1"
    assert res["template_id"] == "tpl-sme"

    fetched = client.get(f"/api/v1/deals/{deal_id}", headers=MAKER)
    assert fetched.status_code == 200
    assert fetched.json()["result"]["board"] == "SME"
    assert fetched.json()["result"]["policy_pack_id"] == "pack-1"
    assert fetched.json()["result"]["template_id"] == "tpl-sme"

    audit = client.get(f"/api/v1/deals/{deal_id}/audit", headers=MAKER)
    assert audit.status_code == 200
    actions = [item["action"] for item in audit.json()["result"]["items"]]
    assert "deal.update" in actions
    verify = client.get(f"/api/v1/deals/{deal_id}/audit/verify", headers=MAKER)
    assert verify.status_code == 200
    assert verify.json()["result"]["valid"] is True


@pytest.mark.contract
def test_patch_deal_refuses_ai_and_read_only_roles(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    app = _app(monkeypatch, tmp_path)
    client = TestClient(app)
    deal_id = _create_deal(client)

    for headers in (AI, REVIEWER, AUDITOR):
        resp = client.patch(
            f"/api/v1/deals/{deal_id}",
            json={"board": "SME"},
            headers=headers,
        )
        assert resp.status_code == 403, resp.text


@pytest.mark.contract
def test_patch_deal_validates_payload_and_missing_deal(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    app = _app(monkeypatch, tmp_path)
    client = TestClient(app)
    deal_id = _create_deal(client)

    for payload in ({}, {"board": "OTHER"}, {"extra": "bad"}, {"policy_pack_id": ""}):
        resp = client.patch(f"/api/v1/deals/{deal_id}", json=payload, headers=MAKER)
        assert resp.status_code == 422, resp.text

    missing = client.patch("/api/v1/deals/no-such-deal", json={"board": "SME"}, headers=MAKER)
    assert missing.status_code == 404
