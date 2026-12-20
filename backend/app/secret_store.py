"""Encrypted-at-rest secret store for provider API keys (Spec 11.8, 17.2)."""

from __future__ import annotations

import base64
import hashlib
import os
import re
from typing import Any

from cryptography.fernet import Fernet, InvalidToken
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.errors import AppError
from app.models.admin import SecretEntry
from app.models.base import utc_now

_PROVIDER_RE = re.compile(r"^[a-z0-9_-]{1,64}$")


def _fernet_from_env() -> Fernet:
    master = os.getenv("SECRET_MASTER_KEY", "").strip()
    if not master:
        raise AppError("INTERNAL", "SECRET_MASTER_KEY environment variable is not set")
    digest = hashlib.sha256(master.encode("utf-8")).digest()
    return Fernet(base64.urlsafe_b64encode(digest))


def _validate_provider(provider: str) -> str:
    norm_provider = provider.strip().lower()
    if not _PROVIDER_RE.match(norm_provider):
        raise AppError("VALIDATION_ERROR", f"Invalid provider name: {provider!r}")
    return norm_provider


class SecretStore:
    """Write-only API secret store encrypted with SECRET_MASTER_KEY."""

    def __init__(self, session_factory: sessionmaker[Session]) -> None:
        self._sf = session_factory

    def set_key(self, provider: str, api_key: str, *, updated_by: str) -> dict[str, Any]:
        norm_provider = _validate_provider(provider)
        if not api_key or not api_key.strip():
            raise AppError("VALIDATION_ERROR", "Secret key value must not be empty")

        fernet = _fernet_from_env()
        ciphertext = fernet.encrypt(api_key.encode("utf-8")).decode("ascii")
        fingerprint = hashlib.sha256(api_key.encode("utf-8")).hexdigest()[:12]
        now = utc_now()

        with self._sf() as session:
            row = session.get(SecretEntry, norm_provider)
            if row is None:
                row = SecretEntry(
                    provider=norm_provider,
                    ciphertext=ciphertext,
                    key_fingerprint=fingerprint,
                    version=1,
                    updated_by=updated_by,
                    updated_at=now,
                    created_at=now,
                )
                session.add(row)
            else:
                row.ciphertext = ciphertext
                row.key_fingerprint = fingerprint
                row.version += 1
                row.updated_by = updated_by
                row.updated_at = now
            session.commit()
            return self._meta(row)

    def get_decrypted(self, provider: str) -> str:
        """Internal use only (never exposed by any API route)."""
        norm_provider = _validate_provider(provider)
        fernet = _fernet_from_env()
        with self._sf() as session:
            row = session.get(SecretEntry, norm_provider)
            if row is None:
                raise AppError("NOT_FOUND", f"No key configured for provider: {norm_provider}")
            try:
                return fernet.decrypt(row.ciphertext.encode("ascii")).decode("utf-8")
            except InvalidToken as exc:
                raise AppError(
                    "INTERNAL",
                    f"Failed to decrypt secret for provider: {norm_provider}",
                ) from exc

    def list_keys(self) -> list[dict[str, Any]]:
        with self._sf() as session:
            rows = session.scalars(select(SecretEntry).order_by(SecretEntry.provider.asc())).all()
            return [self._meta(r) for r in rows]

    def test_key(self, provider: str) -> dict[str, Any]:
        norm_provider = _validate_provider(provider)
        plaintext = self.get_decrypted(norm_provider)
        return {
            "provider": norm_provider,
            "ok": bool(plaintext.strip()),
            "mode": "LOCAL_DECRYPT_OK",
        }

    def delete_key(self, provider: str) -> bool:
        norm_provider = _validate_provider(provider)
        with self._sf() as session:
            row = session.get(SecretEntry, norm_provider)
            if row is None:
                return False
            session.delete(row)
            session.commit()
            return True

    @staticmethod
    def _meta(row: SecretEntry) -> dict[str, Any]:
        return {
            "provider": row.provider,
            "configured": True,
            "version": row.version,
            "fingerprint": row.key_fingerprint,
            "updated_by": row.updated_by,
            "updated_at": row.updated_at.isoformat().replace("+00:00", "Z"),
        }
