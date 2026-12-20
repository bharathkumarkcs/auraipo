"""Vault construction for the HTTP layer: blobs under the artifact dir, rows in the database."""

from __future__ import annotations

import os
import time
from pathlib import Path

from sqlalchemy.orm import Session, sessionmaker

from app.config import get_artifact_dir
from app.vault.registry import Vault
from app.vault.sql_repository import SqlAlchemyRepository
from app.vault.store import BlobStore

DEFAULT_MAX_UPLOAD_MB = 100
MAX_PDF_PAGES = 2000


def max_upload_bytes() -> int:
    """Upload limit in bytes: AURA_MAX_UPLOAD_MB (1 to 1000), else 100 MB."""
    raw = os.getenv("AURA_MAX_UPLOAD_MB", "")
    megabytes = int(raw) if raw.isdigit() and 1 <= int(raw) <= 1000 else DEFAULT_MAX_UPLOAD_MB
    return megabytes * 1024 * 1024


def blob_root() -> Path:
    return get_artifact_dir() / "vault"


def build_vault(session_factory: sessionmaker[Session]) -> Vault:
    return Vault(
        BlobStore(blob_root()),
        clock=time.time,
        max_bytes=max_upload_bytes(),
        repository=SqlAlchemyRepository(session_factory),
    )
