"""SqlAlchemyRepository: the vault records on the P1 `documents` table (P2.1, replaces sqlite3).

Mapping DocumentRecord -> Document: doc_id=id, tier=authority_tier, version=version_label "v<n>",
owner=source_owner, registered_at=created_at (UTC). `storage_path` is the blob store's relative
path. The `documents` table is write-once, so a corrected type is a new VaultTypeCorrection row,
and `get`/`find` return the latest correction applied. Only parameterised ORM statements are used.
"""

from __future__ import annotations

import datetime as dt

from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.models.documents import Document
from app.vault.models import VaultDocumentHistory, VaultTypeCorrection
from app.vault.registry import Confidentiality, DocType, DocumentRecord
from app.vault.repository import History


def _doc_type(value: str) -> DocType:
    try:
        return DocType(value)
    except ValueError:
        return DocType.OTHER


def _confidentiality(value: str) -> Confidentiality:
    try:
        return Confidentiality(value.upper())
    except ValueError:
        return Confidentiality.CONFIDENTIAL  # unknown label: the strictest reading


def _version(label: str) -> int:
    digits = label.lstrip("vV")
    return int(digits) if digits.isdigit() else 1


class SqlAlchemyRepository:
    def __init__(self, session_factory: sessionmaker[Session]) -> None:
        self._sf = session_factory

    @staticmethod
    def _latest_corrections(session: Session, doc_ids: list[str]) -> dict[str, VaultTypeCorrection]:
        if not doc_ids:
            return {}
        rows = session.scalars(
            select(VaultTypeCorrection)
            .where(VaultTypeCorrection.document_id.in_(doc_ids))
            .order_by(VaultTypeCorrection.seq.asc())
        ).all()
        return {row.document_id: row for row in rows}  # later rows overwrite earlier ones

    @staticmethod
    def _to_record(row: Document, fix: VaultTypeCorrection | None) -> DocumentRecord:
        return DocumentRecord(
            doc_id=row.id,
            deal_id=row.deal_id,
            filename=row.filename,
            doc_type=_doc_type(fix.doc_type if fix else row.doc_type),
            tier=fix.authority_tier if fix else row.authority_tier,
            version=_version(row.version_label),
            owner=row.source_owner,
            confidentiality=_confidentiality(row.confidentiality),
            licence_note=row.licence_note,
            sha256=row.sha256,
            size_bytes=int(row.size_bytes),
            registered_at=row.created_at.timestamp(),
            page_count=row.page_count,
        )

    def get(self, doc_id: str) -> DocumentRecord | None:
        with self._sf() as session:
            row = session.get(Document, doc_id)
            if row is None:
                return None
            return self._to_record(row, self._latest_corrections(session, [row.id]).get(row.id))

    def save(self, record: DocumentRecord) -> None:
        """Insert a new record. For a stored one, only a changed type is kept (as a correction)."""
        with self._sf() as session:
            row = session.get(Document, record.doc_id)
            if row is None:
                moment = dt.datetime.fromtimestamp(record.registered_at, dt.UTC)
                session.add(
                    Document(
                        id=record.doc_id,
                        deal_id=record.deal_id,
                        filename=record.filename,
                        doc_type=record.doc_type.value,
                        authority_tier=record.tier,
                        version_label=f"v{record.version}",
                        source_owner=record.owner,
                        confidentiality=record.confidentiality.value,
                        licence_note=record.licence_note,
                        sha256=record.sha256,
                        size_bytes=record.size_bytes,
                        page_count=record.page_count,
                        ingested_at=moment,
                        created_at=moment,
                        storage_path=f"{record.sha256[:2]}/{record.sha256}.blob",
                    )
                )
            else:
                current = self._to_record(
                    row, self._latest_corrections(session, [row.id]).get(row.id)
                )
                if (record.doc_type, record.tier) == (current.doc_type, current.tier):
                    return
                session.add(
                    VaultTypeCorrection(
                        document_id=record.doc_id,
                        doc_type=record.doc_type.value,
                        authority_tier=record.tier,
                    )
                )
            session.commit()

    def find(self, deal_id: str, doc_type: DocType) -> list[DocumentRecord]:
        with self._sf() as session:
            rows = session.scalars(select(Document).where(Document.deal_id == deal_id)).all()
            fixes = self._latest_corrections(session, [r.id for r in rows])
            records = [self._to_record(r, fixes.get(r.id)) for r in rows]
        return [r for r in records if r.doc_type is doc_type]

    def for_deal(self, deal_id: str, *, limit: int, offset: int) -> list[DocumentRecord]:
        """Records of one deal, newest first, with corrections applied (for the list route)."""
        with self._sf() as session:
            rows = session.scalars(
                select(Document)
                .where(Document.deal_id == deal_id)
                .order_by(Document.created_at.desc(), Document.id.asc())
                .limit(limit)
                .offset(offset)
            ).all()
            fixes = self._latest_corrections(session, [r.id for r in rows])
            return [self._to_record(r, fixes.get(r.id)) for r in rows]

    def append_history(self, doc_id: str, entry: History) -> None:
        event, actor, detail = entry
        with self._sf() as session:
            session.add(
                VaultDocumentHistory(document_id=doc_id, event=event, actor=actor, detail=detail)
            )
            session.commit()

    def history(self, doc_id: str) -> list[History]:
        with self._sf() as session:
            rows = session.scalars(
                select(VaultDocumentHistory)
                .where(VaultDocumentHistory.document_id == doc_id)
                .order_by(VaultDocumentHistory.seq.asc())
            ).all()
            return [(r.event, r.actor, r.detail) for r in rows]
