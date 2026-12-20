"""PageSource over a vault document: page image, page size and table rows from the stored PDF.

The blob is checksum-verified once per process and document (the set lives on `app.state`), then
read straight from the write-once blob store. Nothing here writes to the vault.
"""

from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI

from app.errors import AppError
from app.reading.pdf import PdfFile
from app.reading.plumber_words import PlumberWords
from app.reading.table_reader import read_tables
from app.reading.types import Row
from app.vault.registry import TamperedFileError
from app.vault.service import blob_root, build_vault
from app.vault.store import BlobStore


class VaultPageSource:
    def __init__(self, path: Path, page_count: int) -> None:
        self._path = path
        self.page_count = page_count

    def page_png(self, doc_id: str, page_index: int, dpi: int) -> bytes:
        with PdfFile(self._path) as pdf:
            return pdf.render_png(page_index, dpi)

    def page_size(self, doc_id: str, page_index: int) -> tuple[float, float]:
        with PdfFile(self._path) as pdf:
            return pdf.page_size(page_index)

    def rows(self, doc_id: str, page_index: int) -> list[Row]:
        with PlumberWords(self._path) as reader:
            width, height = reader.page_size(page_index)
            tables = read_tables(
                reader.words(page_index),
                page_index=page_index,
                page_width=width,
                page_height=height,
            )
        return [row for table in tables for row in table.rows if row.pdf_page_index == page_index]


def vault_page_source(app: FastAPI, doc_id: str) -> VaultPageSource:
    vault = build_vault(app.state.session_factory)
    try:
        record = vault.get(doc_id)
    except KeyError:
        raise AppError("NOT_FOUND", "Document not found") from None
    verified: set[str] = app.state.__dict__.setdefault("verified_blobs", set())
    if record.sha256 not in verified:
        try:
            vault.read(doc_id)
        except TamperedFileError:
            raise AppError("STATE_INVALID", "Stored file failed its checksum") from None
        verified.add(record.sha256)
    return VaultPageSource(BlobStore(blob_root()).path_for(record.sha256), record.page_count)
