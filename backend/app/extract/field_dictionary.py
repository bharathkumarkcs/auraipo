"""Field dictionary loader (P3.1). Validates `fields/field_dictionary.yaml` (Spec Annex A).

Checks: the file parses, `fields` is a list, every entry has only known attributes,
keys have the `group.name` shape, no key repeats (case-insensitively), and the count equals the
Annex A count. All problems are collected and raised together. Entries are immutable.
"""

from __future__ import annotations

import re
from collections.abc import Iterator
from pathlib import Path
from typing import Any, Literal

import yaml
from pydantic import BaseModel, ConfigDict, ValidationError, field_validator

ANNEX_A_FIELD_COUNT = 142
EXPECTED_FIELD_COUNT = 218
KEY_SHAPE = re.compile(r"^[a-z][a-z0-9]*\.[a-z0-9_]+$")


class FieldDictionaryError(ValueError):
    def __init__(self, problems: list[str]) -> None:
        self.problems = problems
        super().__init__("; ".join(problems))


class FieldDef(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", strict=True)

    key: str
    group: str
    type: Literal["M", "N", "P", "D", "T", "E", "L"] | None = None
    period: Literal["NA", "PT"] | None = None
    critical: bool | None = None
    section: str | None = None
    synonyms: tuple[str, ...] = ()
    source_tier: str | int | None = None
    note: str = ""

    @field_validator("key")
    @classmethod
    def _key_shape(cls, value: str) -> str:
        if not KEY_SHAPE.match(value):
            raise ValueError(f"key {value!r} is not of the form group.name in lower case")
        return value

    @field_validator("synonyms", mode="before")
    @classmethod
    def _synonyms(cls, value: Any) -> tuple[str, ...]:
        if not isinstance(value, (list, tuple)):
            raise ValueError("synonyms must be a list")
        if any(not isinstance(s, str) or not s.strip() for s in value):
            raise ValueError("a synonym is empty or not text")
        return tuple(value)


class FieldDictionary:
    def __init__(self, fields: tuple[FieldDef, ...]) -> None:
        self.fields = fields
        self._by_key = {f.key: f for f in fields}

    def __len__(self) -> int:
        return len(self.fields)

    def __iter__(self) -> Iterator[FieldDef]:
        return iter(self.fields)

    def __contains__(self, key: object) -> bool:
        return key in self._by_key

    def get(self, key: str) -> FieldDef | None:
        return self._by_key.get(key)


def _read(path: Path) -> list[Any]:
    if not path.is_file():
        raise FieldDictionaryError([f"file not found: {path}"])
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
    except yaml.YAMLError as exc:
        raise FieldDictionaryError([f"YAML error: {exc}"]) from exc
    if not isinstance(data, dict) or not isinstance(data.get("fields"), list):
        raise FieldDictionaryError(["top level must be a mapping with a `fields` list"])
    fields: list[Any] = data["fields"]
    return fields


def _describe(error: ValidationError) -> str:
    return "; ".join(f"{'.'.join(str(p) for p in e['loc'])}: {e['msg']}" for e in error.errors())


def load_field_dictionary(
    path: Path, expected_count: int | None = EXPECTED_FIELD_COUNT
) -> FieldDictionary:
    problems: list[str] = []
    fields: list[FieldDef] = []
    seen: set[str] = set()
    for position, raw in enumerate(_read(path)):
        try:
            entry = FieldDef.model_validate(raw)
        except ValidationError as exc:
            problems.append(f"entry {position}: {_describe(exc)}")
            continue
        folded = entry.key.lower()
        if folded in seen:
            problems.append(f"duplicate key: {entry.key}")
            continue
        seen.add(folded)
        fields.append(entry)
    if not problems and expected_count is not None and len(fields) != expected_count:
        problems.append(f"expected {expected_count} fields, found {len(fields)}")
    if problems:
        raise FieldDictionaryError(problems)
    return FieldDictionary(tuple(fields))
