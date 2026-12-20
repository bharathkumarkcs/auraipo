"""Contract tests for P0.1 health endpoint."""

from __future__ import annotations

import pytest
from app.main import create_app
from fastapi.testclient import TestClient


@pytest.mark.contract
def test_healthz_returns_ok() -> None:
    """GET /healthz returns 200 and status ok in result envelope."""
    client = TestClient(create_app())
    resp = client.get("/healthz")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "OK"
    assert body["result"]["service"] == "aura-ipo"
    assert body["result"]["healthy"] is True
