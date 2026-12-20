"""P6 security pass verification tests covering uploads, SSRF, headers, audit, and secrets."""

from __future__ import annotations

import concurrent.futures
import io
import logging
import urllib.request
import zipfile
from pathlib import Path

import pypdfium2 as pdfium
import pytest
from app.errors import AppError
from app.main import create_app
from app.review.audit_chain import append_audit_event, verify_chain
from app.security.limits import check_pdf_page_count
from app.security.ssrf import (
    build_ssrf_safe_opener,
    validate_fetch_url,
    validate_redirect_target,
)
from app.security.uploads import detect_content_type, validate_client_filename
from fastapi.testclient import TestClient
from sqlalchemy import text


def _build_pdf_with_pages(pages: int) -> bytes:
    doc = pdfium.PdfDocument.new()
    try:
        for _ in range(pages):
            doc.new_page(200, 200)
        buf = io.BytesIO()
        doc.save(buf)
        return buf.getvalue()
    finally:
        doc.close()


@pytest.mark.security
def test_p6_upload_guards_reject_renamed_exe_huge_pdf_zip_bomb_and_traversal() -> None:
    """P6: Upload guards reject renamed PE executables, >800-page PDFs, zip bombs, and traversal."""
    # 1. Renamed Windows PE executable uploaded as .pdf
    pe_bytes = b"MZ\x90\x00\x03\x00\x00\x00\x04\x00\x00\x00\xff\xff\x00\x00payload"
    with pytest.raises(AppError) as exe_exc:
        detect_content_type(".pdf", pe_bytes)
    assert exe_exc.value.code == "FILE_REJECTED"

    # 2. PDF exceeding max page count (801 pages > default 800)
    huge_pdf = _build_pdf_with_pages(801)
    with pytest.raises(AppError) as page_exc:
        check_pdf_page_count(huge_pdf, max_pages=800)
    assert page_exc.value.code == "FILE_REJECTED"

    # 3. Decompression bomb (.xlsx archive with extreme compression ratio)
    bomb_buf = io.BytesIO()
    with zipfile.ZipFile(bomb_buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("[Content_Types].xml", "<Types/>")
        zf.writestr("xl/workbook.xml", b"0" * (2 * 1024 * 1024))
    with pytest.raises(AppError) as bomb_exc:
        detect_content_type(".xlsx", bomb_buf.getvalue())
    assert bomb_exc.value.code == "FILE_REJECTED"

    # 4. Path-traversal client filenames
    for bad_name in (
        "../../etc/passwd.pdf",
        "..\\..\\secret.pdf",
        "%2e%2e/x.pdf",
        "bad\x00.pdf",
    ):
        with pytest.raises(AppError) as trav_exc:
            validate_client_filename(bad_name)
        assert trav_exc.value.code == "FILE_REJECTED"


@pytest.mark.security
def test_p6_ssrf_blocks_private_loopback_metadata_and_redirects() -> None:
    """P6: SSRF guard rejects private/loopback/link-local hosts and unsafe redirect targets."""
    allow = ["api.example.com"]
    blocked_urls = [
        "https://127.0.0.1/status",
        "https://localhost/admin",
        "https://[::1]/meta",
        "https://10.0.0.5/internal",
        "https://172.16.4.2/internal",
        "https://192.168.1.10/router",
        "https://169.254.169.254/latest/meta-data/",
        "http://api.example.com/non-tls",
    ]
    for target in blocked_urls:
        with pytest.raises(AppError) as exc:
            validate_fetch_url(target, allowlist=allow, resolve_dns=False)
        assert exc.value.code == "VALIDATION_ERROR"

    # Redirect hop targeting loopback or unapproved host is blocked before follow
    for redirect_loc in (
        "https://127.0.0.1/internal",
        "http://169.254.169.254/latest/meta-data/",
        "https://evil.example.org/steal",
    ):
        with pytest.raises(AppError) as redir_exc:
            validate_redirect_target(
                "https://api.example.com/start",
                redirect_loc,
                allowlist=allow,
                resolve_dns=False,
            )
        assert redir_exc.value.code == "VALIDATION_ERROR"

    opener = build_ssrf_safe_opener(allowlist=allow, resolve_dns=False)
    redirect_handler = next(
        h
        for h in opener.handlers  # type: ignore[attr-defined]
        if h.__class__.__name__ == "_SafeRedirectHandler"
    )
    req = urllib.request.Request("https://api.example.com/start")
    with pytest.raises(AppError):
        redirect_handler.redirect_request(
            req, io.BytesIO(), 302, "Found", {}, "https://127.0.0.1/pivot"
        )


@pytest.mark.security
def test_p6_schema_walk_enforces_security_headers_and_rate_limits(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """P6: Walk OpenAPI schema routes to verify security headers and per-IP rate limiting."""
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path / 'schema_walk.db'}")
    monkeypatch.setenv("ARTIFACT_DIR", str(tmp_path / "artifacts"))
    monkeypatch.setenv("ALLOW_ACTING_USER_HEADER", "true")
    monkeypatch.setenv("RATE_LIMIT_PER_MIN", "60")
    app = create_app(init_on_create=True)

    schema = app.openapi()
    with TestClient(app) as client:
        headers = {"X-Acting-User": "u-admin"}
        checked = 0
        for raw_path, ops in sorted(schema["paths"].items()):
            # Pick parameter-less GET endpoints plus a concrete nonexistent-ID GET to walk routes
            concrete_path = (
                raw_path.replace("{deal_id}", "synthetic-missing-deal")
                .replace("{doc_id}", "synthetic-missing-doc")
                .replace("{run_id}", "synthetic-missing-run")
                .replace("{output_id}", "synthetic-missing-out")
                .replace("{job_id}", "synthetic-missing-job")
                .replace("{metric_id}", "synthetic-missing-metric")
                .replace("{field_key}", "pat")
                .replace("{page_index}", "0")
            )
            if "get" in ops and concrete_path != "/metrics":
                resp = client.get(concrete_path, headers=headers)
                assert resp.headers.get("X-Content-Type-Options") == "nosniff"
                assert resp.headers.get("X-Frame-Options") == "DENY"
                assert resp.headers.get("Referrer-Policy") == "no-referrer"
                checked += 1
        assert checked >= 15

        # Exceed rate limit (RATE_LIMIT_PER_MIN=60)
        statuses: list[int] = []
        for _ in range(70):
            r = client.get("/api/v1/users")
            statuses.append(r.status_code)
            assert r.headers.get("X-Content-Type-Options") == "nosniff"
        assert 429 in statuses


@pytest.mark.security
def test_p6_audit_chain_tamper_and_concurrent_writers(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """P6: Concurrent audit writers serialize cleanly and database tampering is detected."""
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path / 'audit_conc.db'}")
    monkeypatch.setenv("ARTIFACT_DIR", str(tmp_path / "artifacts"))
    app = create_app(init_on_create=True)
    sf = app.state.session_factory

    def _write_event(idx: int) -> int:
        ev = append_audit_event(
            sf,
            deal_id="synthetic-conc-deal",
            actor_id="u-maker",
            actor_kind="USER",
            action=f"CONCURRENT_WRITE_{idx}",
            ref_type="deal",
            ref_id="synthetic-conc-deal",
            reason="SYNTHETIC concurrency check",
        )
        return int(ev.seq)

    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
        futs = [pool.submit(_write_event, i) for i in range(12)]
        seqs = sorted(f.result() for f in futs)

    assert seqs == list(range(1, 13))
    with sf() as db:
        ok_res = verify_chain(db, "synthetic-conc-deal")
    assert ok_res["valid"] is True
    assert ok_res["count"] == 12

    # Drop write-once trigger in test DB directly to simulate out-of-band storage tampering
    with sf() as session:
        session.execute(text("DROP TRIGGER IF EXISTS trg_audit_events_no_update"))
        session.execute(
            text(
                "UPDATE audit_events SET reason = 'TAMPERED' "
                "WHERE deal_id = 'synthetic-conc-deal' AND seq = 5"
            )
        )
        session.commit()

    with sf() as db:
        bad_res = verify_chain(db, "synthetic-conc-deal")
    assert bad_res["valid"] is False
    assert bad_res["first_broken_seq"] == 5


@pytest.mark.security
def test_p6_secret_store_never_returns_or_logs_plaintext_keys(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """P6: SecretStore writes are encrypted and keys never appear in HTTP responses or logs."""
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path / 'secrets_log.db'}")
    monkeypatch.setenv("ARTIFACT_DIR", str(tmp_path / "artifacts"))
    monkeypatch.setenv("ALLOW_ACTING_USER_HEADER", "true")
    monkeypatch.setenv("SECRET_MASTER_KEY", "SYNTHETIC-master-key-for-p6-test")
    secret_val = "sk-ant-SYNTHETIC-SECRET-NEVER-LEAK-987654321"

    app = create_app(init_on_create=True)
    with caplog.at_level(logging.DEBUG), TestClient(app) as client:
        headers = {"X-Acting-User": "u-admin"}
        post_resp = client.post(
            "/api/v1/admin/keys",
            headers=headers,
            json={"provider": "anthropic", "api_key": secret_val},
        )
        assert post_resp.status_code == 200
        assert secret_val not in post_resp.text

        list_resp = client.get("/api/v1/admin/keys", headers=headers)
        assert list_resp.status_code == 200
        assert secret_val not in list_resp.text

        test_resp = client.post("/api/v1/admin/keys/anthropic/test", headers=headers)
        assert test_resp.status_code == 200
        assert secret_val not in test_resp.text

    full_logs = "\n".join(rec.getMessage() for rec in caplog.records)
    assert secret_val not in full_logs
    assert "sk-ant-" not in full_logs
