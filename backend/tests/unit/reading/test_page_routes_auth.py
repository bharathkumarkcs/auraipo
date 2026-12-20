"""P2.10 route access: no user, read-only, write and forbidden roles (SYNTHETIC users)."""

from __future__ import annotations

import pytest
from app.reading.page_routes import (
    PageSource,
    get_page_source,
    get_user_directory,
    router,
)
from fastapi import FastAPI
from fastapi.testclient import TestClient
from tests.unit.reading.page_app import install

USERS: dict[str, list[str]] = {
    "u-maker": ["MAKER"],
    "u-checker": ["CHECKER"],
    "u-reviewer": ["REVIEWER"],
    "u-auditor": ["AUDITOR"],
    "u-ai": ["AI"],
    "u-odd": ["NOT_A_ROLE"],
    "u-none": [],
}
URLS = ("/documents/d1/pages/0/image", "/documents/d1/pages/0/boxes")


class Source:
    page_count = 1

    def page_png(self, doc_id: str, page_index: int, dpi: int) -> bytes:
        return b"\x89PNG"

    def page_size(self, doc_id: str, page_index: int) -> tuple[float, float]:
        return 100.0, 100.0

    def rows(self, doc_id: str, page_index: int) -> list:  # type: ignore[type-arg]
        return []


class Directory:
    def roles_for(self, user_id: str) -> list[str] | None:
        return USERS.get(user_id)


def make(headers: dict[str, str] | None = None) -> TestClient:
    app = install(FastAPI())
    app.include_router(router)
    source: PageSource = Source()
    app.dependency_overrides[get_page_source] = lambda: source
    app.dependency_overrides[get_user_directory] = lambda: Directory()
    return TestClient(app, headers=headers or {})


@pytest.mark.unit
@pytest.mark.parametrize("url", URLS)
def test_no_user_header_is_forbidden(url: str) -> None:
    response = make().get(url)

    assert response.status_code == 403
    assert response.json()["exceptions"][0]["code"] == "ROLE_FORBIDDEN"


@pytest.mark.unit
@pytest.mark.parametrize("url", URLS)
def test_unknown_user_is_forbidden(url: str) -> None:
    assert make({"X-Acting-User": "u-nobody"}).get(url).status_code == 403


@pytest.mark.unit
@pytest.mark.parametrize("user", ["u-reviewer", "u-auditor"])
@pytest.mark.parametrize("url", URLS)
def test_read_only_roles_may_read(user: str, url: str) -> None:
    assert make({"X-Acting-User": user}).get(url).status_code == 200


@pytest.mark.unit
@pytest.mark.parametrize("user", ["u-maker", "u-checker"])
@pytest.mark.parametrize("url", URLS)
def test_write_roles_may_read(user: str, url: str) -> None:
    assert make({"X-Acting-User": user}).get(url).status_code == 200


@pytest.mark.unit
@pytest.mark.parametrize("url", URLS)
def test_ai_actor_is_forbidden_with_its_own_code(url: str) -> None:
    response = make({"X-Acting-User": "u-ai"}).get(url)

    assert response.status_code == 403
    assert response.json()["exceptions"][0]["code"] == "AI_ACTOR_FORBIDDEN"


@pytest.mark.unit
@pytest.mark.parametrize("user", ["u-odd", "u-none"])
def test_user_without_a_known_role_is_forbidden(user: str) -> None:
    assert make({"X-Acting-User": user}).get(URLS[0]).status_code == 403


@pytest.mark.unit
def test_directory_not_wired_says_not_implemented() -> None:
    app = install(FastAPI())
    app.include_router(router)
    client = TestClient(app, headers={"X-Acting-User": "u-maker"})

    assert client.get(URLS[0]).status_code == 501


@pytest.mark.unit
def test_page_source_is_only_called_after_access_is_granted() -> None:
    calls: list[str] = []

    class Spy(Source):
        def page_png(self, doc_id: str, page_index: int, dpi: int) -> bytes:
            calls.append(doc_id)
            return b"x"

    app = install(FastAPI())
    app.include_router(router)
    app.dependency_overrides[get_page_source] = lambda: Spy()
    app.dependency_overrides[get_user_directory] = lambda: Directory()
    TestClient(app).get(URLS[0])

    assert calls == []
