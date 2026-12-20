"""Unit and contract tests for P1.5 seeded users, role matrix (E.4), and errors (E.3)."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

ALL_ROLES = (
    "MAKER",
    "CHECKER",
    "APPROVER",
    "REVIEWER",
    "POLICY_OWNER",
    "ADMIN",
    "AUDITOR",
    "AI",
)

# Exact truth table from Spec Annex E.4
EXPECTED_MATRIX: dict[str, set[str]] = {
    "CREATE_DEAL_OR_UPLOAD": {"MAKER", "CHECKER", "ADMIN"},
    "RUN_PIPELINE": {"MAKER", "CHECKER", "ADMIN", "AI"},
    "WRITE_CANDIDATES": {"MAKER", "CHECKER", "AI"},
    "ACCEPT_OR_CORRECT_VALUE": {"MAKER", "CHECKER"},
    "RESOLVE_CONFLICT": {"MAKER", "CHECKER"},
    "DRAFT_NOTE_SECTIONS": {"MAKER", "CHECKER", "AI"},
    "SUBMIT_MAKER": {"MAKER"},
    "SIGN_CHECKER": {"CHECKER"},
    "APPROVE_IC_READY": {"APPROVER"},
    "APPROVE_POLICY_PACK": {"POLICY_OWNER"},
    "CHANGE_CONFIG_OR_KEYS": {"ADMIN"},
    "READ_AUDIT_REPLAY_EXPORT": {
        "MAKER",
        "CHECKER",
        "APPROVER",
        "REVIEWER",
        "POLICY_OWNER",
        "ADMIN",
        "AUDITOR",
    },
}


@pytest.mark.unit
@pytest.mark.parametrize("action,allowed_roles", list(EXPECTED_MATRIX.items()))
def test_t_api_role_matrix_every_row_e4(action: str, allowed_roles: set[str]) -> None:
    """T-API: Permission matrix matches every cell of Spec Annex E.4."""
    from app.errors import AppError
    from app.review.roles import Action, check_permission

    act = Action(action)
    for role in ALL_ROLES:
        if role in allowed_roles:
            check_permission([role], act)
        else:
            with pytest.raises(AppError) as exc:
                check_permission([role], act)
            expected_code = "AI_ACTOR_FORBIDDEN" if role == "AI" else "ROLE_FORBIDDEN"
            assert exc.value.code == expected_code
            assert exc.value.http_status == 403


@pytest.mark.unit
def test_t_api_maker_not_checker_and_policy_self_approval_blocked() -> None:
    """T-API / BR-07: Maker != checker and policy author != approver enforced."""
    from app.errors import AppError
    from app.review.roles import ensure_distinct_actor

    # Same user blocked
    with pytest.raises(AppError) as exc:
        ensure_distinct_actor(acting_user_id="u-dual", prior_user_id="u-dual", context="checker")
    assert exc.value.code == "SELF_APPROVAL"
    assert exc.value.http_status == 403

    # Different user allowed
    ensure_distinct_actor(acting_user_id="u-checker", prior_user_id="u-maker", context="checker")


@pytest.mark.unit
def test_t_api_confidentiality_access() -> None:
    """Confidentiality levels map to roles accurately."""
    from app.review.roles import can_view_confidentiality

    assert can_view_confidentiality(["MAKER"], "PUBLIC") is True
    assert can_view_confidentiality(["MAKER"], "CONFIDENTIAL") is False
    assert can_view_confidentiality(["AUDITOR"], "CONFIDENTIAL") is True


@pytest.mark.unit
@pytest.mark.parametrize(
    "role,expected",
    [
        ("MAKER", {"PUBLIC": True, "INTERNAL": True, "CONFIDENTIAL": False}),
        ("CHECKER", {"PUBLIC": True, "INTERNAL": True, "CONFIDENTIAL": True}),
        ("APPROVER", {"PUBLIC": True, "INTERNAL": True, "CONFIDENTIAL": True}),
        ("REVIEWER", {"PUBLIC": True, "INTERNAL": True, "CONFIDENTIAL": False}),
        ("POLICY_OWNER", {"PUBLIC": True, "INTERNAL": True, "CONFIDENTIAL": True}),
        ("ADMIN", {"PUBLIC": True, "INTERNAL": True, "CONFIDENTIAL": True}),
        ("AUDITOR", {"PUBLIC": True, "INTERNAL": True, "CONFIDENTIAL": True}),
        ("AI", {"PUBLIC": True, "INTERNAL": False, "CONFIDENTIAL": False}),
    ],
)
def test_fr_rv_06_full_confidentiality_matrix(role: str, expected: dict[str, bool]) -> None:
    """FR-RV-06 / P7.3: Every role x confidentiality level enforces configured visibility."""
    from app.errors import AppError
    from app.review.roles import can_view_confidentiality, require_confidentiality

    for level, allowed in expected.items():
        assert can_view_confidentiality([role], level) is allowed
        assert can_view_confidentiality([role], level.lower()) is allowed
        if allowed:
            require_confidentiality([role], level, context="doc-1")
        else:
            with pytest.raises(AppError) as exc:
                require_confidentiality([role], level, context="doc-1")
            expected_code = "AI_ACTOR_FORBIDDEN" if role == "AI" else "ROLE_FORBIDDEN"
            assert exc.value.code == expected_code
            assert exc.value.http_status == 403


@pytest.mark.unit
def test_fr_rv_06_unknown_level_fails_closed_and_filters_items() -> None:
    """P7.3: Unknown confidentiality fails closed; filter_by_confidentiality hides restricted."""
    from app.errors import AppError
    from app.review.roles import (
        can_view_confidentiality,
        filter_by_confidentiality,
        require_confidentiality,
    )

    assert can_view_confidentiality(["ADMIN"], "TOP_SECRET") is False
    assert can_view_confidentiality(["ADMIN"], "") is False
    with pytest.raises(AppError) as exc:
        require_confidentiality(["ADMIN"], "TOP_SECRET", context="doc-x")
    assert exc.value.code == "ROLE_FORBIDDEN"

    # Hybrid ["MAKER", "AI"] still blocked by AI restriction on non-PUBLIC
    with pytest.raises(AppError) as ai_exc:
        require_confidentiality(["MAKER", "AI"], "INTERNAL", context="doc-x")
    assert ai_exc.value.code == "AI_ACTOR_FORBIDDEN"

    docs = [
        {"id": "d1", "confidentiality": "PUBLIC"},
        {"id": "d2", "confidentiality": "INTERNAL"},
        {"id": "d3", "confidentiality": "CONFIDENTIAL"},
        {"id": "d4", "confidentiality": "UNKNOWN_LEVEL"},
    ]
    maker_visible = filter_by_confidentiality(["MAKER"], docs, lambda d: d["confidentiality"])
    assert [d["id"] for d in maker_visible] == ["d1", "d2"]

    ai_visible = filter_by_confidentiality(["AI"], docs, lambda d: d["confidentiality"])
    assert [d["id"] for d in ai_visible] == ["d1"]

    checker_visible = filter_by_confidentiality(["CHECKER"], docs, lambda d: d["confidentiality"])
    assert [d["id"] for d in checker_visible] == ["d1", "d2", "d3"]


@pytest.mark.contract
def test_t_api_seeded_users_and_header_enforcement(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """T-API: Seeded users returned at /api/v1/users; X-Acting-User enforces permissions."""
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path / 'roles.db'}")
    from app.main import create_app

    client = TestClient(create_app())

    users_resp = client.get("/api/v1/users")
    assert users_resp.status_code == 200
    items = {u["id"]: u for u in users_resp.json()["result"]["items"]}
    assert {
        "u-maker",
        "u-checker",
        "u-approver",
        "u-admin",
        "u-auditor",
        "u-ai",
    }.issubset(items.keys())

    # Maker cannot update admin config -> 403 ROLE_FORBIDDEN
    forbidden = client.put(
        "/api/v1/admin/config",
        headers={"X-Acting-User": "u-maker"},
        json={"key": "MAX_PDF_PAGES", "value": 850, "reason": "unauthorized"},
    )
    assert forbidden.status_code == 403
    assert forbidden.json()["exceptions"][0]["code"] == "ROLE_FORBIDDEN"

    # AI actor cannot update admin config -> 403 AI_ACTOR_FORBIDDEN
    ai_forbidden = client.put(
        "/api/v1/admin/config",
        headers={"X-Acting-User": "u-ai"},
        json={"key": "MAX_PDF_PAGES", "value": 850, "reason": "ai attempt"},
    )
    assert ai_forbidden.status_code == 403
    assert ai_forbidden.json()["exceptions"][0]["code"] == "AI_ACTOR_FORBIDDEN"

    # Unknown user -> 403 ROLE_FORBIDDEN
    unknown = client.put(
        "/api/v1/admin/config",
        headers={"X-Acting-User": "u-nobody"},
        json={"key": "MAX_PDF_PAGES", "value": 850, "reason": "unknown"},
    )
    assert unknown.status_code == 403

    # Missing X-Acting-User header -> 403 ROLE_FORBIDDEN
    missing_hdr = client.put(
        "/api/v1/admin/config",
        json={"key": "MAX_PDF_PAGES", "value": 850, "reason": "missing header"},
    )
    assert missing_hdr.status_code == 403
