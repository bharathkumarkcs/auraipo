"""Authentication HTTP routes (login, logout, current session user)."""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends, Request, Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from app.api.envelope import make_envelope
from app.db import get_db
from app.errors import AppError
from app.models.review import User
from app.review.audit_chain import append_audit_event
from app.review.roles import user_to_dict
from app.security.auth import (
    SESSION_COOKIE_NAME,
    SESSION_TTL_SECONDS,
    LocalPasswordAuthenticator,
    get_auth_secret,
    issue_session_token,
)
from app.security.ratelimit import RateLimiter

router = APIRouter(prefix="/api/v1/auth", tags=["auth"])


class LoginBody(BaseModel):
    model_config = ConfigDict(extra="forbid")

    user_id: str = Field(min_length=1, max_length=64, pattern=r"^[A-Za-z0-9._-]+$")
    password: str = Field(min_length=1, max_length=256)


def _get_authenticator(request: Request) -> LocalPasswordAuthenticator:
    limiter: RateLimiter | None = getattr(request.app.state, "login_rate_limiter", None)
    if limiter is None:
        limiter = RateLimiter(max_requests=10, window_seconds=60)
        request.app.state.login_rate_limiter = limiter
    return LocalPasswordAuthenticator(rate_limiter=limiter)


@router.post("/login")
def login(
    request: Request,
    response: Response,
    body: LoginBody,
) -> dict[str, Any]:
    """Authenticate a human user and set an HttpOnly SameSite=Strict session cookie."""
    client_ip = request.client.host if request.client else "unknown"
    auth = _get_authenticator(request)
    sf = request.app.state.session_factory
    user = auth.authenticate(sf, body.user_id, body.password, client_ip=client_ip)
    token, expires_at = issue_session_token(
        user,
        get_auth_secret(request.app.state),
        ttl_seconds=SESSION_TTL_SECONDS,
    )
    response.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=token,
        max_age=SESSION_TTL_SECONDS,
        httponly=True,
        samesite="strict",
        secure=request.url.scheme == "https",
        path="/",
    )
    return make_envelope(
        {
            "user": user_to_dict(user),
            "expires_at": expires_at.isoformat().replace("+00:00", "Z"),
        }
    )


@router.post("/logout")
def logout(request: Request, response: Response) -> dict[str, Any]:
    """Clear the session cookie and record an audit event if a session was active."""
    actor_id = getattr(request.state, "authenticated_user_id", None)
    if isinstance(actor_id, str) and actor_id:
        append_audit_event(
            request.app.state.session_factory,
            deal_id="auth",
            actor_id=actor_id,
            actor_kind="USER",
            action="LOGOUT_SUCCEEDED",
            ref_type="user",
            ref_id=actor_id,
            reason="User logged out",
        )
    response.delete_cookie(
        key=SESSION_COOKIE_NAME,
        path="/",
        httponly=True,
        samesite="strict",
    )
    return make_envelope({"logged_out": True})


@router.get("/me")
def current_user(
    request: Request,
    db: Annotated[Session, Depends(get_db)],
) -> dict[str, Any]:
    """Return the currently authenticated user profile."""
    actor_id = getattr(request.state, "authenticated_user_id", None)
    if not isinstance(actor_id, str) or not actor_id:
        raise AppError("AUTH_REQUIRED", "Authentication required", http_status=401)
    user = db.get(User, actor_id)
    if user is None or not user.active:
        raise AppError("AUTH_REQUIRED", "Authentication required", http_status=401)
    return make_envelope({"user": user_to_dict(user)})
