"""Discover committed policy packs and explicitly configured local overlays."""

from __future__ import annotations

import hashlib
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

import yaml

from app.policy.clause_check import reported_quote_fields
from app.policy.engine import PUBLIC_REFERENCE, Pack, parse_pack
from app.policy.public_sources import PublicSourceError, load_public_sources

PACKS_DIR = Path(__file__).resolve().parents[3] / "policy" / "packs"
SourceKind = Literal["committed", "overlay"]


class PolicyCatalogError(ValueError):
    """A configured policy source cannot be used."""


@dataclass(frozen=True)
class PackSource:
    pack: Pack
    filename: str
    kind: SourceKind
    sha256: str
    quote_review: dict[str, dict[str, str | bool]] | None = None


def _read_pack(path: Path, kind: SourceKind) -> PackSource:
    try:
        contents = path.read_bytes()
        pack = parse_pack(contents, overlay=kind == "overlay")
        if not pack.pack.strip() or not pack.rules:
            raise ValueError("Empty policy pack")
        if len({rule.rule_key for rule in pack.rules}) != len(pack.rules):
            raise ValueError("Duplicate policy rule")
        if pack.status == PUBLIC_REFERENCE:
            _require_known_sources(pack)
    except (OSError, TypeError, KeyError, AttributeError, ValueError, yaml.YAMLError):
        raise PolicyCatalogError(f"Invalid {kind} policy pack '{path.name}'") from None
    review = (
        reported_quote_fields(
            [rule.clause_ref for rule in pack.rules if rule.clause_ref != "TO_BE_MAPPED"]
        )
        if pack.status == PUBLIC_REFERENCE
        else {}
    )
    return PackSource(pack, path.name, kind, hashlib.sha256(contents).hexdigest(), review)


def _require_known_sources(pack: Pack) -> None:
    """Every cited source id must exist in the public source register."""
    try:
        known = load_public_sources()
    except PublicSourceError:
        raise ValueError("Public source register unavailable") from None
    for rule in pack.rules:
        if rule.clause_ref != "TO_BE_MAPPED" and rule.clause_ref not in known:
            raise ValueError("Unknown public source")


def load_policy_catalog(
    committed: Path = PACKS_DIR, overlay: Path | None = None
) -> dict[str, PackSource]:
    if overlay is None:
        overlay = Path(os.getenv("POLICY_PACK_DIR") or committed / "local")
    catalog: dict[str, PackSource] = {}
    layers: tuple[tuple[SourceKind, Path], ...] = (
        ("committed", committed),
        ("overlay", overlay),
    )
    for kind, directory in layers:
        if directory.exists() and not directory.is_dir():
            raise PolicyCatalogError(f"{kind.capitalize()} policy source must be a directory")
        layer: dict[str, PackSource] = {}
        for path in sorted(directory.glob("*.yaml")):
            if kind == "committed" and path.name == "synthetic_exposure.yaml":
                continue
            if (
                kind == "committed"
                and path.name == "mainboard.yaml"
                and (directory / "brief_stated.yaml").exists()
            ):
                continue
            source = _read_pack(path, kind)
            if source.pack.pack in layer:
                raise PolicyCatalogError(f"Duplicate {kind} policy pack in '{path.name}'")
            layer[source.pack.pack] = source
        catalog.update(layer)
    return catalog
