"""Open desk mode (AURA_OPEN_DESK): no sign-in, and every visitor gets a private workspace.

Each browser without a session becomes a new guest user. A guest sees and changes only the deals
it created, whatever roles it holds, so three people on one link never see each other's work.
Guests cannot change shared settings (admin config, keys, policy-pack approval). The AI account
still cannot decide anything, and the mode is off unless switched on.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

GUEST_ROLES = {"MAKER", "CHECKER", "APPROVER", "REVIEWER", "AUDITOR"}


def _app(monkeypatch: pytest.MonkeyPatch, tmp_path: Path, open_desk: bool) -> FastAPI:
    monkeypatch.delenv("ALLOW_ACTING_USER_HEADER", raising=False)
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path / 'desk.db'}")
    if open_desk:
        monkeypatch.setenv("AURA_OPEN_DESK", "true")
    else:
        monkeypatch.delenv("AURA_OPEN_DESK", raising=False)
    from app.main import create_app

    return create_app(init_on_create=True)


def _me(client: TestClient) -> dict[str, object]:
    resp = client.get("/api/v1/auth/me")
    assert resp.status_code == 200
    user: dict[str, object] = resp.json()["result"]["user"]
    return user


def _new_deal(client: TestClient, name: str) -> str:
    resp = client.post(
        "/api/v1/deals",
        json={"name": name, "issuer": f"{name} Ltd", "board": "MAINBOARD"},
        headers={"Idempotency-Key": f"create-{name}"},
    )
    assert resp.status_code in (200, 201), resp.text
    deal_id: str = resp.json()["result"]["deal_id"]
    return deal_id


@pytest.mark.security
def test_each_visitor_gets_a_new_private_guest_user(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    app = _app(monkeypatch, tmp_path, open_desk=True)
    alice, bob = TestClient(app), TestClient(app)

    first = _me(alice)
    assert str(first["id"]).startswith("guest-")
    assert _me(alice)["id"] == first["id"], "the same browser keeps its workspace"
    assert _me(bob)["id"] != first["id"], "another browser gets its own workspace"

    roles = set(first["role_set"])  # type: ignore[call-overload]
    assert roles == GUEST_ROLES
    assert not roles & {"AI", "ADMIN", "POLICY_OWNER"}


@pytest.mark.security
def test_a_guest_never_sees_another_guests_deal(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    app = _app(monkeypatch, tmp_path, open_desk=True)
    alice, bob = TestClient(app), TestClient(app)
    _me(alice)
    _me(bob)
    deal_id = _new_deal(alice, "Alpha")

    assert [d["deal_id"] for d in alice.get("/api/v1/deals").json()["result"]["items"]] == [deal_id]
    assert bob.get("/api/v1/deals").json()["result"]["items"] == []
    for path in (
        f"/api/v1/deals/{deal_id}",
        f"/api/v1/deals/{deal_id}/documents",
        f"/api/v1/deals/{deal_id}/audit",
        f"/api/v1/deals/{deal_id}/audit/verify",
        f"/api/v1/deals/{deal_id}/evidence/fields",
        f"/api/v1/deals/{deal_id}/conflicts",
        f"/api/v1/deals/{deal_id}/exceptions",
        f"/api/v1/deals/{deal_id}/candidates",
    ):
        resp = bob.get(path)
        assert resp.status_code in (403, 404), f"{path} leaked: {resp.status_code}"
    patch = bob.patch(f"/api/v1/deals/{deal_id}", json={"board": "SME"})
    assert patch.status_code in (403, 404)
    assert alice.get(f"/api/v1/deals/{deal_id}").status_code == 200


@pytest.mark.security
def test_guests_are_not_listed_and_cannot_change_shared_settings(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    app = _app(monkeypatch, tmp_path, open_desk=True)
    alice = TestClient(app)
    _me(alice)
    ids = [u["id"] for u in alice.get("/api/v1/users").json()["result"]["items"]]
    assert not any(str(i).startswith("guest-") for i in ids)
    resp = alice.put(
        "/api/v1/admin/config",
        json={"key": "llm_mode", "value": "off", "reason": "guest must not change this"},
    )
    assert resp.status_code in (403, 404)


@pytest.mark.security
def test_open_desk_is_off_by_default(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    client = TestClient(_app(monkeypatch, tmp_path, open_desk=False))
    assert client.get("/api/v1/deals").status_code == 401


@pytest.mark.security
def test_open_desk_never_lets_the_ai_account_decide() -> None:
    from app.errors import AppError
    from app.review.roles import Action, check_permission

    for action in (
        Action.ACCEPT_OR_CORRECT_VALUE,
        Action.RESOLVE_CONFLICT,
        Action.SIGN_CHECKER,
        Action.APPROVE_IC_READY,
        Action.APPROVE_POLICY_PACK,
    ):
        with pytest.raises(AppError):
            check_permission(["AI"], action)
