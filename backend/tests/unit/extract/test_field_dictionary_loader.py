"""P3.1 loader: validates the dictionary and rejects duplicates (SYNTHETIC files, real file)."""

from __future__ import annotations

from pathlib import Path

import pytest
from app.extract.field_dictionary import (
    ANNEX_A_FIELD_COUNT,
    EXPECTED_FIELD_COUNT,
    FieldDictionaryError,
    load_field_dictionary,
)

ROOT = Path(__file__).resolve().parents[4]
REAL = ROOT / "fields" / "field_dictionary.yaml"

ENTRY = (
    "- key: {key}\n  group: issuer\n  type: T\n  period: NA\n  critical: true\n"
    "  section: S\n  synonyms: []\n  source_tier: null\n  note: ''\n"
)


def write(tmp_path: Path, *entries: str, head: str = "source: test\nfields:\n") -> Path:
    path = tmp_path / "d.yaml"
    path.write_text(head + "".join(entries), encoding="utf-8")
    return path


@pytest.mark.unit
def test_real_dictionary_loads_with_the_annex_a_count() -> None:
    dictionary = load_field_dictionary(REAL)

    assert len(dictionary) == EXPECTED_FIELD_COUNT == 218
    assert ANNEX_A_FIELD_COUNT == 142
    assert dictionary.get("bs.ppe") is not None
    assert dictionary.get("issuer.cin") is not None
    assert "issue.open_date" in dictionary
    assert dictionary.get("no.such_key") is None


@pytest.mark.unit
def test_duplicate_keys_are_rejected(tmp_path: Path) -> None:
    path = write(tmp_path, ENTRY.format(key="issuer.cin"), ENTRY.format(key="issuer.cin"))

    with pytest.raises(FieldDictionaryError, match="duplicate key: issuer.cin"):
        load_field_dictionary(path, expected_count=None)


@pytest.mark.unit
def test_duplicate_differing_only_in_case_is_rejected(tmp_path: Path) -> None:
    path = write(tmp_path, ENTRY.format(key="issuer.cin"), ENTRY.format(key="issuer.CIN"))

    with pytest.raises(FieldDictionaryError):
        load_field_dictionary(path, expected_count=None)


@pytest.mark.unit
def test_wrong_count_is_rejected(tmp_path: Path) -> None:
    path = write(tmp_path, ENTRY.format(key="issuer.cin"))

    with pytest.raises(FieldDictionaryError, match="expected 218 fields, found 1"):
        load_field_dictionary(path)


@pytest.mark.unit
@pytest.mark.parametrize(
    ("bad", "message"),
    [
        ("type: Q", "type"),
        ("period: XX", "period"),
        ("critical: maybe", "critical"),
        ("synonyms: [a, '']", "synonym"),
        ("note: 3", "note"),
    ],
)
def test_bad_values_are_rejected_and_named(tmp_path: Path, bad: str, message: str) -> None:
    name, value = bad.split(": ", 1)
    entry = "".join(
        f"  {name}: {value}\n" if line.strip().startswith(name + ":") else line + "\n"
        for line in ENTRY.format(key="issuer.cin").splitlines()
    )

    with pytest.raises(FieldDictionaryError, match=message):
        load_field_dictionary(write(tmp_path, entry), expected_count=None)


@pytest.mark.unit
def test_bad_key_shape_and_unknown_attribute_are_rejected(tmp_path: Path) -> None:
    with pytest.raises(FieldDictionaryError, match="key"):
        load_field_dictionary(write(tmp_path, ENTRY.format(key="Bad Key")), expected_count=None)
    extra = ENTRY.format(key="issuer.cin") + "  invented: yes\n"
    with pytest.raises(FieldDictionaryError, match="invented"):
        load_field_dictionary(write(tmp_path, extra), expected_count=None)


@pytest.mark.unit
def test_all_problems_are_reported_together(tmp_path: Path) -> None:
    path = write(
        tmp_path,
        ENTRY.format(key="issuer.cin"),
        ENTRY.format(key="issuer.cin"),
        ENTRY.format(key="Bad Key"),
    )

    with pytest.raises(FieldDictionaryError) as info:
        load_field_dictionary(path, expected_count=None)

    assert len(info.value.problems) >= 2


@pytest.mark.unit
def test_missing_file_and_bad_structure(tmp_path: Path) -> None:
    with pytest.raises(FieldDictionaryError, match="not found"):
        load_field_dictionary(tmp_path / "nope.yaml")
    bad = tmp_path / "x.yaml"
    bad.write_text("- just\n- a list\n", encoding="utf-8")
    with pytest.raises(FieldDictionaryError, match="fields"):
        load_field_dictionary(bad, expected_count=None)
    bad.write_text("fields: [unclosed", encoding="utf-8")
    with pytest.raises(FieldDictionaryError, match="YAML"):
        load_field_dictionary(bad, expected_count=None)


@pytest.mark.unit
def test_loader_returns_immutable_entries() -> None:
    entry = load_field_dictionary(REAL).get("issuer.cin")

    assert entry is not None
    with pytest.raises((TypeError, ValueError)):
        entry.key = "x"
