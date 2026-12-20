"""P1 platform security audit tests (Part A: 10-point security checklist)."""

from __future__ import annotations

import json
import logging
import re
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

ROOT = Path(__file__).resolve().parents[3]


@pytest.mark.security
def test_audit_01_no_hardcoded_secrets(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Checklist #1: No hardcoded secrets in backend/app or migrations; secret store fails."""
    secret_patterns = [
        re.compile(r"sk-(?:ant|proj|live)-[A-Za-z0-9_\-]{10,}"),
        re.compile(r"AIza[0-9A-Za-z_\-]{20,}"),
        re.compile(r"ghp_[A-Za-z0-9]{20,}"),
        re.compile(r"AKIA[0-9A-Z]{16}"),
        re.compile(r"SECRET_MASTER_KEY\s*=\s*['\"][^'\"]+['\"]"),
    ]
    scan_dirs = [ROOT / "backend" / "app", ROOT / "backend" / "migrations"]
    for base in scan_dirs:
        for py_file in base.rglob("*.py"):
            content = py_file.read_text(encoding="utf-8")
            for pat in secret_patterns:
                assert not pat.search(content), f"Potential hardcoded secret in {py_file}"

    from app.db import create_session_factory, init_db
    from app.errors import AppError
    from app.secret_store import SecretStore

    monkeypatch.delenv("SECRET_MASTER_KEY", raising=False)
    sf = create_session_factory(f"sqlite:///{tmp_path / 'nosecret.db'}")
    init_db(sf)
    store = SecretStore(sf)
    with pytest.raises(AppError):
        store.set_key("openai", "sk-test-1234567890", updated_by="u-admin")


@pytest.mark.security
def test_audit_02_inputs_validated_by_schema(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Checklist #2: All query, path, body, and header inputs are validated by schema."""
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path / 'val.db'}")
    monkeypatch.setenv("SECRET_MASTER_KEY", "audit-master-key-02")
    from app.main import create_app

    client = TestClient(create_app(init_on_create=True))
    admin_hdr = {"X-Acting-User": "u-admin"}

    # Negative or oversized limit on config history
    r_neg = client.get("/api/v1/admin/config/history?limit=-1", headers=admin_hdr)
    assert r_neg.status_code == 422
    r_huge = client.get("/api/v1/admin/config/history?limit=999999", headers=admin_hdr)
    assert r_huge.status_code == 422

    # Invalid provider path parameter on test/delete key
    r_bad_prov_test = client.post("/api/v1/admin/keys/bad!provider/test", headers=admin_hdr)
    assert r_bad_prov_test.status_code == 422
    r_bad_prov_del = client.delete("/api/v1/admin/keys/bad!provider", headers=admin_hdr)
    assert r_bad_prov_del.status_code == 422

    # Oversized or unsafe Idempotency-Key header rejected with 422
    r_bad_idem = client.post(
        "/api/v1/admin/keys",
        headers={**admin_hdr, "Idempotency-Key": "k" * 200},
        json={"provider": "openai", "api_key": "sk-test-valid-key-value"},
    )
    assert r_bad_idem.status_code == 422

    # Invalid deal_id / job_id path parameter rejected with 422
    r_bad_deal = client.get("/api/v1/deals/bad!deal/audit", headers=admin_hdr)
    assert r_bad_deal.status_code == 422
    r_bad_job = client.get("/api/v1/jobs/bad!job", headers=admin_hdr)
    assert r_bad_job.status_code == 422


@pytest.mark.security
def test_audit_03_parameterised_queries_sql_injection_safe(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Checklist #3: SQL injection payloads in params/headers/body never alter queries or schema."""
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path / 'sqli.db'}")
    from app.main import create_app

    app = create_app(init_on_create=True)
    client = TestClient(app)

    sqli = "MAX_PDF_PAGES' OR '1'='1"
    r1 = client.get(
        "/api/v1/admin/config/history",
        params={"key": sqli},
        headers={"X-Acting-User": "u-admin"},
    )
    assert r1.status_code == 200
    assert r1.json()["result"]["items"] == []

    r2 = client.put(
        "/api/v1/admin/config",
        headers={"X-Acting-User": "u-admin"},
        json={
            "key": "MAX_PDF_PAGES",
            "value": 801,
            "reason": "x'; DROP TABLE users;--",
        },
    )
    assert r2.status_code == 200

    # Ensure users table is intact
    r_users = client.get("/api/v1/users")
    assert r_users.status_code == 200
    assert len(r_users.json()["result"]["items"]) >= 9


@pytest.mark.security
def test_audit_04_error_messages_leak_nothing(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Checklist #4: Error responses leak no stack traces, filesystem paths, SQL, or secrets."""
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path / 'leak.db'}")
    monkeypatch.setenv("ARTIFACT_DIR", str(tmp_path / "secret_artifact_path"))
    from app.main import create_app

    app = create_app(init_on_create=True)

    def _boom() -> list[dict[str, object]]:
        raise RuntimeError(
            "SELECT * FROM secrets WHERE path='D:\\secret\\file.db' token=sk-leak-12345678"
        )

    monkeypatch.setattr(app.state.config_registry, "list_all", _boom)
    client = TestClient(app, raise_server_exceptions=False)

    # 1) Unhandled exception returns sanitized 500 envelope (no traceback, no SQL, no path)
    r_boom = client.get("/api/v1/admin/config", headers={"X-Acting-User": "u-admin"})
    assert r_boom.status_code == 500
    body = r_boom.json()
    assert body["status"] == "ERROR"
    assert body["exceptions"][0]["code"] == "INTERNAL"
    assert "Traceback" not in r_boom.text
    assert "SELECT" not in r_boom.text
    assert "secret_artifact_path" not in r_boom.text
    assert "sk-leak" not in r_boom.text

    # 2) /readyz must not leak filesystem path or raw SQLAlchemy/OSError details
    blocking_file = tmp_path / "blocking_file"
    blocking_file.write_text("x", encoding="utf-8")
    monkeypatch.setenv("ARTIFACT_DIR", str(blocking_file))
    r_ready = client.get("/readyz")
    assert r_ready.status_code == 503
    assert str(blocking_file) not in r_ready.text
    assert "path" not in r_ready.json()["result"]["checks"]["artifacts"]

    # 3) RequestValidationError must not echo sensitive input values
    r_val = client.post(
        "/api/v1/admin/keys",
        headers={"X-Acting-User": "u-admin"},
        json={
            "provider": "openai",
            "api_key": 12345,
            "extra_secret": "sk-ant-do-not-echo-99999",
        },
    )
    assert r_val.status_code == 422
    assert "sk-ant-do-not-echo-99999" not in r_val.text

    # 4) Failed worker job must redact secrets from stored/returned error_message
    from app.jobs import enqueue_event
    from app.worker import OutboxWorker

    worker = OutboxWorker(app.state.session_factory)

    def _fail(_payload: dict[str, object]) -> dict[str, object]:
        raise RuntimeError("Failed with key sk-ant-worker-leak-99999")

    worker.register("fail_job", _fail)
    with app.state.session_factory() as session:
        ev = enqueue_event(
            session, deal_id="deal-1", event_type="test", handler="fail_job", payload={}
        )
        session.commit()
        job_id = ev.id
    worker.run_once()
    r_job = client.get(f"/api/v1/jobs/{job_id}", headers={"X-Acting-User": "u-maker"})
    assert r_job.status_code == 200
    assert "sk-ant-worker-leak-99999" not in r_job.text


@pytest.mark.security
def test_audit_05_ai_actor_can_never_write(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Checklist #5: AI actor is forbidden from all write/decision/admin/audit HTTP routes."""
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path / 'ai.db'}")
    monkeypatch.setenv("SECRET_MASTER_KEY", "audit-master-key-05")
    from app.errors import AppError
    from app.main import create_app
    from app.review.roles import Action, check_permission

    # Hybrid role including AI must still be blocked on human-only actions
    with pytest.raises(AppError) as exc:
        check_permission(["MAKER", "AI"], Action.RESOLVE_CONFLICT)
    assert exc.value.code == "AI_ACTOR_FORBIDDEN"

    with pytest.raises(AppError) as exc2:
        check_permission(["MAKER", "AI"], Action.ACCEPT_OR_CORRECT_VALUE)
    assert exc2.value.code == "AI_ACTOR_FORBIDDEN"

    client = TestClient(create_app(init_on_create=True))
    ai_hdr = {"X-Acting-User": "u-ai"}

    for method, url, payload in (
        ("PUT", "/api/v1/admin/config", {"key": "MAX_PDF_PAGES", "value": 900}),
        ("POST", "/api/v1/admin/config/revert", {"history_id": "missing"}),
        (
            "POST",
            "/api/v1/admin/keys",
            {"provider": "openai", "api_key": "sk-test-123456"},
        ),
        ("DELETE", "/api/v1/admin/keys/openai", None),
        (
            "POST",
            "/api/v1/conflicts/c-1/decision",
            {"chosen_candidate_id": "cand-1", "reason": "long enough reason text"},
        ),
        ("GET", "/api/v1/deals/deal-1/audit", None),
        ("GET", "/api/v1/deals/deal-1/audit/verify", None),
        ("GET", "/api/v1/jobs/job-1", None),
        ("GET", "/api/v1/documents/doc-1/pages/0/boxes", None),
    ):
        resp = client.request(method, url, headers=ai_hdr, json=payload)
        assert (
            resp.status_code == 403
        ), f"Expected 403 for AI on {method} {url}, got {resp.status_code}"


@pytest.mark.security
def test_audit_06_roles_checked_on_server_for_every_protected_route(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Checklist #6: Server-side role checks enforce permissions on all protected routes."""
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path / 'roles_audit.db'}")
    from app.main import create_app

    client = TestClient(create_app(init_on_create=True))

    # Missing X-Acting-User must be rejected (403) on protected routes
    for method, url, payload in (
        ("GET", "/api/v1/admin/config", None),
        ("PUT", "/api/v1/admin/config", {"key": "MAX_PDF_PAGES", "value": 850}),
        ("GET", "/api/v1/admin/config/history", None),
        ("POST", "/api/v1/admin/config/revert", {"history_id": "h-1"}),
        ("GET", "/api/v1/admin/keys", None),
        (
            "POST",
            "/api/v1/admin/keys",
            {"provider": "openai", "api_key": "sk-12345678"},
        ),
        ("POST", "/api/v1/admin/keys/openai/test", None),
        ("DELETE", "/api/v1/admin/keys/openai", None),
        (
            "POST",
            "/api/v1/conflicts/c-1/decision",
            {"chosen_candidate_id": "cand-1", "reason": "valid length reason"},
        ),
        ("GET", "/api/v1/deals/deal-1/audit", None),
        ("GET", "/api/v1/deals/deal-1/audit/verify", None),
        ("GET", "/api/v1/jobs/job-1", None),
        ("GET", "/api/v1/jobs/job-1/stream", None),
    ):
        resp = client.request(method, url, json=payload)
        assert (
            resp.status_code == 403
        ), f"Expected 403 without user on {method} {url}, got {resp.status_code}"

    # Read-only reviewer cannot mutate admin config or decide conflicts
    rev_hdr = {"X-Acting-User": "u-reviewer"}
    assert (
        client.put(
            "/api/v1/admin/config",
            headers=rev_hdr,
            json={"key": "MAX_PDF_PAGES", "value": 850},
        ).status_code
        == 403
    )
    assert (
        client.post(
            "/api/v1/conflicts/c-1/decision",
            headers=rev_hdr,
            json={"chosen_candidate_id": "cand-1", "reason": "valid length reason"},
        ).status_code
        == 403
    )


@pytest.mark.security
def test_audit_07_audit_chain_immutable_and_verify_detects_tampering(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Checklist #7: Audit chain cannot be edited via ORM/SQL and /verify detects tampering."""
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path / 'audit_sec.db'}")
    from app.main import create_app
    from app.review.audit_chain import append_audit_event

    app = create_app(init_on_create=True)
    sf = app.state.session_factory
    append_audit_event(
        sf,
        deal_id="deal-sec-1",
        actor_id="u-maker",
        actor_kind="USER",
        action="DEAL_CREATED",
        ref_type="deal",
        ref_id="deal-sec-1",
        reason="initial",
    )

    client = TestClient(app)
    hdr = {"X-Acting-User": "u-auditor"}

    ok_resp = client.get("/api/v1/deals/deal-sec-1/audit/verify", headers=hdr)
    assert ok_resp.status_code == 200
    assert ok_resp.json()["result"]["valid"] is True

    # Verify DB trigger blocks UPDATE
    with sf() as session:
        with pytest.raises(SQLAlchemyError):
            session.execute(text("UPDATE audit_events SET action = 'FORGED'"))
            session.commit()
        session.rollback()

    # Simulate external tampering after bypassing trigger in test DB
    with sf() as session:
        session.execute(text("DROP TRIGGER trg_audit_events_no_update"))
        session.execute(text("UPDATE audit_events SET action = 'FORGED' WHERE seq = 1"))
        session.commit()

    bad_resp = client.get("/api/v1/deals/deal-sec-1/audit/verify", headers=hdr)
    assert bad_resp.status_code == 200
    bad_body = bad_resp.json()
    assert bad_body["status"] == "ERROR"
    assert bad_body["result"]["valid"] is False
    assert bad_body["result"]["first_broken_seq"] == 1
    assert bad_body["exceptions"][0]["code"] == "AUDIT_CHAIN_BROKEN"


@pytest.mark.security
def test_audit_08_rate_limiting_enforced_on_http_requests(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Checklist #8: HTTP rate limiting enforces RATE_LIMIT_PER_MIN and returns 429 RATE_LIMITED."""
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path / 'ratelimit.db'}")
    monkeypatch.setenv("RATE_LIMIT_PER_MIN", "3")
    from app.main import create_app

    client = TestClient(create_app(init_on_create=True))
    for _ in range(3):
        r = client.get("/api/v1/users")
        assert r.status_code == 200

    blocked = client.get("/api/v1/users")
    assert blocked.status_code == 429
    body = blocked.json()
    assert body["status"] == "ERROR"
    assert body["exceptions"][0]["code"] == "RATE_LIMITED"


@pytest.mark.security
def test_audit_09_cors_not_wildcard_with_credentials(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Checklist #9: App never returns wildcard CORS with credentials."""
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path / 'cors.db'}")
    from app.main import create_app

    client = TestClient(create_app(init_on_create=True))
    r = client.get("/healthz", headers={"Origin": "https://evil.example.com"})
    acao = r.headers.get("access-control-allow-origin")
    acac = r.headers.get("access-control-allow-credentials")
    assert not (acao == "*" and acac == "true")
    assert acao != "*"


@pytest.mark.security
def test_audit_10_logs_contain_no_secrets_or_personal_data() -> None:
    """Checklist #10: Structured logs redact API keys, passwords, PAN, Aadhaar, and emails."""
    from app.observability.logging import JsonLogFormatter, set_log_context

    fmt = JsonLogFormatter()
    tok = set_log_context(request_id="req-audit-10", user_id="u-maker")
    try:
        record = logging.LogRecord(
            name="aura.audit",
            level=logging.INFO,
            pathname=__file__,
            lineno=1,
            msg=(
                "key=sk-ant-secret1234567890 api_key=mysecretvalue123 "
                "password=SuperSecretPass! PAN=ABCDE1234F "
                "Aadhaar=2345 6789 0123 email=analyst@bank.example"
            ),
            args=(),
            exc_info=None,
        )
        out = fmt.format(record)
    finally:
        tok.reset()

    parsed = json.loads(out)
    msg = parsed["message"]
    for sensitive in (
        "sk-ant-secret1234567890",
        "mysecretvalue123",
        "SuperSecretPass!",
        "ABCDE1234F",
        "2345 6789 0123",
        "analyst@bank.example",
    ):
        assert sensitive not in msg
    assert "[REDACTED]" in msg
