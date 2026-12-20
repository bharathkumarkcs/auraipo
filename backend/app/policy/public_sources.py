"""Read the register of public regulatory sources that public-reference packs cite."""

from __future__ import annotations

import re
from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml

from app.policy.clause_check import reported_quote_fields

SOURCES_FILE = (
    Path(__file__).resolve().parents[3] / "policy" / "sources" / "public_regulatory_sources.yaml"
)
SOURCE_ID = re.compile(r"^PUB\.[A-Z0-9_.]+$")
_REQUIRED = ("document", "clause", "quote", "in_force", "in_force_note")


class PublicSourceError(ValueError):
    """The public source register is missing or malformed."""


def _load(path: Path) -> dict[str, dict[str, Any]]:
    try:
        raw = yaml.safe_load(path.read_bytes())
    except (OSError, yaml.YAMLError):
        raise PublicSourceError("Public source register cannot be read") from None
    if not isinstance(raw, dict):
        raise PublicSourceError("Public source register is malformed")
    documents = raw.get("documents")
    sources = raw.get("sources")
    if not isinstance(documents, dict) or not isinstance(sources, dict):
        raise PublicSourceError("Public source register is malformed")
    resolved: dict[str, dict[str, Any]] = {}
    for source_id, entry in sources.items():
        if not isinstance(source_id, str) or not SOURCE_ID.match(source_id):
            raise PublicSourceError(f"Invalid public source id {source_id!r}")
        if not isinstance(entry, dict) or any(entry.get(key) in (None, "") for key in _REQUIRED):
            raise PublicSourceError(f"Public source {source_id} is incomplete")
        document = documents.get(entry["document"])
        if not isinstance(document, dict) or not str(document.get("url", "")).startswith(
            "https://"
        ):
            raise PublicSourceError(f"Public source {source_id} needs an https document link")
        resolved[source_id] = {
            "id": source_id,
            "title": str(document["title"]),
            "number": str(document.get("number", "")),
            "version": str(document.get("version", "")),
            "url": str(document["url"]),
            "clause": str(entry["clause"]),
            "quote": " ".join(str(entry["quote"]).split()),
            "in_force": entry["in_force"] is True,
            "in_force_note": str(entry["in_force_note"]),
            "encoding_note": str(entry.get("encoding_note", "")),
        }
    return resolved


@lru_cache(maxsize=4)
def _cached(path: str, mtime_ns: int) -> dict[str, dict[str, Any]]:
    return _load(Path(path))


def load_public_sources(path: Path = SOURCES_FILE) -> dict[str, dict[str, Any]]:
    """All sources keyed by id. Callers must not change the returned entries."""
    try:
        mtime = path.stat().st_mtime_ns
    except OSError:
        raise PublicSourceError("Public source register cannot be read") from None
    return _cached(str(path), mtime)


def source_summary(clause_ref: str | None) -> dict[str, Any] | None:
    """What the UI shows for a rule: document, clause, link and the quoted sentence."""
    if not clause_ref or not SOURCE_ID.match(clause_ref):
        return None
    try:
        entry = load_public_sources().get(clause_ref)
    except PublicSourceError:
        return None
    if entry is None:
        return None
    return {**entry, **reported_quote_fields([clause_ref])[clause_ref]}
