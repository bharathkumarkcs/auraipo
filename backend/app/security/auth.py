"""Local password authentication, signed session tokens, and Authenticator interface."""

from __future__ import annotations

import base64
import datetime as dt
import hashlib
import hmac
import json
import os
import secrets
from abc import ABC, abstractmethod
from typing import Any

from sqlalchemy.orm import Session, sessionmaker

from app.errors import AppError
from app.models.base import new_uuid, utc_now
from app.models.review import User
from app.review.audit_chain import append_audit_event
from app.security.ratelimit import RateLimiter

SESSION_COOKIE_NAME = "aura_session"
SESSION_TTL_SECONDS = 3600
MAX_FAILED_LOGIN_ATTEMPTS = 5
LOCKOUT_DURATION = dt.timedelta(minutes=15)

_SCRYPT_N = 16384
_SCRYPT_R = 8
_SCRYPT_P = 1
_SCRYPT_DKLEN = 32


def _b64u_encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _b64u_decode(text: str) -> bytes:
    pad = "=" * (-len(text) % 4)
    return base64.urlsafe_b64decode(text + pad)


def hash_password(password: str, *, salt: bytes | None = None) -> str:
    """Hash a password with standard-library hashlib.scrypt and a 16-byte salt."""
    if not password:
        raise ValueError("Password must not be empty")
    raw_salt = salt if salt is not None else os.urandom(16)
    digest = hashlib.scrypt(
        password.encode("utf-8"),
        salt=raw_salt,
        n=_SCRYPT_N,
        r=_SCRYPT_R,
        p=_SCRYPT_P,
        dklen=_SCRYPT_DKLEN,
    )
    return (
        f"scrypt${_SCRYPT_N}${_SCRYPT_R}${_SCRYPT_P}"
        f"${_b64u_encode(raw_salt)}${_b64u_encode(digest)}"
    )


def verify_password(password: str, stored_hash: str | None) -> bool:
    """Verify a password against a stored scrypt hash using constant-time comparison."""
    if not password or not stored_hash:
        return False
    parts = stored_hash.split("$")
    if len(parts) != 6 or parts[0] != "scrypt":
        return False
    try:
        n = int(parts[1])
        r = int(parts[2])
        p = int(parts[3])
        salt = _b64u_decode(parts[4])
        expected = _b64u_decode(parts[5])
    except (ValueError, TypeError):
        return False
    derived = hashlib.scrypt(
        password.encode("utf-8"),
        salt=salt,
        n=n,
        r=r,
        p=p,
        dklen=len(expected),
    )
    return hmac.compare_digest(derived, expected)


def get_auth_secret(app_state: Any | None = None) -> bytes:
    """Resolve HMAC signing secret from env, app state, or ephemeral fallback."""
    for env_key in ("AUTH_SECRET_KEY", "SECRET_MASTER_KEY"):
        val = os.getenv(env_key, "").strip()
        if val:
            return hashlib.sha256(val.encode("utf-8")).digest()
    if app_state is not None:
        existing = getattr(app_state, "auth_secret", None)
        if isinstance(existing, (bytes, bytearray)) and len(existing) >= 32:
            return bytes(existing)
        generated = secrets.token_bytes(32)
        app_state.auth_secret = generated
        return generated
    return secrets.token_bytes(32)


def issue_session_token(
    user: User,
    secret: bytes,
    *,
    ttl_seconds: int = SESSION_TTL_SECONDS,
) -> tuple[str, dt.datetime]:
    """Issue a short-lived HMAC-SHA-256 signed session token and its expiry timestamp."""
    now = utc_now()
    expires_at = now + dt.timedelta(seconds=ttl_seconds)
    payload = {
        "sub": user.id,
        "iat": int(now.timestamp()),
        "exp": int(expires_at.timestamp()),
        "jti": new_uuid(),
    }
    payload_b64 = _b64u_encode(
        json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8")
    )
    sig = hmac.new(secret, payload_b64.encode("ascii"), hashlib.sha256).digest()
    return f"{payload_b64}.{_b64u_encode(sig)}", expires_at


