"""Contract and unit tests for P1.6 envelope, idempotency, request ID, and JSON logs."""

from __future__ import annotations

import json
import logging
from pathlib import Path

import pytest
from fastapi.testclient import TestClient


@pytest.mark.contract
def test_envelope_request_id_and_validation_error(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """P1.6: Every response returns X-Request-ID and Section 8.5 envelope (even 422)."""
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path / 'env.db'}")
    from app.main import create_app

    client = TestClient(create_app())

    r = client.get("/healthz", headers={"X-Request-ID": "req-abc-123"})
    assert r.status_code == 200
    assert r.headers["X-Request-ID"] == "req-abc-123"
    body = r.json()
    assert set(body.keys()) == {"status", "result", "evidence", "exceptions", "meta"}

    # Generated request id when omitted
    r2 = client.get("/healthz")
    assert r2.headers.get("X-Request-ID")

    # 422 validation error also uses envelope
    bad = client.put(
        "/api/v1/admin/config",
        headers={"X-Acting-User": "u-admin"},
        json={"wrong_field": 1},
    )
    assert bad.status_code == 422
    bad_body = bad.json()
    assert bad_body["status"] == "ERROR"
    assert bad_body["exceptions"][0]["code"] == "VALIDATION_ERROR"


@pytest.mark.contract
def test_post_idempotency_key_returns_first_result(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """P1.6 / E.1: Repeated POST with same Idempotency-Key returns first result."""
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path / 'idem.db'}")
    monkeypatch.setenv("SECRET_MASTER_KEY", "test-master-key-idem")
    from app.main import create_app

    client = TestClient(create_app())
    headers = {"X-Acting-User": "u-admin", "Idempotency-Key": "idem-key-001"}

    r1 = client.post(
        "/api/v1/admin/keys",
        headers=headers,
        json={"provider": "anthropic", "api_key": "sk-ant-first-secret"},
    )
    assert r1.status_code == 200
    assert r1.json()["result"]["version"] == 1

    # Replay same request with same Idempotency-Key -> version stays 1 (not incremented to 2)
    r2 = client.post(
        "/api/v1/admin/keys",
        headers=headers,
        json={"provider": "anthropic", "api_key": "sk-ant-first-secret"},
    )
    assert r2.status_code == 200
    assert r2.json()["result"]["version"] == 1
    assert r2.headers.get("X-Idempotency-Replayed") == "true"

    # Reusing same key with different payload -> 422 VALIDATION_ERROR
    r3 = client.post(
        "/api/v1/admin/keys",
        headers=headers,
        json={"provider": "anthropic", "api_key": "sk-ant-different-secret"},
    )
    assert r3.status_code == 422


@pytest.mark.unit
def test_structured_json_logger_redacts_secrets() -> None:
    """P1.6 / I.4: Structured JSON log includes request_id and redacts secret tokens."""
    from app.observability.logging import JsonLogFormatter, set_log_context

    fmt = JsonLogFormatter()
    token = set_log_context(request_id="req-999", deal_id="deal-1", user_id="u-maker")
    try:
        record = logging.LogRecord(
            name="aura.test",
            level=logging.INFO,
            pathname=__file__,
            lineno=10,
            msg=(
                "Calling provider with key sk-ant-secret1234567890abcdef "
                "and AIzaSyAbCdEf123456789012"
            ),
            args=(),
            exc_info=None,
        )
        formatted = fmt.format(record)
    finally:
        token.reset()

    parsed = json.loads(formatted)
    assert parsed["request_id"] == "req-999"
    assert parsed["deal_id"] == "deal-1"
    assert parsed["user_id"] == "u-maker"
    assert "sk-ant-secret1234567890abcdef" not in parsed["message"]
    assert "AIzaSyAbCdEf123456789012" not in parsed["message"]
    assert "[REDACTED]" in parsed["message"]
