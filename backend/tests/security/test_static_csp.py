"""The static web pages keep a strict CSP that still lets their own inline boot scripts run."""

from __future__ import annotations

import base64
import hashlib
from pathlib import Path

from app.security.headers import CSP_POLICY, SecurityHeadersMiddleware
from app.security.static_csp import HashedStaticFiles, inline_script_hashes
from fastapi import FastAPI
from fastapi.testclient import TestClient

BOOT = "self.__next_f=self.__next_f||[]"
PAGE = (
    '<!DOCTYPE html><html><head><script src="/_next/a.js" async></script></head>'
    f'<body><script>{BOOT}</script><script id="x">var a = 1;</script></body></html>'
)


def _hash(text: str) -> str:
    digest = hashlib.sha256(text.encode("utf-8")).digest()
    return "'sha256-" + base64.b64encode(digest).decode("ascii") + "'"


def _client(root: Path) -> TestClient:
    app = FastAPI()
    app.add_middleware(SecurityHeadersMiddleware)

    @app.get("/api/v1/ping")
    def ping() -> dict[str, str]:
        return {"ok": "yes"}

    app.mount("/", HashedStaticFiles(directory=str(root), html=True), name="web")
    return TestClient(app)


def test_inline_script_hashes_cover_only_inline_scripts() -> None:
    hashes = inline_script_hashes(PAGE)
    assert hashes == (_hash(BOOT), _hash("var a = 1;"))


def test_html_page_csp_allows_its_own_inline_scripts_and_stays_strict(
    tmp_path: Path,
) -> None:
    (tmp_path / "role").mkdir()
    (tmp_path / "role" / "index.html").write_text(PAGE, encoding="utf-8")
    response = _client(tmp_path).get("/role/")
    assert response.status_code == 200
    csp = response.headers["Content-Security-Policy"]
    assert f"script-src 'self' {_hash(BOOT)} {_hash('var a = 1;')};" in csp
    assert "unsafe-inline" not in csp
    assert "unsafe-eval" not in csp
    assert "default-src 'self'" in csp
    assert "frame-ancestors 'none'" in csp


def test_api_and_non_html_responses_keep_the_base_policy(tmp_path: Path) -> None:
    (tmp_path / "app.js").write_text("console.log(1)", encoding="utf-8")
    client = _client(tmp_path)
    assert client.get("/api/v1/ping").headers["Content-Security-Policy"] == CSP_POLICY
    assert client.get("/app.js").headers["Content-Security-Policy"] == CSP_POLICY


def test_page_without_inline_scripts_keeps_the_base_policy(tmp_path: Path) -> None:
    (tmp_path / "index.html").write_text("<html><body>plain</body></html>", encoding="utf-8")
    assert _client(tmp_path).get("/").headers["Content-Security-Policy"] == CSP_POLICY


def test_segment_file_alias_maps_dotted_name_to_nested_file() -> None:
    from app.security.static_csp import segment_file_alias

    expected = "deals/__next.deals/__PAGE__.txt"
    assert segment_file_alias("deals/__next.deals.__PAGE__.txt") == expected
    assert segment_file_alias("__next.home.__PAGE__.txt") == "__next.home/__PAGE__.txt"
    assert segment_file_alias("__next.__PAGE__.txt") is None
    assert segment_file_alias("deals/index.html") is None
    assert segment_file_alias("x/__next...txt") is None


def test_static_mount_serves_navigation_data_by_dotted_name(tmp_path: Path) -> None:
    from app.security.static_csp import HashedStaticFiles
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    nested = tmp_path / "deals" / "__next.deals"
    nested.mkdir(parents=True)
    (nested / "__PAGE__.txt").write_text("page-data", encoding="utf-8")
    app = FastAPI()
    app.mount("/", HashedStaticFiles(directory=str(tmp_path), html=True), name="web")
    client = TestClient(app)
    assert client.get("/deals/__next.deals.__PAGE__.txt").text == "page-data"
    assert client.get("/deals/__next.other.__PAGE__.txt").status_code == 404


def test_a_revalidated_page_keeps_its_inline_script_hashes(tmp_path: Path) -> None:
    """A browser reload answered with 304 must not swap in the base policy, or the page dies."""
    (tmp_path / "role").mkdir()
    (tmp_path / "role" / "index.html").write_text(PAGE, encoding="utf-8")
    client = _client(tmp_path)
    first = client.get("/role/")
    again = client.get("/role/", headers={"If-None-Match": first.headers["etag"]})
    assert again.status_code == 304
    assert again.headers["Content-Security-Policy"] == first.headers["Content-Security-Policy"]
    assert _hash(BOOT) in again.headers["Content-Security-Policy"]