def verify_session_token(token: str, secret: bytes) -> dict[str, Any]:
    """Verify HMAC-SHA-256 signature and expiry of a session token."""
    parts = token.strip().split(".")
    if len(parts) != 2 or not parts[0] or not parts[1]:
        raise AppError("AUTH_INVALID", "Invalid session token", http_status=401)
    payload_b64, sig_b64 = parts
    try:
        provided_sig = _b64u_decode(sig_b64)
    except (ValueError, TypeError) as exc:
        raise AppError("AUTH_INVALID", "Invalid session token", http_status=401) from exc
    expected_sig = hmac.new(secret, payload_b64.encode("ascii"), hashlib.sha256).digest()
    if not hmac.compare_digest(provided_sig, expected_sig):
        raise AppError("AUTH_INVALID", "Invalid session token", http_status=401)
    try:
        payload = json.loads(_b64u_decode(payload_b64).decode("utf-8"))
    except (ValueError, UnicodeDecodeError) as exc:
        raise AppError("AUTH_INVALID", "Invalid session token", http_status=401) from exc
    if not isinstance(payload, dict) or not isinstance(payload.get("sub"), str):
        raise AppError("AUTH_INVALID", "Invalid session token", http_status=401)
    exp = payload.get("exp")
    now_ts = int(dt.datetime.now(dt.UTC).timestamp())
    if not isinstance(exp, int) or exp < now_ts:
        raise AppError("AUTH_EXPIRED", "Session token expired", http_status=401)
    return payload


class Authenticator(ABC):
    """Pluggable authentication interface (SSO providers can implement this later)."""

    @abstractmethod
    def authenticate(
        self,
        session_factory: sessionmaker[Session],
        user_id: str,
        secret: str,
        *,
        client_ip: str = "unknown",
    ) -> User:
        """Verify credentials and return an active human User, or raise AppError."""


class LocalPasswordAuthenticator(Authenticator):
    """Local scrypt password authenticator with lockout, rate limiting, and audit trail."""

    def __init__(self, rate_limiter: RateLimiter | None = None) -> None:
        self._limiter = rate_limiter or RateLimiter(max_requests=10, window_seconds=60)

    def authenticate(
        self,
        session_factory: sessionmaker[Session],
        user_id: str,
        secret: str,
        *,
        client_ip: str = "unknown",
    ) -> User:
        self._limiter.check(client_ip, "auth_login")
        now = utc_now()
        audit_action: str | None = None
        audit_reason = ""
        outcome_error: AppError | None = None
        authenticated_user: User | None = None

        with session_factory() as db:
            user = db.get(User, user_id)
            if user is None or not user.active:
                audit_action = "LOGIN_FAILED"
                audit_reason = "Unknown or inactive user"
                outcome_error = AppError("AUTH_FAILED", "Invalid credentials", http_status=401)
            elif "AI" in {str(r).upper() for r in user.role_set}:
                audit_action = "LOGIN_REFUSED_AI"
                audit_reason = "AI actor cannot log in"
                outcome_error = AppError(
                    "AI_ACTOR_FORBIDDEN",
                    "AI actor account cannot log in",
                    http_status=403,
                )
            elif user.locked_until is not None and user.locked_until > now:
                audit_action = "LOGIN_LOCKED_REJECTED"
                audit_reason = "Account locked after repeated failed logins"
                outcome_error = AppError(
                    "ACCOUNT_LOCKED",
                    "Account is temporarily locked due to repeated failed logins",
                    http_status=423,
                )
            elif not verify_password(secret, user.password_hash):
                user.failed_login_attempts += 1
                if user.failed_login_attempts >= MAX_FAILED_LOGIN_ATTEMPTS:
                    user.locked_until = now + LOCKOUT_DURATION
                    audit_action = "ACCOUNT_LOCKED"
                    audit_reason = "Account locked after repeated failed logins"
                else:
                    audit_action = "LOGIN_FAILED"
                    audit_reason = "Invalid credentials"
                db.commit()
                outcome_error = AppError("AUTH_FAILED", "Invalid credentials", http_status=401)
            else:
                user.failed_login_attempts = 0
                user.locked_until = None
                db.commit()
                db.refresh(user)
                authenticated_user = user
                audit_action = "LOGIN_SUCCEEDED"
                audit_reason = "Local password authentication succeeded"

        if audit_action is not None:
            append_audit_event(
                session_factory,
                deal_id="auth",
                actor_id=user_id,
                actor_kind="USER",
                action=audit_action,
                ref_type="user",
                ref_id=user_id,
                reason=audit_reason,
            )

        if outcome_error is not None:
            raise outcome_error
        assert authenticated_user is not None
        return authenticated_user
