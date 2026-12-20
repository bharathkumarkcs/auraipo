"""P2.1 vault without a database: AC-IN-1..4, FR-IN-01..04, 06, 07."""

from __future__ import annotations

import io
import zipfile
from pathlib import Path
from typing import Any

import pytest
from app.vault.registry import (
    Confidentiality,
    DocType,
    DocumentRecord,
    TamperedFileError,
    UploadRejectedError,
    Vault,
    classify_by_content,
)
from app.vault.store import BlobStore

PDF_BYTES = b"%PDF-1.7\n1 0 obj\n<< /Type /Catalog >>\nendobj\n%%EOF\n"
RHP_TEXT = "(Please scan this QR Code)\nRED HERRING PROSPECTUS\nDated October 10, 2026\n"


def make_vault(tmp_path: Path, **kw: Any) -> Vault:
    ticks = iter(range(1, 1000))
    return Vault(BlobStore(tmp_path / "blobs"), clock=lambda: float(next(ticks)), **kw)


def register(
    vault: Vault,
    data: bytes = PDF_BYTES,
    name: str = "rhp.pdf",
    text: str = RHP_TEXT,
    **kw: Any,
) -> tuple[DocumentRecord, bool]:
    return vault.register(
        data,
        name,
        owner="issuer",
        licence_note="public filing",
        first_page_text=text,
        **kw,
    )


@pytest.mark.unit
def test_ac_in_1_same_file_twice_is_stored_once_and_shares_the_checksum(
    tmp_path: Path,
) -> None:
    vault = make_vault(tmp_path)

    first, created_a = register(vault)
    second, created_b = register(vault)

    assert created_a and not created_b
    assert first.sha256 == second.sha256 and first.doc_id == second.doc_id
    assert len(list((tmp_path / "blobs").rglob("*.blob"))) == 1


@pytest.mark.unit
def test_ac_in_2_a_tampered_file_is_detected_on_read(tmp_path: Path) -> None:
    vault = make_vault(tmp_path)
    record, _ = register(vault)
    blob = next((tmp_path / "blobs").rglob("*.blob"))
    blob.chmod(0o600)
    blob.write_bytes(PDF_BYTES.replace(b"Catalog", b"Catalox"))  # one byte changed

    with pytest.raises(TamperedFileError):
        vault.read(record.doc_id)


@pytest.mark.unit
def test_untouched_file_reads_back_identical(tmp_path: Path) -> None:
    vault = make_vault(tmp_path)
    record, _ = register(vault)

    assert vault.read(record.doc_id) == PDF_BYTES


@pytest.mark.unit
@pytest.mark.parametrize(
    "name",
    [
        "../evil.pdf",
        "..\\evil.pdf",
        "a/b.pdf",
        "C:\\x.pdf",
        "x\x00.pdf",
        "/etc/passwd.pdf",
    ],
)
def test_ac_in_3_path_tricks_in_the_file_name_are_rejected(tmp_path: Path, name: str) -> None:
    with pytest.raises(UploadRejectedError) as err:
        register(make_vault(tmp_path), name=name)

    assert err.value.code == "PATH_TRICK"


@pytest.mark.unit
def test_ac_in_3_zip_archives_and_zip_slip_entries_are_rejected(tmp_path: Path) -> None:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("../../evil.txt", "x")
    vault = make_vault(tmp_path)

    with pytest.raises(UploadRejectedError) as plain_zip:
        register(vault, buf.getvalue(), "bundle.zip")
    with pytest.raises(UploadRejectedError) as slip:
        register(vault, buf.getvalue(), "sheet.xlsx")

    assert plain_zip.value.code == "TYPE_NOT_ALLOWED" and slip.value.code == "ZIP_SLIP"


@pytest.mark.unit
def test_real_xlsx_container_is_accepted(tmp_path: Path) -> None:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("[Content_Types].xml", "<Types/>")
        z.writestr("xl/workbook.xml", "<workbook/>")

    record, _ = register(make_vault(tmp_path), buf.getvalue(), "book.xlsx", text="")

    assert record.filename == "book.xlsx"


@pytest.mark.unit
@pytest.mark.parametrize(
    ("data", "name", "code"),
    [
        pytest.param(b"not a pdf", "a.pdf", "CONTENT_MISMATCH", id="pdf-magic"),
        pytest.param(
            PDF_BYTES + b"/JavaScript (app.alert(1))",
            "a.pdf",
            "ACTIVE_CONTENT",
            id="pdf-javascript",
        ),
        pytest.param(PDF_BYTES + b"/Launch", "a.pdf", "ACTIVE_CONTENT", id="pdf-launch"),
        pytest.param(
            b"X5O!P%@AP[4\\PZX54(P^)7CC)7}$EICAR-STANDARD-ANTIVIRUS-TEST-FILE!$H+H*",
            "a.csv",
            "MALWARE_TEST_STRING",
            id="eicar",
        ),
        pytest.param(b"", "a.pdf", "EMPTY", id="empty"),
        pytest.param(PDF_BYTES, "a.exe", "TYPE_NOT_ALLOWED", id="extension"),
        pytest.param(PDF_BYTES * 50, "a.pdf", "TOO_LARGE", id="size"),
    ],
)
def test_unsafe_uploads_are_rejected_with_a_code(
    tmp_path: Path, data: bytes, name: str, code: str
) -> None:
    vault = make_vault(tmp_path, max_bytes=len(PDF_BYTES) * 10)

    with pytest.raises(UploadRejectedError) as err:
        register(vault, data, name)

    assert err.value.code == code


