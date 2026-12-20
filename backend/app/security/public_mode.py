"""Server-side PUBLIC_MODE controls (Spec FR-PUB-01 to FR-PUB-10)."""

from __future__ import annotations

import datetime as dt
import hashlib
import os
import re
import threading
from decimal import Decimal
from pathlib import Path
from typing import Any

from fastapi import Request

from app.errors import AppError

PUBLIC_NOTICE = "Decision support only. Not investment advice."
LEGAL_PLACEHOLDER = "TO BE WRITTEN BY LEGAL"

_WRITE_METHODS = frozenset({"POST", "PUT", "PATCH", "DELETE"})
_AUTH_WRITE_PATHS = frozenset({"/api/v1/auth/login", "/api/v1/auth/logout"})
_REPLAY_PATH_RE = re.compile(r"^/api/v1/deals/[A-Za-z0-9._-]+/replay$")
_UPLOAD_PATH_RE = re.compile(r"^/api/v1/deals/[A-Za-z0-9._-]+/documents$")


def _bool_env(name: str, default: bool) -> bool:
    raw = os.getenv(name, "").strip().lower()
    if raw in {"true", "1", "yes", "on"}:
        return True
    if raw in {"false", "0", "no", "off"}:
        return False
    return default


def is_public_mode(request: Request) -> bool:
    """Return True when PUBLIC_MODE is enabled via ConfigRegistry or env."""
    registry = getattr(request.app.state, "config_registry", None)
    if registry is not None:
        return bool(registry.get("PUBLIC_MODE"))
    return _bool_env("PUBLIC_MODE", False)


def _registry_or_env_int(request: Request, key: str, default: int) -> int:
    registry = getattr(request.app.state, "config_registry", None)
    if registry is not None:
        return int(registry.get(key))
    raw = os.getenv(key, "").strip()
    return int(raw) if raw else default


def _registry_or_env_bool(request: Request, key: str, default: bool) -> bool:
    registry = getattr(request.app.state, "config_registry", None)
    if registry is not None:
        return bool(registry.get(key))
    return _bool_env(key, default)


def _configured_upload_codes() -> set[str]:
    raw = os.getenv("PUBLIC_UPLOAD_CODES", "").strip()
    return {part.strip() for part in raw.split(",") if part.strip()}


class DailyUploadQuotaTracker:
    """Thread-safe daily per-IP upload counter (FR-PUB-02)."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._counts: dict[tuple[str, str], int] = {}

    def consume(self, client_ip: str, *, limit: int, today: dt.date | None = None) -> int:
        day_key = (today or dt.datetime.now(dt.UTC).date()).isoformat()
        bucket = (client_ip or "unknown", day_key)
        with self._lock:
            current = self._counts.get(bucket, 0)
            if current >= limit:
                raise AppError(
                    "RATE_LIMITED",
                    f"Daily upload cap of {limit} reached for client",
                    http_status=429,
                )
            self._counts[bucket] = current + 1
            return current + 1


class PublicSpendTracker:
    """Tracks cloud AI spend using Decimal only against daily budget caps (FR-PUB-03)."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._daily_usd: dict[str, Decimal] = {}

    def record_spend(
        self,
        amount_usd: Decimal,
        *,
        daily_budget_usd: Decimal,
        today: dt.date | None = None,
    ) -> dict[str, Any]:
        if amount_usd < Decimal("0"):
            raise AppError("VALIDATION_ERROR", "Spend amount must be non-negative")
        day_key = (today or dt.datetime.now(dt.UTC).date()).isoformat()
        with self._lock:
            current = self._daily_usd.get(day_key, Decimal("0")) + amount_usd
            self._daily_usd[day_key] = current
            warn_threshold = daily_budget_usd * Decimal("0.80")
            warning_80 = daily_budget_usd > Decimal("0") and current >= warn_threshold
            exceeded = current >= daily_budget_usd
            return {
                "date": day_key,
                "spent_usd": str(current),
                "budget_usd": str(daily_budget_usd),
                "warning_80pct": warning_80,
                "exceeded": exceeded,
                "fallback_mode": "local" if exceeded else "cloud",
            }


def enforce_public_mode_request(request: Request) -> None:
    """Enforce read-only / gated write access when PUBLIC_MODE=true."""
    method = request.method.upper()
    if method not in _WRITE_METHODS:
        return
    if not is_public_mode(request):
        return

    path = request.url.path
    if path in _AUTH_WRITE_PATHS or _REPLAY_PATH_RE.match(path):
        return

    if method == "POST" and _UPLOAD_PATH_RE.match(path):
        requires_code = _registry_or_env_bool(request, "UPLOAD_REQUIRES_CODE", True)
        if requires_code:
            provided = request.headers.get("X-Upload-Code", "").strip()
            valid_codes = _configured_upload_codes()
            authenticated = bool(getattr(request.state, "authenticated_user_id", None))
            if not authenticated and (not provided or provided not in valid_codes):
                raise AppError(
                    "UPLOAD_CODE_REQUIRED",
                    "Public uploads require a valid X-Upload-Code header or signed account",
                    http_status=403,
                )
        tracker: DailyUploadQuotaTracker | None = getattr(
            request.app.state, "public_upload_tracker", None
        )
        if tracker is None:
            tracker = DailyUploadQuotaTracker()
            request.app.state.public_upload_tracker = tracker
        daily_limit = _registry_or_env_int(request, "UPLOADS_PER_IP_PER_DAY", 20)
        client_ip = request.client.host if request.client else "unknown"
        tracker.consume(client_ip, limit=daily_limit)
        return

    raise AppError(
        "PUBLIC_MODE_READ_ONLY",
        "Write operation is disabled while PUBLIC_MODE is enabled",
        http_status=403,
    )


def purge_expired_public_artifacts(
    upload_staging_dir: Path,
    *,
    retention_days: int = 7,
    now: dt.datetime | None = None,
) -> dict[str, Any]:
    """Delete expired public upload staging files older than retention_days (FR-PUB-05)."""
    ref_now = now or dt.datetime.now(dt.UTC)
    cutoff = ref_now - dt.timedelta(days=retention_days)
    deleted: list[str] = []
    if upload_staging_dir.is_dir():
        for entry in sorted(upload_staging_dir.iterdir()):
            if not entry.is_file():
                continue
            mtime = dt.datetime.fromtimestamp(entry.stat().st_mtime, tz=dt.UTC)
            if mtime < cutoff:
                digest = hashlib.sha256(entry.name.encode("utf-8")).hexdigest()[:12]
                entry.unlink()
                deleted.append(digest)
    return {
        "retention_days": retention_days,
        "deleted_count": len(deleted),
        "deleted_digests": deleted,
        "notice": PUBLIC_NOTICE,
    }
