"""Security test suite for P1.8 helpers (T-SEC-01..40, Spec 11.8, Annex I.6)."""

from __future__ import annotations

import io
import zipfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient


def _minimal_pdf_bytes(*, extra_obj: str = "") -> bytes:
    body = (
        "%PDF-1.4\n"
        "1 0 obj<</Type/Catalog/Pages 2 0 R" + extra_obj + ">>endobj\n"
        "2 0 obj<</Type/Pages/Count 1/Kids[3 0 R]>>endobj\n"
        "3 0 obj<</Type/Page/MediaBox[0 0 200 200]/Parent 2 0 R>>endobj\n"
        "xref\n0 4\n0000000000 65535 f \n"
        "trailer<</Size 4/Root 1 0 R>>\nstartxref\n0\n%%EOF\n"
    )
    return body.encode("ascii")


def _minimal_xlsx_bytes(*, include_macro: bool = False) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("[Content_Types].xml", "<Types/>")
        zf.writestr("xl/workbook.xml", "<workbook/>")
        if include_macro:
            zf.writestr("xl/vbaProject.bin", b"macro-bytes")
    return buf.getvalue()


@pytest.mark.security
@pytest.mark.parametrize(
    "bad_name",
    [
        "../evil.pdf",
        "..\\evil.pdf",
        "/etc/passwd",
        "C:\\Windows\\win.ini",
        "bad\x00.pdf",
        "sub/dir/file.pdf",
        ".",
        "..",
    ],
)
def test_t_sec_01_to_08_path_traversal_rejected(bad_name: str) -> None:
    """T-SEC-01..08: Path traversal and unsafe client filenames are rejected."""
    from app.errors import AppError
    from app.security.uploads import validate_client_filename

    with pytest.raises(AppError) as exc:
        validate_client_filename(bad_name)
    assert exc.value.code == "FILE_REJECTED"


@pytest.mark.security
def test_t_sec_09_safe_storage_name_uses_uuid() -> None:
    """T-SEC-09: Server storage filename never trusts client filename."""
    from app.security.uploads import safe_storage_name

    stored = safe_storage_name("Tonbo RHP (Final).pdf")
    assert stored.endswith(".pdf")
    assert "Tonbo" not in stored
    assert "/" not in stored and "\\" not in stored


@pytest.mark.security
def test_t_sec_10_to_14_upload_size_and_page_limits() -> None:
    """T-SEC-10..14: Size limits (empty, oversized) and PDF page limits enforced."""
    from app.errors import AppError
    from app.security.limits import check_pdf_page_count, check_upload_size

    with pytest.raises(AppError):
        check_upload_size(0, max_mb=50)
    with pytest.raises(AppError):
        check_upload_size(51 * 1024 * 1024, max_mb=50)
    check_upload_size(1024, max_mb=50)

    pdf = _minimal_pdf_bytes()
    assert check_pdf_page_count(pdf, max_pages=10) == 1
    with pytest.raises(AppError):
        check_pdf_page_count(pdf, max_pages=0)


