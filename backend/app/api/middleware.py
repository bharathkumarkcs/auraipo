"""HTTP middleware for X-Request-ID, DB readiness, and POST Idempotency-Key (Annex E.1)."""

from __future__ import annotations

import hashlib
import json
import re
import time
import uuid
from typing import Any

from fastapi import Request, Response
from fastapi.responses import JSONResponse
from sqlalchemy import select
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint

from app.api.envelope import make_envelope
from app.db import init_db
from app.errors import AppError
from app.models.base import new_uuid, utc_now
from app.models.jobs import IdempotencyRecord
from app.models.review import User
from app.observability.logging import set_log_context
from app.review.roles import create_guest_user, is_acting_user_header_allowed, is_open_desk_enabled
from app.security.auth import (
    SESSION_COOKIE_NAME,
    get_auth_secret,
    issue_session_token,
    verify_session_token,
)
from app.security.public_mode import enforce_public_mode_request
from app.security.ratelimit import RateLimiter

# A guest keeps its private workspace for 30 days in the same browser.
GUEST_SESSION_TTL_SECONDS = 30 * 24 * 3600
_SAFE_REQ_ID = re.compile(r"^[A-Za-z0-9._-]{1,64}$")
_SAFE_USER_ID = re.compile(r"^[A-Za-z0-9._-]{1,64}$")
_SAFE_IDEM_KEY = re.compile(r"^[A-Za-z0-9._:-]{1,128}$")
_PROBE_PATHS = {"/healthz", "/readyz", "/metrics", "/alerts"}
_PUBLIC_API_PATHS = {"/api/v1/auth/login", "/api/v1/auth/logout", "/api/v1/users"}


def _get_rate_limiter(request: Request) -> RateLimiter:
    max_req = int(request.app.state.config_registry.get("RATE_LIMIT_PER_MIN"))
    limiter: RateLimiter | None = getattr(request.app.state, "rate_limiter", None)
    configured_max = getattr(request.app.state, "rate_limiter_max", None)
    if limiter is None or configured_max != max_req:
        limiter = RateLimiter(max_requests=max_req, window_seconds=60)
        request.app.state.rate_limiter = limiter
        request.app.state.rate_limiter_max = max_req
    return limiter


def _extract_token(request: Request) -> str | None:
    auth_hdr = request.headers.get("Authorization", "")
    if auth_hdr.startswith("Bearer "):
        token = auth_hdr[7:].strip()
        return token or None
    cookie_tok = request.cookies.get(SESSION_COOKIE_NAME)
    return cookie_tok.strip() if cookie_tok else None


def _set_scope_acting_user(request: Request, user_id: str | None) -> None:
    headers = [(k, v) for k, v in request.scope.get("headers", []) if k.lower() != b"x-acting-user"]
    if user_id is not None:
        headers.append((b"x-acting-user", user_id.encode("utf-8")))
    request.scope["headers"] = headers


def _auth_error_response(exc: AppError, request_id: str) -> JSONResponse:
    resp = JSONResponse(
        status_code=exc.http_status,
        content=make_envelope(
            {"message": exc.message},
            status="ERROR",
            exceptions=[{"category": "SYSTEM", "code": exc.code, "ref": exc.ref}],
            run_id=request_id,
        ),
    )
    resp.headers["X-Request-ID"] = request_id
    return resp


def _resolve_request_auth(request: Request) -> str | None:
    """Resolve authenticated user id from Bearer/cookie session or allowed header."""
    path = request.url.path
    request.state.authenticated_user_id = None
    if path in _PROBE_PATHS or not path.startswith("/api/") or path == "/api/v1/auth/login":
        return None

    token = _extract_token(request)
    if token is not None:
        try:
            payload = verify_session_token(token, get_auth_secret(request.app.state))
            sub = str(payload["sub"])
            with request.app.state.session_factory() as db:
                user = db.get(User, sub)
                now = utc_now()
                if (
                    user is None
                    or not user.active
                    or (user.locked_until is not None and user.locked_until > now)
                ):
                    raise AppError("AUTH_INVALID", "Invalid session user", http_status=401)
            request.state.authenticated_user_id = sub
            _set_scope_acting_user(request, sub)
            return sub
        except AppError:
            if path in {"/api/v1/auth/logout", "/api/v1/users"}:
                return None
            if not is_open_desk_enabled():
                raise
            # Open desk: an expired or unknown session starts a fresh private workspace below.

    if path in _PUBLIC_API_PATHS:
        return None

    allow_header = is_acting_user_header_allowed(request)
    if allow_header:
        raw_user_id = request.headers.get("X-Acting-User")
        if raw_user_id and _SAFE_USER_ID.match(raw_user_id):
            request.state.authenticated_user_id = raw_user_id
            return raw_user_id
        return "_invalid" if raw_user_id else None

    if is_open_desk_enabled():
        return _start_guest_workspace(request)

    _set_scope_acting_user(request, None)
    raise AppError("AUTH_REQUIRED", "Authentication required", http_status=401)


def _start_guest_workspace(request: Request) -> str:
    """Create a new guest user (private workspace) and remember its session token for the reply."""
    guest = create_guest_user(request.app.state.session_factory)
    token, _expires = issue_session_token(
        guest, get_auth_secret(request.app.state), ttl_seconds=GUEST_SESSION_TTL_SECONDS
    )
    request.state.new_guest_token = token
    request.state.authenticated_user_id = guest.id
    _set_scope_acting_user(request, guest.id)
    return guest.id


def _attach_guest_cookie(request: Request, response: Response) -> None:
    token = getattr(request.state, "new_guest_token", None)
    if not token:
        return
    response.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=token,
        max_age=GUEST_SESSION_TTL_SECONDS,
        httponly=True,
        samesite="strict",
        secure=request.url.scheme == "https",
        path="/",
    )


