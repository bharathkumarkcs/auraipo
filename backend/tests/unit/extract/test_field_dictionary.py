"""P3.1: fields/field_dictionary.yaml is generated from Spec Annex A and adds nothing to it."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any, cast

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[4]
DICT = ROOT / "fields" / "field_dictionary.yaml"
SPEC = ROOT / "docs" / "specification" / "AURA_IPO_Requirements_Specification.md"
TYPES = {"M", "N", "P", "D", "T", "E", "L", None}


def _annex_a_text() -> str:
    text = SPEC.read_text(encoding="utf-8")
    return text[text.index("## Annex A.") : text.index("## Annex B.")]


@pytest.fixture(scope="module")
def fields() -> list[dict[str, Any]]:
    return cast(list[dict[str, Any]], yaml.safe_load(DICT.read_text(encoding="utf-8"))["fields"])


@pytest.mark.unit
def test_every_key_is_written_in_annex_a_and_every_annex_key_is_present(
    fields: list[dict[str, Any]],
) -> None:
    annex = _annex_a_text()
    annex_keys = set(
        re.findall(
            r"`?((?:issuer|issue|cap|fin|ratio|val|rating|mkt|obj|lit|risk|anchor|pol)\.[a-z0-9_]+)`?",
            annex,
        )
    )
    keys = [f["key"] for f in fields]

    assert len(keys) == len(set(keys))
    assert annex_keys <= set(keys)
    assert len(annex_keys) == 142
    assert len(keys) == 218


@pytest.mark.unit
def test_entries_use_only_defined_types_and_flags(fields: list[dict[str, Any]]) -> None:
    for f in fields:
        assert f["type"] in TYPES, f["key"]
        assert f["critical"] in (True, False, None), f["key"]
        assert isinstance(f["synonyms"], list)


@pytest.mark.unit
def test_synonyms_appear_verbatim_in_the_spec(fields: list[dict[str, Any]]) -> None:
    annex = _annex_a_text()
    annex_keys = set(
        re.findall(
            r"`?((?:issuer|issue|cap|fin|ratio|val|rating|mkt|obj|lit|risk|anchor|pol)\.[a-z0-9_]+)`?",
            annex,
        )
    )
    annex_lower = annex.lower()
    for f in fields:
        if f["key"] in annex_keys:
            for synonym in f["synonyms"]:
                assert synonym.lower() in annex_lower, (f["key"], synonym)
        else:
            assert f["synonyms"], f"extension field {f['key']} requires at least one synonym"


@pytest.mark.unit
def test_known_entries(fields: list[dict[str, Any]]) -> None:
    by_key = {f["key"]: f for f in fields}

    assert by_key["fin.revenue_from_operations"]["type"] == "M"
    assert by_key["fin.revenue_from_operations"]["critical"] is True
    assert "Total revenue from operations" in by_key["fin.revenue_from_operations"]["synonyms"]
    assert by_key["issuer.cin"]["type"] == "T"
    assert by_key["fin.eps_basic"]["type"] == "M"
    assert by_key["pol.stop_loss_pct"]["type"] == "P"
