"""Tests for A19: candidate confidence basis, bank field mapping, missing CRITICAL warnings."""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest
from app.extract.bank_fields import (
    BankFieldMapping,
    MissingCriticalFieldWarning,
    check_mandatory_fields,
    confidence_for_basis,
    load_bank_field_map,
    unmapped_bank_fields,
)
from app.extract.facts_common import Fact
from app.extract.field_dictionary import load_field_dictionary
from app.extract.financials import Candidate, Statement
from app.rag.reader_b import ProposedCandidate
from app.reading.types import PeriodKind

ROOT = Path(__file__).resolve().parents[4]
DICT_PATH = ROOT / "fields" / "field_dictionary.yaml"


@pytest.mark.unit
def test_every_bank_mandatory_field_maps_with_zero_gaps() -> None:
    mappings = load_bank_field_map()
    dictionary = load_field_dictionary(DICT_PATH)

    unmapped = unmapped_bank_fields(mappings, dictionary)
    print(f"unmapped bank fields: {unmapped}")

    assert isinstance(mappings[0], BankFieldMapping)
    assert unmapped == []
    for entry in mappings:
        assert entry.severity in {"CRITICAL", "NON_CRITICAL"}
        for key in entry.dictionary_keys:
            assert key in dictionary, f"{entry.bank_name} references unknown key {key}"


@pytest.mark.unit
def test_missing_critical_field_produces_warning_without_filling_value() -> None:
    mappings = load_bank_field_map()
    all_keys = {k for m in mappings for k in m.dictionary_keys}
    present_keys = all_keys - {"fin.pat", "issuer.industry", "issuer.registrar"}

    warnings = check_mandatory_fields(present_keys, mappings=mappings)
    by_key = {w.field_key: w for w in warnings}

    assert all(isinstance(w, MissingCriticalFieldWarning) for w in warnings)
    assert "fin.pat" in by_key
    assert by_key["fin.pat"].severity == "CRITICAL"
    assert "issuer.industry" in by_key
    assert "issuer.registrar" not in by_key  # NON_CRITICAL omits critical warning


@pytest.mark.unit
def test_candidates_and_facts_expose_confidence_and_basis() -> None:
    cand = Candidate(
        key="fin.pat",
        label="Restated Profit after tax",
        value=Decimal("100.00"),
        is_nil=False,
        period_end=date(2026, 3, 31),
        period_kind=PeriodKind.FULL_YEAR,
        page_index=10,
        row_top=Decimal("120"),
        unit_scale=1000000,
        scope="restated_consolidated",
        statement=Statement.PNL,
        raw="100.00",
    )
    fact = Fact("issuer.cin", "L12345KA2010PLC000001", 0, "CIN")
    ai = ProposedCandidate(
        field_key="issuer.industry",
        value_text="Aerospace",
        unit_text=None,
        period_text=None,
        quote="Operates in Aerospace.",
        page_index=2,
    )

    assert Decimal("0") < cand.confidence <= Decimal("1")
    assert cand.confidence_basis in {
        "rule",
        "table_validation",
        "second_reader_agrees",
        "ai_only",
    }
    assert Decimal("0") < fact.confidence <= Decimal("1")
    assert fact.confidence_basis == "rule"
    assert ai.confidence_basis == "ai_only"
    assert ai.confidence < cand.confidence
    assert confidence_for_basis("second_reader_agrees") > confidence_for_basis("ai_only")
