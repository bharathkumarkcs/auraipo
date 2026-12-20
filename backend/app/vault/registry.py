"""Vault registry (FR-IN-02..04, 06, 07). Records live in a VaultRepository (app.vault.repository):
in memory by default, or SQLite.

Tier defaults follow the source ladder of FR-IN-04. Rating rationale at tier 2 is an ASSUMPTION
(the ladder does not name it); the table is configurable (BR-05).
"""

from __future__ import annotations

import hashlib
import re
from collections.abc import Callable, Mapping, Sequence
from enum import StrEnum
from typing import TYPE_CHECKING

from pydantic import BaseModel, ConfigDict

from app.vault.checks import MAX_BYTES_DEFAULT, UploadRejectedError, check_upload
from app.vault.store import BlobStore, sha256_hex

if TYPE_CHECKING:
    from app.vault.repository import VaultRepository

__all__ = [
    "Vault",
    "DocType",
    "Confidentiality",
    "UploadRejectedError",
    "TamperedFileError",
    "classify_by_content",
]


class DocType(StrEnum):
    RHP = "RHP"
    DRHP = "DRHP"
    ANCHOR_ALLOCATION = "ANCHOR_ALLOCATION"
    ANCHOR_LETTER = "ANCHOR_LETTER"
    NSE_ISSUE_INFO = "NSE_ISSUE_INFO"
    EXCHANGE_ISSUE_INFO = "EXCHANGE_ISSUE_INFO"
    POST_ANCHOR = "POST_ANCHOR"
    POST_ANCHOR_PARAMETERS = "POST_ANCHOR_PARAMETERS"
    RATING_RATIONALE = "RATING_RATIONALE"
    PRICE_BAND_AD = "PRICE_BAND_AD"
    POLICY_EXTRACT = "POLICY_EXTRACT"
    EXPOSURE_SUMMARY = "EXPOSURE_SUMMARY"
    WEB_SNAPSHOT = "WEB_SNAPSHOT"
    PUBLIC_SNAPSHOT = "PUBLIC_SNAPSHOT"
    TEMPLATE = "TEMPLATE"
    EXCHANGE_FILING = "EXCHANGE_FILING"
    OTHER = "OTHER"


# Common names people and exchanges use for documents that are not separate types here. Each maps
# to the type the content rules below give the same document.
DOC_TYPE_ALIASES: dict[str, DocType] = {
    "ABRIDGED_PROSPECTUS": DocType.EXCHANGE_FILING,
    "ANNOUNCEMENT": DocType.EXCHANGE_FILING,
    "PUBLIC_ANNOUNCEMENT": DocType.EXCHANGE_FILING,
    "ADDENDUM": DocType.DRHP,
}


def parse_doc_type(name: str) -> DocType:
    """A document type from its name or a common alias; ValueError when it is neither."""
    key = re.sub(r"[\s-]+", "_", name.strip()).upper()
    if key in DOC_TYPE_ALIASES:
        return DOC_TYPE_ALIASES[key]
    return DocType(key)


class Confidentiality(StrEnum):
    PUBLIC = "PUBLIC"
    INTERNAL = "INTERNAL"
    CONFIDENTIAL = "CONFIDENTIAL"
    RESTRICTED = "RESTRICTED"


SOURCE_OWNERS: frozenset[str] = frozenset(
    {
        "issuer",
        "exchange",
        "internal policy owner",
        "approved public provider",
        "lead manager",
    }
)


def default_confidentiality(doc_type: DocType) -> Confidentiality:
    """Default confidentiality by document type (policies CONFIDENTIAL; offers/snapshots PUBLIC)."""
    if doc_type in {
        DocType.POLICY_EXTRACT,
        DocType.EXPOSURE_SUMMARY,
        DocType.TEMPLATE,
        DocType.OTHER,
    }:
        return Confidentiality.CONFIDENTIAL
    return Confidentiality.PUBLIC