@pytest.mark.unit
def test_record_has_every_fr_in_02_field_and_a_tier(tmp_path: Path) -> None:
    record, _ = register(make_vault(tmp_path), confidentiality=Confidentiality.PUBLIC)

    assert record.doc_type is DocType.RHP and record.tier == 1
    assert record.owner == "issuer" and record.licence_note == "public filing"
    assert len(record.sha256) == 64 and record.size_bytes == len(PDF_BYTES)
    assert record.registered_at > 0 and record.version == 1 and record.filename == "rhp.pdf"


@pytest.mark.unit
@pytest.mark.parametrize(
    ("text", "doc_type", "tier"),
    [
        pytest.param("DRAFT RED HERRING PROSPECTUS\nDated", DocType.DRHP, 1, id="drhp"),
        pytest.param("RED HERRING PROSPECTUS\nDated", DocType.RHP, 1, id="rhp"),
        pytest.param(
            "ABRIDGED PROSPECTUS\nfor the Red Herring Prospectus",
            DocType.EXCHANGE_FILING,
            2,
            id="abridged-not-rhp",
        ),
        pytest.param("PRICE BAND ADVERTISEMENT\n", DocType.PRICE_BAND_AD, 2, id="price-band"),
        pytest.param("Rating Rationale\nCRISIL", DocType.RATING_RATIONALE, 5, id="rating"),
        pytest.param("Extract of the Investment Policy", DocType.POLICY_EXTRACT, 4, id="policy"),
        pytest.param(
            "Summary of exposure to the sector",
            DocType.EXPOSURE_SUMMARY,
            4,
            id="exposure",
        ),
        pytest.param("random notes", DocType.OTHER, 6, id="other"),
    ],
)
def test_content_classification_and_tier(text: str, doc_type: DocType, tier: int) -> None:
    result = classify_by_content(text)

    assert result.doc_type is doc_type and result.tier == tier


@pytest.mark.unit
def test_classification_can_be_corrected_and_the_correction_is_kept(
    tmp_path: Path,
) -> None:
    vault = make_vault(tmp_path)
    record, _ = register(vault, text="random notes")

    fixed = vault.correct_type(record.doc_id, DocType.RHP, actor="analyst-1")

    assert record.doc_type is DocType.OTHER and fixed.doc_type is DocType.RHP and fixed.tier == 1
    assert vault.history(record.doc_id)[-1] == (
        "type_corrected",
        "analyst-1",
        "OTHER->RHP",
    )


@pytest.mark.unit
def test_new_file_of_the_same_type_makes_a_new_version_and_keeps_the_old_one(
    tmp_path: Path,
) -> None:
    vault = make_vault(tmp_path)
    v1, _ = register(vault, deal_id="deal-1")
    v2, created = register(vault, PDF_BYTES + b"\n% revised\n", deal_id="deal-1")

    assert created and v2.version == 2 and v2.doc_id != v1.doc_id
    assert vault.read(v1.doc_id) == PDF_BYTES  # replay can still load version 1
    assert [r.version for r in vault.versions("deal-1", DocType.RHP)] == [1, 2]
    assert vault.latest("deal-1", DocType.RHP).doc_id == v2.doc_id  # type: ignore[union-attr]


@pytest.mark.unit
def test_ac_in_4_missing_rhp_raises_a_missing_exception(tmp_path: Path) -> None:
    vault = make_vault(tmp_path)

    assert [m.doc_type for m in vault.missing("deal-1")] == [DocType.RHP]
    register(vault, deal_id="deal-1")
    assert vault.missing("deal-1") == []
    other = vault.missing("deal-2")
    assert other[0].code == "MISSING" and other[0].deal_id == "deal-2"


@pytest.mark.unit
def test_checklist_is_configurable_not_hard_coded(tmp_path: Path) -> None:
    vault = make_vault(tmp_path, mandatory=(DocType.RHP, DocType.POLICY_EXTRACT))
    register(vault, deal_id="d")

    assert [m.doc_type for m in vault.missing("d")] == [DocType.POLICY_EXTRACT]


@pytest.mark.unit
def test_blobs_are_write_once_and_read_only_on_disk(tmp_path: Path) -> None:
    store = BlobStore(tmp_path / "blobs")
    digest = store.put(b"hello")

    assert store.put(b"hello") == digest
    assert store.get(digest) == b"hello"
    with pytest.raises(PermissionError):
        (tmp_path / "blobs" / digest[:2] / f"{digest}.blob").write_bytes(b"x")
