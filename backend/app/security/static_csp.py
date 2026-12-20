"""Strict CSP for the static web pages.

The web build writes small inline boot scripts into every HTML page. The base policy
(`script-src 'self'`) blocks them, so the page never starts. Instead of allowing every
inline script, each HTML response lists the SHA-256 hash of exactly the inline scripts it
contains. Any other inline script stays blocked.

The build also writes each page's navigation data as `__next.<page>/__PAGE__.txt`, while the
browser asks for `__next.<page>.__PAGE__.txt`. The static mount maps the second name to the
first, so moving between pages works without a full reload.
"""

from __future__ import annotations

import base64
import hashlib
import os
import re
from pathlib import Path

from fastapi.staticfiles import StaticFiles
from starlette.responses import Response
from starlette.types import Scope

from app.security.headers import CSP_POLICY

PathLike = str | os.PathLike[str]

_INLINE_SCRIPT = re.compile(
    r"<script(?![^>]*\bsrc\s*=)[^>]*>(.*?)</script\s*>",
    re.IGNORECASE | re.DOTALL,
)
_cache: dict[str, tuple[float, str]] = {}
_SEGMENT_PREFIX = "__next."
_SEGMENT_SUFFIX = ".txt"


def segment_file_alias(path: str) -> str | None:
    """Map a dotted navigation-data name to the nested file the build wrote, if it is one."""
    folder, _, name = path.replace("\\", "/").rpartition("/")
    if not (name.startswith(_SEGMENT_PREFIX) and name.endswith(_SEGMENT_SUFFIX)):
        return None
    parts = name[len(_SEGMENT_PREFIX) : -len(_SEGMENT_SUFFIX)].split(".")
    if len(parts) < 2 or any(not part or part in {".", ".."} for part in parts):
        return None
    nested = _SEGMENT_PREFIX + "/".join(parts) + _SEGMENT_SUFFIX
    return f"{folder}/{nested}" if folder else nested


def inline_script_hashes(html_text: str) -> tuple[str, ...]:
    """Return the CSP hash source of each non-empty inline script, in page order."""
    hashes: list[str] = []
    for body in _INLINE_SCRIPT.findall(html_text):
        if not body:
            continue
        digest = hashlib.sha256(body.encode("utf-8")).digest()
        source = "'sha256-" + base64.b64encode(digest).decode("ascii") + "'"
        if source not in hashes:
            hashes.append(source)
    return tuple(hashes)


def csp_with_script_hashes(hashes: tuple[str, ...]) -> str:
    """Return the base policy with the given hashes added to script-src only."""
    if not hashes:
        return CSP_POLICY
    return CSP_POLICY.replace("script-src 'self';", "script-src 'self' " + " ".join(hashes) + ";")


def csp_for_file(path: Path) -> str:
    """Return the policy for one HTML file, cached until the file changes."""
    key = str(path)
    mtime = path.stat().st_mtime
    cached = _cache.get(key)
    if cached and cached[0] == mtime:
        return cached[1]
    policy = csp_with_script_hashes(inline_script_hashes(path.read_text(encoding="utf-8")))
    _cache[key] = (mtime, policy)
    return policy


class HashedStaticFiles(StaticFiles):
    """Static files whose HTML responses carry a CSP with their own inline script hashes."""

    async def get_response(self, path: str, scope: Scope) -> Response:
        alias = segment_file_alias(path)
        if alias is not None:
            full_path, stat = self.lookup_path(alias)
            if stat is not None and full_path:
                path = alias
        return await super().get_response(path, scope)

    def file_response(
        self,
        full_path: PathLike,
        stat_result: os.stat_result,
        scope: Scope,
        status_code: int = 200,
    ) -> Response:
        """Add the page's own policy to both a full reply and a 304 "not modified" reply.

        On a 304 the browser keeps the cached page but takes the new headers; without the
        hashes there, the page's own boot scripts are blocked and it never starts.
        """
        response = super().file_response(full_path, stat_result, scope, status_code)
        if str(full_path).lower().endswith(".html"):
            response.headers["Content-Security-Policy"] = csp_for_file(Path(full_path))
        return response