DEFAULT_TIERS: dict[DocType, int] = {
    DocType.RHP: 1,
    DocType.DRHP: 1,
    DocType.EXCHANGE_FILING: 2,
    DocType.PRICE_BAND_AD: 2,
    DocType.NSE_ISSUE_INFO: 2,
    DocType.EXCHANGE_ISSUE_INFO: 2,
    DocType.POST_ANCHOR: 2,
    DocType.POST_ANCHOR_PARAMETERS: 2,
    DocType.ANCHOR_ALLOCATION: 3,
    DocType.ANCHOR_LETTER: 3,
    DocType.POLICY_EXTRACT: 4,
    DocType.EXPOSURE_SUMMARY: 4,
    DocType.RATING_RATIONALE: 5,
    DocType.WEB_SNAPSHOT: 5,
    DocType.PUBLIC_SNAPSHOT: 5,
    DocType.TEMPLATE: 6,
    DocType.OTHER: 6,
}
_RULES: list[tuple[re.Pattern[str], DocType]] = [
    (re.compile(r"DRAFT\s+RED\s+HERRING\s+PROSPECTUS", re.I), DocType.DRHP),
    (re.compile(r"ABRIDGED\s+PROSPECTUS", re.I), DocType.EXCHANGE_FILING),
    (re.compile(r"RED\s+HERRING\s+PROSPECTUS", re.I), DocType.RHP),
    (
        re.compile(r"POST[-\s]+ANCHOR\s+(?:ISSUE\s+)?PARAMETERS", re.I),
        DocType.POST_ANCHOR_PARAMETERS,
    ),
    (
        re.compile(r"(?:EXCHANGE|NSE|BSE)\s+ISSUE\s+INFO(?:RMATION)?", re.I),
        DocType.EXCHANGE_ISSUE_INFO,
    ),
    (re.compile(r"ANCHOR\s+(?:INVESTOR\s+)?LETTER", re.I), DocType.ANCHOR_LETTER),
    (
        re.compile(r"ANCHOR\s+(?:INVESTOR\s+)?ALLOCATION", re.I),
        DocType.ANCHOR_ALLOCATION,
    ),
    (re.compile(r"PRICE\s+BAND", re.I), DocType.PRICE_BAND_AD),
    (re.compile(r"RATING\s+RATIONALE", re.I), DocType.RATING_RATIONALE),
    (re.compile(r"PUBLIC\s+SNAPSHOT", re.I), DocType.PUBLIC_SNAPSHOT),
    (re.compile(r"INVESTMENT\s+POLICY", re.I), DocType.POLICY_EXTRACT),
    (re.compile(r"\bEXPOSURE\b", re.I), DocType.EXPOSURE_SUMMARY),
]


class TamperedFileError(Exception):
    """The stored bytes no longer match the registered checksum (AC-IN-2)."""


class Classification(BaseModel):
    model_config = ConfigDict(frozen=True)

    doc_type: DocType
    tier: int
    evidence: str = ""


class DocumentRecord(BaseModel):
    model_config = ConfigDict(frozen=True)

    doc_id: str
    deal_id: str
    filename: str
    doc_type: DocType
    tier: int
    version: int
    owner: str
    confidentiality: Confidentiality
    licence_note: str
    sha256: str
    size_bytes: int
    registered_at: float
    page_count: int = 0
    document_date: str = ""

    @property
    def logical_doc_id(self) -> str:
        """Stable logical identifier across all versions of a deal's document type."""
        return hashlib.sha256(f"{self.deal_id}:logical:{self.doc_type.value}".encode()).hexdigest()[
            :16
        ]

    @property
    def source_owner(self) -> str:
        return self.owner if self.owner in SOURCE_OWNERS else ""


class MissingException(BaseModel):
    model_config = ConfigDict(frozen=True)

    code: str = "MISSING"
    deal_id: str
    doc_type: DocType


def classify_by_content(text: str, tiers: Mapping[DocType, int] = DEFAULT_TIERS) -> Classification:
    """Classify from the first page text: the title found earliest wins (rule order breaks a tie).

    A cover often names two documents ("view this Red Herring Prospectus and the Abridged
    Prospectus"); the title printed first is the document itself. A wrong guess stays
    correctable (Vault.correct_type).
    """
    best: tuple[int, int, DocType, str] | None = None
    for order, (pattern, doc_type) in enumerate(_RULES):
        match = pattern.search(text)
        if match and (best is None or (match.start(), order) < best[:2]):
            best = (match.start(), order, doc_type, match.group(0))
    if best is None:
        return Classification(doc_type=DocType.OTHER, tier=tiers[DocType.OTHER])
    return Classification(doc_type=best[2], tier=tiers[best[2]], evidence=best[3])


