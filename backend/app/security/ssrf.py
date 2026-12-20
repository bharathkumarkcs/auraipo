"""SSRF protection guard for any allow-listed outbound fetch (Spec FR-IN-09, 11.8)."""

from __future__ import annotations

import ipaddress
import socket
import urllib.request
from collections.abc import Iterable
from typing import Any
from urllib.parse import urljoin, urlparse

from app.errors import AppError

_BLOCKED_HOSTS = {"localhost", "localhost.localdomain", "ip6-localhost"}


def _is_blocked_ip(ip_str: str) -> bool:
    addr = ipaddress.ip_address(ip_str)
    return (
        addr.is_private
        or addr.is_loopback
        or addr.is_link_local
        or addr.is_multicast
        or addr.is_reserved
        or addr.is_unspecified
    )


def validate_fetch_url(
    url: str,
    *,
    allowlist: Iterable[str] = (),
    resolve_dns: bool = True,
) -> str:
    """Validate URL is HTTPS, explicitly allowlisted, and non-internal."""
    parsed = urlparse(url.strip())
    if parsed.scheme.lower() != "https":
        raise AppError("VALIDATION_ERROR", f"Only https:// URLs are permitted, got {parsed.scheme}")
    host = (parsed.hostname or "").strip().lower()
    if not host or host in _BLOCKED_HOSTS or host.endswith((".local", ".internal")):
        raise AppError("VALIDATION_ERROR", f"Blocked host in URL: {host!r}")

    allowed = {h.strip().lower() for h in allowlist if h.strip()}
    if host not in allowed:
        raise AppError("VALIDATION_ERROR", f"Host {host!r} is not in SSRF allowlist")

    try:
        if _is_blocked_ip(host):
            raise AppError("VALIDATION_ERROR", f"Blocked IP host: {host!r}")
    except ValueError:
        # Hostname is not a literal IP; optionally check DNS resolution
        if resolve_dns:
            try:
                infos = socket.getaddrinfo(host, None)
            except OSError as exc:
                raise AppError("VALIDATION_ERROR", f"DNS lookup failed for {host!r}") from exc
            for info in infos:
                ip_candidate = str(info[4][0])
                if _is_blocked_ip(ip_candidate):
                    raise AppError(
                        "VALIDATION_ERROR",
                        f"Host {host!r} resolves to blocked IP {ip_candidate}",
                    ) from None
    return url.strip()


def validate_redirect_target(
    current_url: str,
    location: str,
    *,
    allowlist: Iterable[str] = (),
    resolve_dns: bool = True,
) -> str:
    """Resolve a redirect Location header against current_url and validate against SSRF rules."""
    resolved = urljoin(current_url, location.strip())
    return validate_fetch_url(resolved, allowlist=allowlist, resolve_dns=resolve_dns)


def build_ssrf_safe_opener(
    *,
    allowlist: Iterable[str] = (),
    resolve_dns: bool = True,
    max_redirects: int = 3,
) -> urllib.request.OpenerDirector:
    """Build a urllib opener whose redirect handler enforces SSRF rules on every hop."""
    allowed_tuple = tuple(allowlist)

    class _SafeRedirectHandler(urllib.request.HTTPRedirectHandler):
        def __init__(self) -> None:
            self._hops = 0

        def redirect_request(
            self,
            req: urllib.request.Request,
            fp: Any,
            code: int,
            msg: str,
            headers: Any,
            newurl: str,
        ) -> urllib.request.Request | None:
            self._hops += 1
            if self._hops > max_redirects:
                raise AppError("VALIDATION_ERROR", "Too many redirects blocked by SSRF guard")
            validate_redirect_target(
                req.full_url,
                newurl,
                allowlist=allowed_tuple,
                resolve_dns=resolve_dns,
            )
            return super().redirect_request(req, fp, code, msg, headers, newurl)

    return urllib.request.build_opener(_SafeRedirectHandler())
