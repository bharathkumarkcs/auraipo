"""Security and contract tests for P1 real login, sessions, lockout, and role enforcement."""

from __future__ import annotations

import logging
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from tests.conftest import TEST_DEMO_PASSWORD, auth_headers_for, login_as


@pytest.mark.security
def test_acting_user_header_ignored_by_default_and_returns_401(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """When ALLOW_ACTING_USER_HEADER is off (default), X-Acting-User alone returns 401."""
    monkeypatch.delenv("ALLOW_ACTING_USER_HEADER", raising=False)
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path / 'auth_off.db'}")
    from app.main import create_app

    app = create_app(init_on_create=True)
    assert app.state.config_registry.get("ALLOW_ACTING_USER_HEADER") is False

    client = TestClient(app)
    r_no_auth = client.get("/api/v1/deals")
    assert r_no_auth.status_code == 401
    assert r_no_auth.json()["exceptions"][0]["code"] == "AUTH_REQUIRED"

    r_header_only = client.get("/api/v1/deals", headers={"X-Acting-User": "u-maker"})
    assert r_header_only.status_code == 401
    assert r_header_only.json()["exceptions"][0]["code"] == "AUTH_REQUIRED"

    # Page routes also reject header-only when ALLOW_ACTING_USER_HEADER is false
    r_page = client.get(
        "/api/v1/documents/doc-1/pages/0/boxes", headers={"X-Acting-User": "u-maker"}
    )
    assert r_page.status_code == 401


@pytest.mark.security
def test_login_cookie_bearer_logout_and_no_secret_leak(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    """Login sets HttpOnly SameSite=Strict cookie, supports Bearer, and hides secrets."""
    monkeypatch.delenv("ALLOW_ACTING_USER_HEADER", raising=False)
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path / 'auth_ok.db'}")
    monkeypatch.setenv("AUTH_SECRET_KEY", "test-auth-signing-key-p1")
    from app.main import create_app
    from app.security.auth import Authenticator, LocalPasswordAuthenticator

    app = create_app(init_on_create=True)
    assert issubclass(LocalPasswordAuthenticator, Authenticator)
    client = TestClient(app)

    with caplog.at_level(logging.DEBUG):
        resp = login_as(client, "u-maker", TEST_DEMO_PASSWORD)
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["status"] == "OK"
    assert body["result"]["user"]["id"] == "u-maker"
    assert "password" not in resp.text.lower()
    assert "token" not in resp.text.lower()
    assert TEST_DEMO_PASSWORD not in resp.text

    set_cookie = resp.headers.get("set-cookie", "")
    assert "HttpOnly" in set_cookie or "httponly" in set_cookie.lower()
    assert "SameSite=strict" in set_cookie or "samesite=strict" in set_cookie.lower()
    session_token = resp.cookies.get("aura_session")
    assert session_token

    for rec in caplog.records:
        msg = rec.getMessage()
        assert TEST_DEMO_PASSWORD not in msg
        assert session_token not in msg
        assert "test-auth-signing-key-p1" not in msg

    # Cookie works even with ALLOW_ACTING_USER_HEADER=False
    me = client.get("/api/v1/auth/me")
    assert me.status_code == 200
    assert me.json()["result"]["user"]["id"] == "u-maker"

    # Session wins over a spoofed X-Acting-User header
    me_spoof = client.get("/api/v1/auth/me", headers={"X-Acting-User": "u-admin"})
    assert me_spoof.status_code == 200
    assert me_spoof.json()["result"]["user"]["id"] == "u-maker"

    # Bearer token works on a fresh client without cookies
    bearer_client = TestClient(app)
    r_bearer = bearer_client.get("/api/v1/auth/me", headers=auth_headers_for(app, "u-checker"))
    assert r_bearer.status_code == 200
    assert r_bearer.json()["result"]["user"]["id"] == "u-checker"

    # Logout clears cookie and rejects subsequent /me
    out = client.post("/api/v1/auth/logout")
    assert out.status_code == 200
    assert client.get("/api/v1/auth/me").status_code == 401