@pytest.mark.security
def test_t_sec_15_to_22_content_sniffing_eicar_and_active_pdf() -> None:
    """T-SEC-15..22: Magic-byte sniffing, ZIP rejection, EICAR, and active PDF rejection."""
    from app.errors import AppError
    from app.security.uploads import validate_upload

    # Valid minimal PDF passes
    res = validate_upload("tonbo.pdf", _minimal_pdf_bytes(), max_mb=50, max_pages=800)
    assert res["ext"] == ".pdf"

    # Valid XLSX passes, macro-enabled rejected
    xlsx_res = validate_upload("working.xlsx", _minimal_xlsx_bytes(), max_mb=50, max_pages=800)
    assert xlsx_res["ext"] == ".xlsx"
    with pytest.raises(AppError):
        validate_upload(
            "macro.xlsx",
            _minimal_xlsx_bytes(include_macro=True),
            max_mb=50,
            max_pages=800,
        )

    # Plain ZIP or EXE spoofed as .pdf rejected
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("readme.txt", "zip")
    with pytest.raises(AppError):
        validate_upload("archive.zip", buf.getvalue(), max_mb=50, max_pages=800)
    with pytest.raises(AppError):
        validate_upload("spoof.pdf", b"MZ\x90\x00not-a-pdf", max_mb=50, max_pages=800)

    # EICAR test string rejected
    eicar = b"X5O!P%@AP[4\\PZX54(P^)7CC)7}$EICAR-STANDARD-ANTIVIRUS-TEST-FILE!$H+H*"
    with pytest.raises(AppError):
        validate_upload("note.html", b"<html>" + eicar + b"</html>", max_mb=50, max_pages=800)

    # PDF active content rejected (/JavaScript, /OpenAction, /Launch, /EmbeddedFile)
    for marker in ("/JavaScript (alert(1))", "/OpenAction 1 0 R", "/Launch /Win"):
        bad_pdf = _minimal_pdf_bytes(extra_obj=marker)
        with pytest.raises(AppError):
            validate_upload("active.pdf", bad_pdf, max_mb=50, max_pages=800)


@pytest.mark.security
@pytest.mark.parametrize(
    "bad_url",
    [
        "http://127.0.0.1/admin",
        "https://localhost/secret",
        "https://169.254.169.254/latest/meta-data/",
        "https://10.0.0.1/internal",
        "https://192.168.1.10/router",
        "https://[::1]/loopback",
        "file:///D:/aura-ipo/.env",
        "https://evil.example.com/data",  # not in allowlist
    ],
)
def test_t_sec_23_to_30_ssrf_guard_blocks_internal_and_unlisted(bad_url: str) -> None:
    """T-SEC-23..30: SSRF guard blocks loopback, metadata, private IPs, file://, unlisted hosts."""
    from app.errors import AppError
    from app.security.ssrf import validate_fetch_url

    with pytest.raises(AppError) as exc:
        validate_fetch_url(bad_url, allowlist={"www.sebi.gov.in", "www.nseindia.com"})
    assert exc.value.code == "VALIDATION_ERROR"


@pytest.mark.security
def test_t_sec_31_ssrf_allows_allowlisted_https() -> None:
    """T-SEC-31: SSRF guard allows explicitly allowlisted public HTTPS hosts."""
    from app.security.ssrf import validate_fetch_url

    ok = validate_fetch_url(
        "https://www.sebi.gov.in/filings/tonbo.pdf",
        allowlist={"www.sebi.gov.in"},
        resolve_dns=False,
    )
    assert ok == "https://www.sebi.gov.in/filings/tonbo.pdf"


@pytest.mark.security
def test_t_sec_32_to_35_rate_limiter_and_xss_escape() -> None:
    """T-SEC-32..35: Rate limiter enforces cap and HTML escaping neutralises XSS."""
    from app.errors import AppError
    from app.security.headers import escape_html
    from app.security.ratelimit import RateLimiter

    rl = RateLimiter(max_requests=2, window_seconds=60)
    rl.check("10.1.2.3", "/upload")
    rl.check("10.1.2.3", "/upload")
    with pytest.raises(AppError) as exc:
        rl.check("10.1.2.3", "/upload")
    assert exc.value.http_status == 429

    escaped = escape_html('<script>alert("xss")</script>')
    assert "<script>" not in escaped
    assert "&lt;script&gt;" in escaped


@pytest.mark.security
def test_t_sec_36_to_40_security_headers_present_on_responses(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """T-SEC-36..40: CSP, nosniff, X-Frame-Options, Referrer-Policy set on HTTP responses."""
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path / 'hdr.db'}")
    from app.main import create_app

    client = TestClient(create_app())
    r = client.get("/healthz")
    assert r.status_code == 200
    assert r.headers["X-Content-Type-Options"] == "nosniff"
    assert r.headers["X-Frame-Options"] == "DENY"
    assert r.headers["Referrer-Policy"] == "no-referrer"
    assert "default-src 'self'" in r.headers["Content-Security-Policy"]