class RequestContextAndIdempotencyMiddleware(BaseHTTPMiddleware):
    """Attach X-Request-ID, initialize DB lazily, and enforce POST Idempotency-Key."""

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        start_ns = time.monotonic_ns()
        raw_req_id = request.headers.get("X-Request-ID", "")
        request_id = raw_req_id if _SAFE_REQ_ID.match(raw_req_id) else str(uuid.uuid4())

        if not request.app.state.db_initialized and request.url.path not in _PROBE_PATHS:
            init_db(request.app.state.session_factory)
            request.app.state.db_initialized = True

        user_id: str | None = None
        ctx_token = set_log_context(request_id=request_id, user_id=None)
        status_code = 500
        try:
            try:
                user_id = _resolve_request_auth(request)
                enforce_public_mode_request(request)
            except AppError as auth_exc:
                status_code = auth_exc.http_status
                return _auth_error_response(auth_exc, request_id)

            if user_id is not None:
                ctx_token.reset()
                ctx_token = set_log_context(request_id=request_id, user_id=user_id)

            # The limit protects the API. Web pages and their static files do not count towards it.
            if request.url.path.startswith("/api/") and request.url.path not in _PROBE_PATHS:
                client_ip = request.client.host if request.client else "unknown"
                try:
                    _get_rate_limiter(request).check(client_ip, "api")
                except AppError as exc:
                    if exc.code == "RATE_LIMITED":
                        rate_resp = JSONResponse(
                            status_code=429,
                            content=make_envelope(
                                {"message": exc.message},
                                status="ERROR",
                                exceptions=[
                                    {
                                        "category": "SYSTEM",
                                        "code": "RATE_LIMITED",
                                        "ref": "",
                                    }
                                ],
                                run_id=request_id,
                            ),
                        )
                        rate_resp.headers["X-Request-ID"] = request_id
                        status_code = 429
                        return rate_resp
                    raise

            idem_key = request.headers.get("Idempotency-Key")
            if request.method == "POST" and idem_key is not None:
                if not _SAFE_IDEM_KEY.match(idem_key) or len(request.url.path) > 255:
                    bad_idem = JSONResponse(
                        status_code=422,
                        content=make_envelope(
                            {"message": "Invalid Idempotency-Key header"},
                            status="ERROR",
                            exceptions=[
                                {
                                    "category": "VALIDATION",
                                    "code": "VALIDATION_ERROR",
                                    "ref": "Idempotency-Key",
                                }
                            ],
                            run_id=request_id,
                        ),
                    )
                    bad_idem.headers["X-Request-ID"] = request_id
                    status_code = 422
                    return bad_idem
                response = await self._handle_idempotent_post(
                    request, call_next, request_id, idem_key
                )
            else:
                response = await call_next(request)
                response.headers["X-Request-ID"] = request_id
            _attach_guest_cookie(request, response)
            status_code = response.status_code
            return response
        finally:
            metrics = getattr(request.app.state, "metrics", None)
            if metrics is not None:
                duration_ms = (time.monotonic_ns() - start_ns) // 1_000_000
                metrics.record_http_request(
                    request.method, request.url.path, status_code, duration_ms
                )
            ctx_token.reset()

    async def _handle_idempotent_post(
        self,
        request: Request,
        call_next: RequestResponseEndpoint,
        request_id: str,
        idem_key: str,
    ) -> Response:
        body_bytes = await request.body()
        req_hash = hashlib.sha256(body_bytes).hexdigest()
        sf = request.app.state.session_factory
        path = request.url.path

        with sf() as session:
            existing = session.scalar(
                select(IdempotencyRecord).where(
                    IdempotencyRecord.method == "POST",
                    IdempotencyRecord.path == path,
                    IdempotencyRecord.idempotency_key == idem_key,
                )
            )
            if existing is not None:
                if existing.request_hash != req_hash:
                    resp = JSONResponse(
                        status_code=422,
                        content=make_envelope(
                            {"message": "Idempotency-Key reused with different request payload"},
                            status="ERROR",
                            exceptions=[
                                {
                                    "category": "VALIDATION",
                                    "code": "VALIDATION_ERROR",
                                    "ref": idem_key,
                                }
                            ],
                            run_id=request_id,
                        ),
                    )
                    resp.headers["X-Request-ID"] = request_id
                    return resp
                replayed = JSONResponse(
                    status_code=existing.status_code,
                    content=existing.response_json,
                )
                replayed.headers["X-Request-ID"] = request_id
                replayed.headers["X-Idempotency-Replayed"] = "true"
                return replayed

        response = await call_next(request)
        content_type = response.headers.get("content-type", "")
        if "application/json" in content_type and response.status_code < 500:
            chunks: list[bytes] = []
            async for chunk in response.body_iterator:  # type: ignore[attr-defined]
                chunks.append(chunk if isinstance(chunk, bytes) else chunk.encode("utf-8"))
            raw_resp = b"".join(chunks)
            try:
                parsed: dict[str, Any] = json.loads(raw_resp.decode("utf-8"))
                with sf() as session:
                    session.add(
                        IdempotencyRecord(
                            id=new_uuid(),
                            method="POST",
                            path=path,
                            idempotency_key=idem_key,
                            request_hash=req_hash,
                            status_code=response.status_code,
                            response_json=parsed,
                            created_at=utc_now(),
                        )
                    )
                    session.commit()
            except ValueError:
                pass
            new_headers = dict(response.headers)
            new_headers["X-Request-ID"] = request_id
            return Response(
                content=raw_resp,
                status_code=response.status_code,
                headers=new_headers,
                media_type=response.media_type,
            )

        response.headers["X-Request-ID"] = request_id
        return response