@pytest.mark.security
def test_wrong_password_lockout_and_audit_events(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Wrong passwords fail with 401, lock account after threshold, and write audit events."""
    monkeypatch.delenv("ALLOW_ACTING_USER_HEADER", raising=False)
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path / 'auth_lock.db'}")
    from app.main import create_app
    from app.review.audit_chain import verify_chain

    app = create_app(init_on_create=True)
    client = TestClient(app)

    for _ in range(5):
        bad = login_as(client, "u-maker", "WrongPass!123")
        assert bad.status_code == 401
        assert bad.json()["exceptions"][0]["code"] == "AUTH_FAILED"

    # 6th attempt must be locked even with the right password
    locked = login_as(client, "u-maker", TEST_DEMO_PASSWORD)
    assert locked.status_code == 423
    assert locked.json()["exceptions"][0]["code"] == "ACCOUNT_LOCKED"

    # Verify audit events written and chain valid
    with app.state.session_factory() as db:
        chain = verify_chain(db, "auth")
        assert chain["valid"] is True
        assert chain["count"] >= 6

    admin_hdr = auth_headers_for(app, "u-auditor")
    audit = client.get("/api/v1/deals/auth/audit", headers=admin_hdr)
    assert audit.status_code == 200
    actions = [item["action"] for item in audit.json()["result"]["items"]]
    assert "LOGIN_FAILED" in actions
    assert "ACCOUNT_LOCKED" in actions


@pytest.mark.security
def test_login_rate_limited(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Repeated login calls hit rate limit (429 RATE_LIMITED)."""
    monkeypatch.delenv("ALLOW_ACTING_USER_HEADER", raising=False)
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path / 'auth_rl.db'}")
    from app.main import create_app

    app = create_app(init_on_create=True)
    client = TestClient(app)

    statuses = [login_as(client, "u-checker", "WrongPass!123").status_code for _ in range(12)]
    assert 429 in statuses


@pytest.mark.security
def test_expired_and_tampered_tokens_rejected(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Expired and tampered Bearer tokens return 401 even if header fallback is enabled."""
    monkeypatch.setenv("ALLOW_ACTING_USER_HEADER", "true")
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path / 'auth_tok.db'}")
    monkeypatch.setenv("AUTH_SECRET_KEY", "test-auth-signing-key-p1")
    from app.main import create_app
    from app.security.auth import get_auth_secret, issue_session_token

    app = create_app(init_on_create=True)
    client = TestClient(app)
    secret = get_auth_secret(app.state)

    with app.state.session_factory() as db:
        from app.models.review import User

        maker = db.get(User, "u-maker")
        assert maker is not None
        expired_tok, _ = issue_session_token(maker, secret, ttl_seconds=-1)
        valid_tok, _ = issue_session_token(maker, secret, ttl_seconds=60)

    r_exp = client.get("/api/v1/deals", headers={"Authorization": f"Bearer {expired_tok}"})
    assert r_exp.status_code == 401
    assert r_exp.json()["exceptions"][0]["code"] == "AUTH_EXPIRED"

    tampered = valid_tok[:-4] + ("AAAA" if not valid_tok.endswith("AAAA") else "BBBB")
    r_tamper = client.get("/api/v1/deals", headers={"Authorization": f"Bearer {tampered}"})
    assert r_tamper.status_code == 401
    assert r_tamper.json()["exceptions"][0]["code"] == "AUTH_INVALID"


@pytest.mark.security
def test_ai_account_login_refused_and_role_escalation_blocked(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """AI account cannot log in; human role cannot escalate to admin endpoints."""
    monkeypatch.delenv("ALLOW_ACTING_USER_HEADER", raising=False)
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path / 'auth_ai.db'}")
    from app.main import create_app

    app = create_app(init_on_create=True)
    client = TestClient(app)

    ai_login = login_as(client, "u-ai", TEST_DEMO_PASSWORD)
    assert ai_login.status_code == 403
    assert ai_login.json()["exceptions"][0]["code"] == "AI_ACTOR_FORBIDDEN"

    # Maker login cannot access admin config
    login_as(client, "u-maker", TEST_DEMO_PASSWORD)
    escalation = client.put(
        "/api/v1/admin/config",
        json={"key": "MAX_PDF_PAGES", "value": 850, "reason": "attempt"},
    )
    assert escalation.status_code == 403
    assert escalation.json()["exceptions"][0]["code"] == "ROLE_FORBIDDEN"

    # Check scrypt hash format never stores plaintext
    with app.state.session_factory() as db:
        from app.models.review import User

        maker = db.get(User, "u-maker")
        ai = db.get(User, "u-ai")
        assert maker is not None and maker.password_hash is not None
        assert maker.password_hash.startswith("scrypt$")
        assert TEST_DEMO_PASSWORD not in maker.password_hash
        assert ai is not None and ai.password_hash is None
        time.sleep(0)
