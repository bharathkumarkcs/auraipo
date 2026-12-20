"""P2.1 / T3: the vault on SQLAlchemy over the P1 `documents` table (SQLite; PostgreSQL if set)."""

from __future__ import annotations

import datetime as dt
import os
from pathlib import Path

import pytest
from app.db import create_session_factory, init_db
from app.models.base import utc_now
from app.models.deals import Deal
from app.models.documents import Document
from app.vault.registry import Confidentiality, DocType, TamperedFileError, Vault
from app.vault.sql_repository import SqlAlchemyRepository
from app.vault.store import BlobStore
from sqlalchemy import text
from sqlalchemy.orm import Session, sessionmaker

pytestmark = pytest.mark.unit

PDF = b"%PDF-1.7\n1 0 obj\n<< /Type /Catalog >>\nendobj\n%%EOF\n"
PDF_2 = PDF + b"% second version\n"
RHP = "RED HERRING PROSPECTUS\n"
DEALS = ("deal-1", "deal-2")


def _seed(sf: sessionmaker[Session]) -> None:
    with sf() as session:
        for deal_id in DEALS:
            session.add(
                Deal(id=deal_id, name=deal_id, issuer="SYNTHETIC LTD", board="MAINBOARD",
                     state="CREATED", created_by="u-maker", created_at=utc_now())
            )  # fmt: skip
        session.commit()


@pytest.fixture
def factory(tmp_path: Path) -> sessionmaker[Session]:
    sf = create_session_factory(f"sqlite:///{tmp_path / 'vault.sqlite'}")
    init_db(sf)
    _seed(sf)
    return sf


def _vault(tmp_path: Path, sf: sessionmaker[Session]) -> Vault:
    ticks = iter(range(1, 1000))
    return Vault(
        BlobStore(tmp_path / "blobs"),
        clock=lambda: float(next(ticks)),
        repository=SqlAlchemyRepository(sf),
    )


def _register(vault: Vault, data: bytes = PDF, name: str = "rhp.pdf"):  # type: ignore[no-untyped-def]
    return vault.register(
        data, name, owner="analyst", licence_note="public filing", first_page_text=RHP,
        deal_id="deal-1", page_count=7,
    )  # fmt: skip


def test_register_get_and_repeat_upload(tmp_path: Path, factory: sessionmaker[Session]) -> None:
    vault = _vault(tmp_path, factory)
    record, created = _register(vault)
    again, created_again = _register(vault)
    assert (created, created_again) == (True, False)
    assert again == record == vault.get(record.doc_id)
    assert record.doc_type is DocType.RHP and record.tier == 1 and record.page_count == 7
    assert record.confidentiality is Confidentiality.CONFIDENTIAL
    assert vault.read(record.doc_id) == PDF


def test_versions_latest_correction_history_and_missing(
    tmp_path: Path, factory: sessionmaker[Session]
) -> None:
    vault = _vault(tmp_path, factory)
    first, _ = _register(vault)
    second, _ = _register(vault, PDF_2, name="rhp-v2.pdf")
    assert [r.version for r in vault.versions("deal-1", DocType.RHP)] == [1, 2]
    assert vault.latest("deal-1", DocType.RHP) == second
    corrected = vault.correct_type(first.doc_id, DocType.DRHP, actor="checker")
    assert vault.get(first.doc_id) == corrected
    assert corrected.doc_type is DocType.DRHP
    assert [r.doc_id for r in vault.versions("deal-1", DocType.RHP)] == [second.doc_id]
    assert [h[0] for h in vault.history(first.doc_id)] == [
        "registered",
        "type_corrected",
    ]
    assert vault.missing("deal-2")[0].doc_type is DocType.RHP
    assert vault.missing("deal-1") == []


def test_records_survive_a_new_vault_on_the_same_database(
    tmp_path: Path, factory: sessionmaker[Session]
) -> None:
    record, _ = _register(_vault(tmp_path, factory))
    reopened = _vault(tmp_path, factory)
    assert reopened.get(record.doc_id) == record
    assert reopened.history(record.doc_id) == [("registered", "analyst", record.sha256)]


def test_quotes_in_text_are_stored_as_data(tmp_path: Path, factory: sessionmaker[Session]) -> None:
    vault = _vault(tmp_path, factory)
    record, _ = _register(vault, name="o'brien\"; DROP TABLE documents;--.pdf")
    assert vault.get(record.doc_id) == record


def test_unknown_document_is_a_key_error(tmp_path: Path, factory: sessionmaker[Session]) -> None:
    with pytest.raises(KeyError):
        _vault(tmp_path, factory).get("0" * 16)


def test_documents_row_is_never_updated_by_a_type_correction(
    tmp_path: Path, factory: sessionmaker[Session]
) -> None:
    vault = _vault(tmp_path, factory)
    record, _ = _register(vault)
    vault.correct_type(record.doc_id, DocType.OTHER, actor="checker")
    with factory() as session:
        row = session.get(Document, record.doc_id)
        assert row is not None and row.doc_type == "RHP"
        assert session.scalar(text("SELECT count(*) FROM vault_type_corrections")) == 1


def test_a_tampered_blob_is_detected(tmp_path: Path, factory: sessionmaker[Session]) -> None:
    vault = _vault(tmp_path, factory)
    record, _ = _register(vault)
    blob = BlobStore(tmp_path / "blobs").path_for(record.sha256)
    blob.chmod(0o666)
    blob.write_bytes(PDF + b"tampered")
    with pytest.raises(TamperedFileError):
        vault.read(record.doc_id)


def test_a_row_with_an_unknown_type_label_reads_as_other(
    tmp_path: Path, factory: sessionmaker[Session]
) -> None:
    with factory() as session:
        session.add(
            Document(id="x" * 16, deal_id="deal-2", filename="a.pdf", doc_type="MYSTERY",
                     sha256="a" * 64, size_bytes=1, storage_path="aa/a.blob",
                     confidentiality="secret-ish",
                     created_at=dt.datetime(2026, 1, 1, tzinfo=dt.UTC))
        )  # fmt: skip
        session.commit()
    found = SqlAlchemyRepository(factory).get("x" * 16)
    assert found is not None
    assert found.doc_type is DocType.OTHER
    assert found.confidentiality is Confidentiality.CONFIDENTIAL  # unknown label: strictest


def test_postgresql_repository_round_trip(tmp_path: Path) -> None:
    pg_url = os.getenv("TEST_POSTGRES_URL")
    if not pg_url:
        pytest.skip("PostgreSQL not available (set TEST_POSTGRES_URL for the PG vault test)")
    try:
        sf = create_session_factory(pg_url)
        with sf() as probe:
            probe.execute(text("SELECT 1"))
        init_db(sf)
    except Exception as exc:  # noqa: BLE001
        pytest.skip(f"PostgreSQL unavailable or driver missing: {exc}")
    deal_id = f"vault-{utc_now().timestamp()}"[:36]
    with sf() as session:
        session.add(
            Deal(id=deal_id, name="PG vault", issuer="SYNTHETIC LTD", board="MAINBOARD",
                 state="CREATED", created_by="u-maker", created_at=utc_now())
        )  # fmt: skip
        session.commit()
    vault = Vault(BlobStore(tmp_path / "blobs"), clock=lambda: 1.0,
                  repository=SqlAlchemyRepository(sf))  # fmt: skip
    record, created = vault.register(
        PDF, "rhp.pdf", owner="analyst", licence_note="public", first_page_text=RHP,
        deal_id=deal_id,
    )  # fmt: skip
    assert created and vault.get(record.doc_id) == record
