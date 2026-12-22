"""A session-signing secret that survives a server restart.

Without AUTH_SECRET_KEY or SECRET_MASTER_KEY the server used a fresh random secret on every start,
so every browser session (and with it the open-desk guest workspace and its deals) was lost on a
restart. The secret is now created once and kept in the data folder, readable by the owner only.
The environment variables still win when set.
"""

from __future__ import annotations

import logging
import os
import secrets
from pathlib import Path

from app.config import get_data_root

_FILE_NAME = ".session_secret"
_BYTES = 32
log = logging.getLogger(__name__)


def secret_path() -> Path:
    return get_data_root() / "db" / _FILE_NAME


def load_or_create_auth_secret(path: Path | None = None) -> bytes:
    target = path or secret_path()
    try:
        existing = target.read_bytes()
        if len(existing) >= _BYTES:
            return existing[:_BYTES]
    except FileNotFoundError:
        pass
    except OSError as exc:
        log.warning("Session secret unreadable (%s); using a temporary one", type(exc).__name__)
        return secrets.token_bytes(_BYTES)
    fresh = secrets.token_bytes(_BYTES)
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        fd = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "wb") as handle:
            handle.write(fresh)
    except FileExistsError:
        # Another process created it first: use that one so both agree.
        return target.read_bytes()[:_BYTES]
    except OSError as exc:
        log.warning("Session secret not saved (%s); sessions end on restart", type(exc).__name__)
    return fresh
