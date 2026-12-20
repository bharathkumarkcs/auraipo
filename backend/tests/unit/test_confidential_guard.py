"""The confidential guard blocks private folders, new office files and organiser markers."""

from __future__ import annotations

import importlib.util
from pathlib import Path

SPEC = importlib.util.spec_from_file_location(
    "confidential_guard",
    Path(__file__).resolve().parents[3] / "tools" / "confidential_guard.py",
)
assert SPEC and SPEC.loader
guard = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(guard)


def test_private_folder_is_blocked() -> None:
    found = guard.forbidden_paths(["policy/packs/local/pack.yaml", "docs/a.md"], set())
    assert len(found) == 1 and "private folder" in found[0]


def test_new_office_file_is_blocked_and_listed_file_is_allowed() -> None:
    paths = ["docs/new.pdf", "docs/old.pdf"]
    found = guard.forbidden_paths(paths, {"docs/old.pdf"})
    assert found == ["docs/new.pdf (office or PDF file not on the allowlist)"]


def test_marker_found_case_insensitively() -> None:
    text = "see " + guard.MARKERS[0].upper() + " page 4"
    assert guard.marker_hits(text) == [guard.MARKERS[0]]


def test_clean_text_has_no_marker() -> None:
    assert guard.marker_hits("ordinary note about calculations") == []
