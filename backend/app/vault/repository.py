"""Where the vault keeps document records and their history (P2.1 database adapter).

`VaultRepository` is the interface the Vault uses. `MemoryRepository` is the default.
`SqliteRepository` uses the standard-library sqlite3 with parameterised statements only.

Integration with the P1 database models is UNSURE: no P1 models exist on this branch, and
SQLAlchemy is not installed in this worktree. The table below is this adapter's own and is not a
migration; the integrator maps it onto the P1 `document` model (or replaces this class with a
SQLAlchemy one) when those exist.
"""

from __future__ import annotations

import sqlite3
from typing import Protocol

from app.vault.registry import Confidentiality, DocType, DocumentRecord

History = tuple[str, str, str]  # (event, actor, detail)


class VaultRepository(Protocol):
    def get(self, doc_id: str) -> DocumentRecord | None: ...

    def save(self, record: DocumentRecord) -> None:
        """Insert a record, or replace the one with the same doc_id."""

    def find(self, deal_id: str, doc_type: DocType) -> list[DocumentRecord]: ...

    def append_history(self, doc_id: str, entry: History) -> None: ...

    def history(self, doc_id: str) -> list[History]: ...


class MemoryRepository:
    def __init__(self) -> None:
        self._records: dict[str, DocumentRecord] = {}
        self._history: dict[str, list[History]] = {}

    def get(self, doc_id: str) -> DocumentRecord | None:
        return self._records.get(doc_id)

    def save(self, record: DocumentRecord) -> None:
        self._records[record.doc_id] = record

    def find(self, deal_id: str, doc_type: DocType) -> list[DocumentRecord]:
        return [
            r for r in self._records.values() if r.deal_id == deal_id and r.doc_type is doc_type
        ]

    def append_history(self, doc_id: str, entry: History) -> None:
        self._history.setdefault(doc_id, []).append(entry)

    def history(self, doc_id: str) -> list[History]:
        return list(self._history.get(doc_id, []))


_COLUMNS = (
    "doc_id", "deal_id", "filename", "doc_type", "tier", "version", "owner",
    "confidentiality", "licence_note", "sha256", "size_bytes", "registered_at",
)  # fmt: skip
_SCHEMA = (
    """CREATE TABLE IF NOT EXISTS vault_document (
        doc_id TEXT PRIMARY KEY, deal_id TEXT NOT NULL, filename TEXT NOT NULL,
        doc_type TEXT NOT NULL, tier INTEGER NOT NULL, version INTEGER NOT NULL,
        owner TEXT NOT NULL, confidentiality TEXT NOT NULL, licence_note TEXT NOT NULL,
        sha256 TEXT NOT NULL, size_bytes INTEGER NOT NULL, registered_at REAL NOT NULL)""",
    """CREATE TABLE IF NOT EXISTS vault_document_history (
        seq INTEGER PRIMARY KEY AUTOINCREMENT, doc_id TEXT NOT NULL,
        event TEXT NOT NULL, actor TEXT NOT NULL, detail TEXT NOT NULL)""",
    "CREATE INDEX IF NOT EXISTS ix_vault_document_deal ON vault_document (deal_id, doc_type)",
)
_SQL_GET_DOC = (
    "SELECT doc_id, deal_id, filename, doc_type, tier, version, owner, "
    "confidentiality, licence_note, sha256, size_bytes, registered_at "
    "FROM vault_document WHERE doc_id = ?"
)
_SQL_FIND_DOCS = (
    "SELECT doc_id, deal_id, filename, doc_type, tier, version, owner, "
    "confidentiality, licence_note, sha256, size_bytes, registered_at "
    "FROM vault_document WHERE deal_id = ? AND doc_type = ?"
)
_SQL_INSERT_DOC = (
    "INSERT OR REPLACE INTO vault_document "
    "(doc_id, deal_id, filename, doc_type, tier, version, owner, "
    "confidentiality, licence_note, sha256, size_bytes, registered_at) "
    "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)"
)


def _record(row: tuple[object, ...]) -> DocumentRecord:
    data = dict(zip(_COLUMNS, row, strict=True))
    data["doc_type"] = DocType(str(data["doc_type"]))
    data["confidentiality"] = Confidentiality(str(data["confidentiality"]))
    return DocumentRecord.model_validate(data)


class SqliteRepository:
    def __init__(self, connection: sqlite3.Connection) -> None:
        self._db = connection
        with self._db:
            for statement in _SCHEMA:
                self._db.execute(statement)

    def get(self, doc_id: str) -> DocumentRecord | None:
        row = self._db.execute(_SQL_GET_DOC, (doc_id,)).fetchone()
        return _record(row) if row else None

    def save(self, record: DocumentRecord) -> None:
        values = [getattr(record, c) for c in _COLUMNS]
        values = [v.value if isinstance(v, DocType | Confidentiality) else v for v in values]
        with self._db:
            self._db.execute(_SQL_INSERT_DOC, values)

    def find(self, deal_id: str, doc_type: DocType) -> list[DocumentRecord]:
        rows = self._db.execute(_SQL_FIND_DOCS, (deal_id, doc_type.value)).fetchall()
        return [_record(r) for r in rows]

    def append_history(self, doc_id: str, entry: History) -> None:
        with self._db:
            self._db.execute(
                "INSERT INTO vault_document_history (doc_id, event, actor, detail)"
                " VALUES (?, ?, ?, ?)",
                (doc_id, *entry),
            )

    def history(self, doc_id: str) -> list[History]:
        rows = self._db.execute(
            "SELECT event, actor, detail FROM vault_document_history WHERE doc_id = ? ORDER BY seq",
            (doc_id,),
        ).fetchall()
        return [(str(a), str(b), str(c)) for a, b, c in rows]
