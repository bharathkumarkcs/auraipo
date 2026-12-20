"""Contingent liabilities: split month/year headers and sub-head spelling variants (SYNTHETIC)."""

# ruff: noqa: E501

from __future__ import annotations

from datetime import date

import pytest
from app.extract.facts import extract_facts
from app.reading.periods import split_header_dates

pytestmark = pytest.mark.unit
KEY = "fin.contingent_liabilities"


def _values(page: str) -> dict[str, str]:
    return {f.period: f.value for f in extract_facts([page]) if f.key.startswith(KEY)}


SPLIT_HEADER = (
    "Our contingent liabilities derived from the Restated Consolidated Financial Information were as follows:\n"
    "(₹ in million)\n"
    "Particulars As at September 30, As of March 31,\n"
    "2026 2025 2026 2025 2024\n"
    "Claims against the Group not acknowledged as debts 10.00 5.00 9.00 4.00 1.00\n"
    "Total 243.46 57.20 237.40 48.36 11.00\n"
    "Notes:\n"
)


def test_split_header_years_are_cut_into_runs_per_month_group() -> None:
    assert split_header_dates("As at September 30, As of March 31,\n2026 2025 2026 2025 2024") == [
        date(2026, 9, 30), date(2025, 9, 30), date(2026, 3, 31), date(2025, 3, 31), date(2024, 3, 31),
    ]  # fmt: skip


def test_split_header_is_refused_when_runs_do_not_match_groups() -> None:
    assert split_header_dates("As at March 31,\n2026 2025 2026") == []


def test_total_under_a_split_month_and_year_header_is_read() -> None:
    values = _values(SPLIT_HEADER)
    assert values["2026-03-31"] == "237.40" and values["2026-09-30"] == "243.46"
    assert values["2024-03-31"] == "11.00" and len(values) == 5


MISSPELT_SUBHEAD = (
    "Contingent Liabilities:\n"
    "(₹ in Lakhs)\n"
    "Particulars\n"
    "As at March 31,\n2026\nAs at March 31,\n2025\n"
    "Contingent Liabilities\n"
    "(a) Claims against the company (including unasserted claims) not acknowledges as debt* 120.50 120.50\n"
    "(b) Other money for which the company is contingently liable* - -\n"
    "Commitment\n"
)


def test_sub_head_spelling_variant_is_summed_as_calculated() -> None:
    facts = [f for f in extract_facts([MISSPELT_SUBHEAD]) if f.key.startswith(KEY)]
    assert {f.period: f.value for f in facts} == {"2026-03-31": "120.50", "2025-03-31": "120.50"}
    assert all("calculated" in f.basis for f in facts)
