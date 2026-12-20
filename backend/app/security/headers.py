"""HTTP security headers middleware and XSS output escaping (Spec 11.8, Annex I.6)."""

from __future__ import annotations

import html

from fastapi import Request, Response
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint

CSP_POLICY = (
    "default-src 'self'; "
    "script-src 'self'; "
    "style-src 'self'; "
    "img-src 'self' data:; "
    "font-src 'self'; "
    "object-src 'none'; "
    "frame-ancestors 'none'"
)


def escape_html(text: str) -> str:
    """Escape untrusted document/user text before HTML rendering."""
    return html.escape(text, quote=True)


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    """Attach standard security headers to every HTTP response."""

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        response = await call_next(request)
        # A static HTML page may already carry the base policy plus its own inline script hashes.
        if "content-security-policy" not in response.headers:
            response.headers["Content-Security-Policy"] = CSP_POLICY
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
        return response
