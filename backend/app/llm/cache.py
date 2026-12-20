"""Verified-output cache and replay store (Spec 10.4 item 3, 10.6; AC-AI-4).

Only answers that passed the validators are stored. Entries expire after 7 days
(temperature-0 calls). In-memory here; the integration branch adds a database adapter
behind the same protocols.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Callable
from typing import Protocol

from app.llm.contracts import LLMRequest

CACHE_TTL_S = 7 * 24 * 3600


def request_hash(request: LLMRequest) -> str:
    """Hash of everything that decides the answer. Deal id is excluded on purpose."""
    payload = json.dumps(
        {
            "role": request.role.value,
            "key": request.prompt_key,
            "version": request.prompt_version,
            "system": request.system,
            "user": request.user,
            "temperature": request.temperature,
        },
        sort_keys=True,
        ensure_ascii=False,
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


class AnswerStore(Protocol):
    def get(self, key: str) -> str | None: ...
    def put(self, key: str, text: str) -> None: ...


class InMemoryVerifiedCache:
    def __init__(self, clock: Callable[[], float], ttl_s: float = CACHE_TTL_S) -> None:
        self._clock = clock
        self._ttl = ttl_s
        self._items: dict[str, tuple[float, str]] = {}

    def get(self, key: str) -> str | None:
        item = self._items.get(key)
        if item is None:
            return None
        stored_at, text = item
        if self._clock() - stored_at > self._ttl:
            del self._items[key]
            return None
        return text

    def put(self, key: str, text: str) -> None:
        self._items[key] = (self._clock(), text)

    def __len__(self) -> int:
        return len(self._items)


class InMemoryReplayStore:
    """Recorded responses for demos and tests (`replay` mode). No expiry."""

    def __init__(self, items: dict[str, str] | None = None) -> None:
        self._items = dict(items or {})

    def get(self, key: str) -> str | None:
        return self._items.get(key)

    def put(self, key: str, text: str) -> None:
        self._items[key] = text
