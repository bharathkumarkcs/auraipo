"""A statement reading printed "in ₹ million" must keep that unit for the calculations."""

from __future__ import annotations

from decimal import Decimal

import pytest
from app.reading.job import to_row
from app.reading.pipeline import ExtractedCandidate


def _candidate(scale: int | None) -> ExtractedCandidate:
    return ExtractedCandidate(
        field_key="fin.pat",
        kind="financial",
        status="FOUND",
        value_decimal=Decimal("508.80"),
        value_text=None,
        period_key="FULL_YEAR:2026-03-31",
        period_end=None,
        scope="CONSOLIDATED",
        unit_scale=scale,
        page_index0=91,
        box=None,
        excerpt="Profit for the year 508.80",
        confidence=Decimal("0.9"),
    )


@pytest.mark.unit
def test_scaled_reading_gets_the_matching_unit_name() -> None:
    row = to_row(_candidate(1_000_000), "deal-1", "doc-1")
    assert row.scale == "1000000"
    assert row.unit_canonical == "MILLION"


@pytest.mark.unit
def test_reading_without_scale_keeps_no_unit() -> None:
    row = to_row(_candidate(None), "deal-1", "doc-1")
    assert row.unit_canonical is None


@pytest.mark.unit
def test_loader_works_out_the_unit_from_a_stored_scale() -> None:
    from app.workflow.deal_access import unit_of_candidate

    assert unit_of_candidate(None, "1000000", "fin.pat") == "MILLION"
    assert unit_of_candidate(None, "10000000", "fin.pat") == "CRORE"
    assert unit_of_candidate("INR_PER_SHARE", None, "issue.price_band_cap") == "INR_PER_SHARE"
    assert unit_of_candidate(None, None, "fin.pat") == "UNKNOWN"
    assert unit_of_candidate(None, "7", "fin.pat") == "UNKNOWN"


@pytest.mark.unit
def test_per_share_rows_never_take_the_table_scale() -> None:
    from app.workflow.deal_access import unit_of_candidate

    assert unit_of_candidate(None, "1000000", "fin.eps_diluted") == "INR_PER_SHARE"
    assert unit_of_candidate(None, "1000000", "fin.eps_basic") == "INR_PER_SHARE"
    assert unit_of_candidate(None, None, "ratio.nav_per_share_disclosed[2026-03-31]") == (
        "INR_PER_SHARE"
    )
    row = to_row(
        _candidate(1_000_000).model_copy(update={"field_key": "fin.eps_diluted"}),
        "d",
        "x",
    )
    assert row.unit_canonical == "INR_PER_SHARE"


@pytest.mark.unit
def test_counts_and_ratios_get_their_unit_from_the_field_meaning() -> None:
    from app.workflow.deal_access import unit_of_candidate

    assert unit_of_candidate(None, None, "issue.ofs_shares") == "SHARES"
    assert unit_of_candidate(None, None, "holding.pre_offer_pct[Example Holder]") == "PERCENT"
    assert unit_of_candidate(None, None, "valuation.peer_pe_average") == "TIMES"


def test_fresh_share_count_without_a_stored_unit_is_in_shares() -> None:
    """An all-OFS issue prints "Fresh issue: Nil"; the 0 must still count as shares."""
    from app.workflow.deal_access import unit_of_candidate

    assert unit_of_candidate(None, None, "issue.fresh_shares") == "SHARES"
