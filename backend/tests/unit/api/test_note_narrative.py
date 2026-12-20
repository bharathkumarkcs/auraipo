"""Narrative note lines read from a stored offer document. SYNTHETIC pages only."""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any

import pytest
from app.api import note_narrative
from app.api.note_narrative import narrative_claims

SYN_PAGES = [
    "SECTION II\nOUR STRENGTHS\nLeading synthetic widget provider with proprietary methods\n"
    "Text of the strength follows here.\nOUR STRATEGIES\nMore text.",
]


class _FakePdf:
    def __init__(self, path: object) -> None:
        self.path = path

    def __enter__(self) -> _FakePdf:
        return self

    def __exit__(self, *exc: object) -> None:
        return None

    def all_text(self) -> list[str]:
        return list(SYN_PAGES)


class _FakeDb:
    def __init__(self, document: object | None) -> None:
        self._document = document

    def scalars(self, _statement: object) -> Any:
        return SimpleNamespace(first=lambda: self._document)


def test_returns_nothing_when_the_deal_has_no_offer_document() -> None:
    assert narrative_claims(_FakeDb(None), "deal-1") == {}  # type: ignore[arg-type]


def test_returns_nothing_when_the_stored_file_cannot_be_read(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def boom(_path: object) -> None:
        raise OSError("missing")

    monkeypatch.setattr(note_narrative, "PdfFile", boom)
    document = SimpleNamespace(sha256="0" * 64, filename="SYN.pdf")
    assert narrative_claims(_FakeDb(document), "deal-1") == {}  # type: ignore[arg-type]


def test_only_narrative_keys_are_returned(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(note_narrative, "PdfFile", _FakePdf)
    document = SimpleNamespace(sha256="0" * 64, filename="SYN.pdf")
    claims = narrative_claims(_FakeDb(document), "deal-1")  # type: ignore[arg-type]
    assert set(claims) <= set(note_narrative.NARRATIVE_KEYS)
    assert all(c.file_name == "SYN.pdf" for c in claims.values())
