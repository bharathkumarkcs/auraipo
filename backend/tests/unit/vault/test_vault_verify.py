"""Vault.verify: re-hash the stored blob against the registered checksum and keep the result."""

from __future__ import annotations

from pathlib import Path

import pytest
from app.vault.registry import Vault
from app.vault.store import BlobStore

pytestmark = pytest.mark.unit

PDF = b"%PDF-1.7\n1 0 obj\n<< /Type /Catalog >>\nendobj\n%%EOF\n"


def _vault(tmp_path: Path) -> tuple[Vault, BlobStore]:
    store = BlobStore(tmp_path / "blobs")
    return Vault(store, clock=lambda: 1.0), store


def _record(vault: Vault):  # type: ignore[no-untyped-def]
    return vault.register(PDF, "a.pdf", owner="analyst", licence_note="public", deal_id="d")[0]


def test_an_intact_blob_verifies_and_the_check_is_recorded(tmp_path: Path) -> None:
    vault, _ = _vault(tmp_path)
    record = _record(vault)
    assert vault.verify(record.doc_id, actor="checker") is True
    assert vault.history(record.doc_id)[-1] == (
        "checksum_verified",
        "checker",
        record.sha256,
    )


def test_a_changed_blob_fails_and_the_failure_is_recorded(tmp_path: Path) -> None:
    vault, store = _vault(tmp_path)
    record = _record(vault)
    blob = store.path_for(record.sha256)
    blob.chmod(0o666)
    blob.write_bytes(PDF + b"tampered")
    assert vault.verify(record.doc_id, actor="checker") is False
    assert vault.history(record.doc_id)[-1][0] == "checksum_failed"


def test_a_missing_blob_fails_without_raising(tmp_path: Path) -> None:
    vault, store = _vault(tmp_path)
    record = _record(vault)
    path = store.path_for(record.sha256)
    path.chmod(0o666)
    path.unlink()
    assert vault.verify(record.doc_id, actor="checker") is False
    assert vault.history(record.doc_id)[-1] == ("checksum_failed", "checker", "missing")


def test_verifying_an_unknown_document_is_a_key_error(tmp_path: Path) -> None:
    vault, _ = _vault(tmp_path)
    with pytest.raises(KeyError):
        vault.verify("0" * 16, actor="checker")


def test_upload_checks_reject_bad_ooxml_zip_and_bad_image_magic() -> None:
    import io
    import zipfile

    from app.vault.checks import UploadRejectedError, check_upload

    with pytest.raises(UploadRejectedError) as exc_bad_zip:
        check_upload(b"not a zip archive", "model.xlsx")
    assert exc_bad_zip.value.code == "CONTENT_MISMATCH"

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("sheet1.xml", "<x/>")
    with pytest.raises(UploadRejectedError) as exc_no_ct:
        check_upload(buf.getvalue(), "model.docx")
    assert exc_no_ct.value.code == "CONTENT_MISMATCH"

    with pytest.raises(UploadRejectedError) as exc_png:
        check_upload(b"GIF89a", "scan.png")
    assert exc_png.value.code == "CONTENT_MISMATCH"

    with pytest.raises(UploadRejectedError) as exc_jpg:
        check_upload(b"\x89PNG\r\n", "photo.jpg")
    assert exc_jpg.value.code == "CONTENT_MISMATCH"


def test_blob_store_rejects_malformed_sha256_and_vault_handles_duplicates_tiers_versions(
    tmp_path: Path,
) -> None:
    from app.vault.registry import DocType

    vault, store = _vault(tmp_path)
    with pytest.raises(ValueError):
        store.path_for("not-a-sha256")

    r1, created1 = vault.register(
        PDF,
        "rhp_v1.pdf",
        owner="analyst",
        licence_note="public",
        deal_id="d1",
        doc_type=DocType.RHP,
    )
    r_dup, created_dup = vault.register(
        PDF,
        "rhp_dup.pdf",
        owner="analyst",
        licence_note="public",
        deal_id="d1",
        doc_type=DocType.RHP,
    )
    r2, created2 = vault.register(
        PDF + b"%comment\n",
        "rhp_v2.pdf",
        owner="analyst",
        licence_note="public",
        deal_id="d1",
        doc_type=DocType.RHP,
    )
    assert created1 is True and created_dup is False and created2 is True
    assert r_dup.doc_id == r1.doc_id
    assert (r1.tier, r1.version) == (1, 1)
    assert (r2.tier, r2.version) == (1, 2)
    assert vault.history(r1.doc_id)[0] == ("registered", "analyst", r1.sha256)
