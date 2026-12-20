"""P2.1 vault behind a repository: the same behaviour in memory and in SQLite (in-memory database).

Integration with the P1 database models is UNSURE: no P1 models exist on this branch.
"""

from __future__ import annotations

import sqlite3
from collections.abc import Callable
from pathlib import Path

import pytest
from app.vault.registry import Confidentiality, DocType, Vault
from app.vault.repository import MemoryRepository, SqliteRepository, VaultRepository
from app.vault.store import BlobStore

pytestmark = pytest.mark.unit

PDF = b"%PDF-1.7\n1 0 obj\n<< /Type /Catalog >>\nendobj\n%%EOF\n"
PDF_2 = PDF + b"% second version\n"
RHP = "RED HERRING PROSPECTUS\n"
DRHP = "DRAFT RED HERRING PROSPECTUS\n"

Factory = Callable[[], VaultRepository]
FACTORIES: dict[str, Factory] = {
    "memory": MemoryRepository,
    "sqlite": lambda: SqliteRepository(sqlite3.connect(":memory:")),
}


def _vault(tmp_path: Path, repository: VaultRepository) -> Vault:
    ticks = iter(range(1, 1000))
    return Vault(
        BlobStore(tmp_path / "blobs"),
        clock=lambda: float(next(ticks)),
        repository=repository,
    )


def _register(vault: Vault, data: bytes = PDF, text: str = RHP, name: str = "rhp.pdf"):  # type: ignore[no-untyped-def]
    return vault.register(
        data, name, owner="analyst", licence_note="public filing", first_page_text=text,
        deal_id="deal-1",
    )  # fmt: skip


@pytest.mark.parametrize("kind", FACTORIES)
def test_register_get_and_repeat_upload(tmp_path: Path, kind: str) -> None:
    vault = _vault(tmp_path, FACTORIES[kind]())
    record, created = _register(vault)
    again, created_again = _register(vault)
    assert (created, created_again) == (True, False)
    assert again == record == vault.get(record.doc_id)
    assert record.doc_type is DocType.RHP and record.tier == 1
    assert record.confidentiality is Confidentiality.CONFIDENTIAL
    assert vault.read(record.doc_id) == PDF


@pytest.mark.parametrize("kind", FACTORIES)
def test_versions_latest_correction_history_and_missing(tmp_path: Path, kind: str) -> None:
    vault = _vault(tmp_path, FACTORIES[kind]())
    first, _ = _register(vault)
    second, _ = _register(vault, PDF_2, name="rhp-v2.pdf")
    assert [r.version for r in vault.versions("deal-1", DocType.RHP)] == [1, 2]
    assert vault.latest("deal-1", DocType.RHP) == second
    corrected = vault.correct_type(first.doc_id, DocType.DRHP, actor="checker")
    assert vault.get(first.doc_id) == corrected
    assert [h[0] for h in vault.history(first.doc_id)] == [
        "registered",
        "type_corrected",
    ]
    assert vault.missing("deal-2")[0].doc_type is DocType.RHP
    assert vault.missing("deal-1") == []


def test_sqlite_records_survive_a_new_vault_on_the_same_database(
    tmp_path: Path,
) -> None:
    connection = sqlite3.connect(":memory:")
    record, _ = _register(_vault(tmp_path, SqliteRepository(connection)), text=DRHP)
    reopened = _vault(tmp_path, SqliteRepository(connection))
    assert reopened.get(record.doc_id) == record
    assert reopened.history(record.doc_id) == [("registered", "analyst", record.sha256)]


def test_sqlite_stores_quotes_in_text_as_data(tmp_path: Path) -> None:
    repository = SqliteRepository(sqlite3.connect(":memory:"))
    record, _ = _register(_vault(tmp_path, repository), name="o'brien\"; DROP TABLE x;--.pdf")
    assert repository.get(record.doc_id) == record


def test_unknown_document_is_a_key_error(tmp_path: Path) -> None:
    vault = _vault(tmp_path, SqliteRepository(sqlite3.connect(":memory:")))
    with pytest.raises(KeyError):
        vault.get("0" * 16)


def test_hostile_sql_injection_inputs_treated_as_data(tmp_path: Path) -> None:
    repository = SqliteRepository(sqlite3.connect(":memory:"))
    vault = _vault(tmp_path, repository)
    record, _ = vault.register(
        PDF,
        "rhp.pdf",
        owner="analyst",
        licence_note="public filing",
        first_page_text=RHP,
        deal_id="deal' OR '1'='1",
    )

    assert repository.get("x' OR '1'='1") is None
    assert repository.find("deal-1' OR '1'='1", DocType.RHP) == []
    assert repository.find("deal' OR '1'='1", DocType.RHP) == [record]
    assert repository.history("x'; DROP TABLE vault_document_history; --") == []
    assert repository.get(record.doc_id) == record
