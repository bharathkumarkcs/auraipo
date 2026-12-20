"""Pytest configuration: per-test DB/artifacts isolation and shared auth helpers."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

TEST_DEMO_PASSWORD = "Aura-Synthetic-Login-2026!"

TESTS_DIR = Path(__file__).resolve().parent
# Folder -> marker. CI selects tests by marker (`-m "unit or contract or module"`), so a test
# that carries no kind marker would silently drop out of CI; its folder already says its kind.
FOLDER_MARKERS = ("unit", "contract", "module", "security", "e2e")


def pytest_collection_modifyitems(items: list[pytest.Item]) -> None:
    """Give every test without a kind marker the marker of its top folder under tests/."""
    for item in items:
        if any(item.get_closest_marker(name) for name in FOLDER_MARKERS):
            continue
        try:
            folder = Path(str(item.path)).resolve().relative_to(TESTS_DIR).parts[0]
        except (ValueError, IndexError):
            continue
        if folder in FOLDER_MARKERS:
            item.add_marker(getattr(pytest.mark, folder))


@pytest.fixture(autouse=True)
def _isolate_test_paths(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Isolate DB/artifacts and opt tests into X-Acting-User header + demo credentials."""
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path / 'test.sqlite'}")
    monkeypatch.setenv("ARTIFACT_DIR", str(tmp_path / "artifacts"))
    monkeypatch.setenv("ALLOW_ACTING_USER_HEADER", "true")
    monkeypatch.setenv("AURA_DEMO_PASSWORD", TEST_DEMO_PASSWORD)


def login_as(
    client: TestClient,
    user_id: str,
    password: str = TEST_DEMO_PASSWORD,
) -> Any:
    """Log in through POST /api/v1/auth/login and return the HTTP response."""
    return client.post(
        "/api/v1/auth/login",
        json={"user_id": user_id, "password": password},
    )


def auth_headers_for(app: FastAPI, user_id: str, *, ttl_seconds: int = 3600) -> dict[str, str]:
    """Issue a signed Authorization: Bearer header for an active user on `app`."""
    from app.models.review import User
    from app.security.auth import get_auth_secret, issue_session_token

    with app.state.session_factory() as db:
        user = db.get(User, user_id)
        assert user is not None, f"Unknown user in auth_headers_for: {user_id}"
        token, _ = issue_session_token(
            user,
            get_auth_secret(app.state),
            ttl_seconds=ttl_seconds,
        )
    return {"Authorization": f"Bearer {token}"}
