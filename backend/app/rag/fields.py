"""Field definitions for the planner: from `fields/field_dictionary.yaml` or Spec Annex A tables.

`fields/field_dictionary.yaml` does not exist in the repository yet (it belongs to a later work
package). Until it does, `parse_annex_a` reads the Annex A tables of the specification, which carry
the same key, section and synonym columns.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from pathlib import Path

import yaml
from pydantic import BaseModel, ConfigDict

from app.rag.sections import canonical_section

_KEY = re.compile(r"^[a-z][a-z0-9_]*\.[a-z0-9_]+$")
_QUOTED = re.compile(r'"([^"]+)"')
NUMERIC_TYPES = frozenset({"m", "n", "p", "money", "number", "percent", "ratio", "decimal"})


class FieldDef(BaseModel):
    model_config = ConfigDict(frozen=True)

    key: str
    name: str
    group: str = ""
    data_type: str = ""  # M, N, P (Annex A) or money, number, percent (YAML)
    acceptable_sections: frozenset[str] = frozenset()
    synonyms: tuple[str, ...] = ()

    @property
    def is_numeric(self) -> bool:
        return self.data_type.lower() in NUMERIC_TYPES

    def phrases(self) -> tuple[str, ...]:
        """Name plus synonyms, deduplicated, in order."""
        seen: dict[str, None] = {}
        for phrase in (self.name, *self.synonyms):
            if phrase.strip():
                seen.setdefault(phrase.strip(), None)
        return tuple(seen)


def _humanise(key: str) -> str:
    return key.split(".", 1)[-1].replace("_", " ")


def _sections(names: Iterable[str]) -> frozenset[str]:
    codes: set[str] = set()
    for name in names:
        for part in re.split(r"\s*(?:/|\bor\b|,)\s*", name):
            code = canonical_section(part)
            if code:
                codes.add(code)
            elif part.strip().isupper() and "_" in part:
                codes.add(part.strip())  # already a code such as RESTATED_FINANCIALS
    return frozenset(codes)


def load_field_defs(path: Path) -> list[FieldDef]:
    """Load `fields/field_dictionary.yaml` (Spec 14.1 entry shape)."""
    entries = yaml.safe_load(path.read_text(encoding="utf-8")) or []
    return [
        FieldDef(
            key=str(e["key"]),
            name=str(e.get("name") or _humanise(str(e["key"]))),
            group=str(e.get("group", "")),
            data_type=str(e.get("data_type", "")),
            acceptable_sections=_sections(e.get("acceptable_sections") or []),
            synonyms=tuple(str(s) for s in e.get("synonyms") or []),
        )
        for e in entries
    ]


def parse_annex_a(markdown: str) -> list[FieldDef]:
    """Read the field tables of Annex A (header row has Key, Section and Synonyms columns)."""
    fields: list[FieldDef] = []
    group = ""
    columns: dict[str, int] = {}
    in_annex = False
    for line in markdown.splitlines():
        if line.startswith("## Annex A."):
            in_annex = True
        elif line.startswith("## Annex B"):
            break
        if not in_annex:
            continue
        if line.startswith("### "):
            group = line.lstrip("# ").split(" (")[0].split(". ", 1)[-1].strip()
            columns = {}
        if not line.startswith("|"):
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if cells and cells[0].lower() == "key":
            columns = {c.lower().split(" ")[0]: i for i, c in enumerate(cells)}
            continue
        if not columns or not _KEY.match(cells[0].strip("` ")):
            continue
        key = cells[0].strip("` ")
        section = (
            cells[columns["section"]]
            if "section" in columns and columns["section"] < len(cells)
            else ""
        )
        notes = (
            cells[columns["synonyms"]]
            if "synonyms" in columns and columns["synonyms"] < len(cells)
            else ""
        )
        synonyms = tuple(_QUOTED.findall(notes))
        fields.append(
            FieldDef(
                key=key,
                name=synonyms[0] if synonyms else _humanise(key),
                group=group,
                data_type=(cells[columns["type"]].split(" ")[0] if "type" in columns else ""),
                acceptable_sections=_sections([section]),
                synonyms=synonyms,
            )
        )
    return fields