class Vault:
    def __init__(
        self,
        store: BlobStore,
        *,
        clock: Callable[[], float],
        max_bytes: int = MAX_BYTES_DEFAULT,
        tiers: Mapping[DocType, int] = DEFAULT_TIERS,
        mandatory: Sequence[DocType] = (DocType.RHP,),
        repository: VaultRepository | None = None,
    ) -> None:
        from app.vault.repository import MemoryRepository  # the module imports this one

        self._store, self._clock, self._max = store, clock, max_bytes
        self._tiers, self._mandatory = tiers, tuple(mandatory)
        self._repo: VaultRepository = repository or MemoryRepository()

    def register(
        self,
        data: bytes,
        filename: str,
        *,
        owner: str,
        licence_note: str,
        first_page_text: str = "",
        deal_id: str = "",
        confidentiality: Confidentiality = Confidentiality.CONFIDENTIAL,
        doc_type: DocType | None = None,
        page_count: int = 0,
        document_date: str = "",
        validate_owner: bool = False,
    ) -> tuple[DocumentRecord, bool]:
        """Register a file; returns (record, created). A repeat upload returns the first record."""
        if validate_owner and owner not in SOURCE_OWNERS:
            raise ValueError(f"owner {owner!r} must be one of {sorted(SOURCE_OWNERS)}")
        check_upload(data, filename, self._max)
        digest = sha256_hex(data)
        doc_id = hashlib.sha256(f"{deal_id}:{digest}".encode()).hexdigest()[:16]
        existing = self._repo.get(doc_id)
        if existing is not None:
            return existing, False
        self._store.put(data)
        found = classify_by_content(first_page_text, self._tiers)
        kind = doc_type or found.doc_type
        version = 1 + len(self._repo.find(deal_id, kind))
        record = DocumentRecord(
            doc_id=doc_id,
            deal_id=deal_id,
            filename=filename,
            doc_type=kind,
            tier=self._tiers[kind],
            version=version,
            owner=owner,
            confidentiality=confidentiality,
            licence_note=licence_note,
            sha256=digest,
            size_bytes=len(data),
            registered_at=self._clock(),
            page_count=page_count,
            document_date=document_date,
        )
        self._repo.save(record)
        self._repo.append_history(doc_id, ("registered", owner, digest))
        return record, True

    def get(self, doc_id: str) -> DocumentRecord:
        record = self._repo.get(doc_id)
        if record is None:
            raise KeyError(doc_id)
        return record

    def read(self, doc_id: str) -> bytes:
        """The stored bytes, verified against the registered checksum."""
        record = self.get(doc_id)
        data = self._store.get(record.sha256)
        if sha256_hex(data) != record.sha256:
            raise TamperedFileError(f"{record.filename}: checksum mismatch")
        return data

    def verify(self, doc_id: str, *, actor: str) -> bool:
        """Re-hash the stored blob; record `checksum_verified` or `checksum_failed`; never raise."""
        record = self.get(doc_id)  # KeyError for an unknown document
        try:
            ok = sha256_hex(self._store.get(record.sha256)) == record.sha256
            detail = record.sha256 if ok else "changed"
        except OSError:
            ok, detail = False, "missing"
        self._repo.append_history(
            doc_id, ("checksum_verified" if ok else "checksum_failed", actor, detail)
        )
        return ok

    def correct_type(self, doc_id: str, doc_type: DocType, *, actor: str) -> DocumentRecord:
        old = self.get(doc_id)
        new = old.model_copy(update={"doc_type": doc_type, "tier": self._tiers[doc_type]})
        self._repo.save(new)
        self._repo.append_history(doc_id, ("type_corrected", actor, f"{old.doc_type}->{doc_type}"))
        return new

    def history(self, doc_id: str) -> list[tuple[str, str, str]]:
        self.get(doc_id)  # KeyError for an unknown document, as before
        return self._repo.history(doc_id)

    def versions(self, deal_id: str, doc_type: DocType) -> list[DocumentRecord]:
        return sorted(self._repo.find(deal_id, doc_type), key=lambda r: r.version)

    def latest(self, deal_id: str, doc_type: DocType) -> DocumentRecord | None:
        found = self.versions(deal_id, doc_type)
        return found[-1] if found else None

    def missing(self, deal_id: str) -> list[MissingException]:
        """A MISSING exception per mandatory document type the deal lacks (FR-IN-06)."""
        return [
            MissingException(deal_id=deal_id, doc_type=t)
            for t in self._mandatory
            if self.latest(deal_id, t) is None
        ]
