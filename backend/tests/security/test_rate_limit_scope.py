"""The per-minute request limit protects the API; loading web pages does not use it up."""

from __future__ import annotations

from pathlib import Path

import pytest
from app.main import create_app
from fastapi.testclient import TestClient


@pytest.mark.security
def test_static_page_requests_never_hit_the_api_rate_limit(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path / 'rl.db'}")
    monkeypatch.setenv("ARTIFACT_DIR", str(tmp_path / "artifacts"))
    monkeypatch.setenv("RATE_LIMIT_PER_MIN", "5")
    app = create_app(init_on_create=True)
    with TestClient(app) as client:
        asset = "/_next/static/chunks/missing.js"
        page_statuses = [client.get(asset).status_code for _ in range(12)]
        assert 429 not in page_statuses
        api_statuses = [client.get("/api/v1/users").status_code for _ in range(12)]
        assert 429 in api_statuses
