"""P3.1: fields/gold_key_map.yaml maps gold keys onto Annex A keys without inventing any."""

from __future__ import annotations

import csv
import re
from pathlib import Path
from typing import Any, cast

import pytest
import yaml
from app.extract.field_dictionary import load_field_dictionary

ROOT = Path(__file__).resolve().parents[4]
MAP = ROOT / "fields" / "gold_key_map.yaml"
GOLD = ROOT / "eval" / "gold" / "tonbo_rhp_gold_draft.csv"


@pytest.fixture(scope="module")
def key_map() -> dict[str, Any]:
    return cast(dict[str, Any], yaml.safe_load(MAP.read_text(encoding="utf-8")))


@pytest.mark.unit
def test_every_target_is_an_annex_a_key(key_map: dict[str, Any]) -> None:
    dictionary = load_field_dictionary(ROOT / "fields" / "field_dictionary.yaml")

    for gold_key, entry in key_map["mapped"].items():
        assert entry["dictionary_key"] in dictionary, gold_key


@pytest.mark.unit
def test_confidence_is_exact_or_review_and_review_has_a_note(
    key_map: dict[str, Any],
) -> None:
    for gold_key, entry in key_map["mapped"].items():
        assert entry["confidence"] in {"EXACT", "REVIEW"}, gold_key
        if entry["confidence"] == "REVIEW":
            assert entry["note"] or gold_key.startswith("valuation."), gold_key


@pytest.mark.unit
def test_targets_are_unique_and_no_key_is_both_mapped_and_unmapped(
    key_map: dict[str, Any],
) -> None:
    targets = [e["dictionary_key"] for e in key_map["mapped"].values()]

    assert len(targets) == len(set(targets))
    assert not set(key_map["mapped"]) & set(key_map["unmapped"])
    assert all(reason for reason in key_map["unmapped"].values())


@pytest.mark.unit
@pytest.mark.skipif(not GOLD.is_file(), reason="gold draft not present")
def test_every_gold_key_is_mapped_or_listed_as_unmapped(
    key_map: dict[str, Any],
) -> None:
    with GOLD.open(encoding="utf-8-sig", newline="") as handle:
        gold = {re.sub(r"\[.*\]$", "", r["key"]) for r in csv.DictReader(handle)}

    assert gold == set(key_map["mapped"]) | set(key_map["unmapped"])


@pytest.mark.unit
@pytest.mark.skipif(not GOLD.is_file(), reason="gold draft not present")
def test_unmapped_tonbo_rows_are_below_60_and_new_fields_have_synonyms(
    key_map: dict[str, Any],
) -> None:
    dictionary = load_field_dictionary(ROOT / "fields" / "field_dictionary.yaml")
    with GOLD.open(encoding="utf-8-sig", newline="") as handle:
        unmapped_rows = sum(
            1
            for r in csv.DictReader(handle)
            if re.sub(r"\[.*\]$", "", r["key"]) in key_map["unmapped"]
        )

    assert unmapped_rows < 60
    assert unmapped_rows == 5
    for gold_key, entry in key_map["mapped"].items():
        field = dictionary.get(entry["dictionary_key"])
        assert field is not None, gold_key
        if (
            gold_key.startswith(
                (
                    "bs.",
                    "holding.",
                    "offer.weighted_avg_cost",
                    "lockin.",
                    "legal.",
                    "objects.",
                    "capital.",
                )
            )
            and entry["dictionary_key"] == gold_key
        ):
            assert field.synonyms, entry["dictionary_key"]
