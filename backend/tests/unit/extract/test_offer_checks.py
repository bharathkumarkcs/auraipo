"""Offer arithmetic checks on extracted facts. SYNTHETIC values."""

from __future__ import annotations

from decimal import Decimal

import pytest
from app.extract.footing import FootingStatus
from app.extract.offer_checks import check_offer_terms
from app.reading.pipeline import ExtractedCandidate


def _c(key: str, value: str, page: int = 3, scale: int | None = None) -> ExtractedCandidate:
    return ExtractedCandidate(
        field_key=key, kind="fact", status="FOUND", value_decimal=Decimal(value), value_text=None,
        period_key="STATIC", period_end=None, scope=None, unit_scale=scale, page_index0=page,
        box=None, excerpt="SYNTHETIC", confidence=Decimal("0.9"),
    )  # fmt: skip


def _by_name(results: list) -> dict:  # type: ignore[type-arg]
    return {r.identity: r for r in results}


@pytest.mark.unit
def test_fresh_plus_offer_for_sale_equals_the_total_size() -> None:
    ok = check_offer_terms(
        [_c("issue.fresh_issue_amount", "400"), _c("issue.ofs_amount", "600"),
         _c("issue.total_size_gross", "1000")]  # fmt: skip
    )
    assert _by_name(ok)["fresh issue + offer for sale = total size"].status is FootingStatus.PASS
    bad = check_offer_terms(
        [_c("issue.fresh_issue_amount", "400"), _c("issue.ofs_amount", "600"),
         _c("issue.total_size_gross", "1100")]  # fmt: skip
    )
    result = _by_name(bad)["fresh issue + offer for sale = total size"]
    assert result.status is FootingStatus.FAIL and result.difference == Decimal(100)
    assert result.inputs["issue.total_size_gross"] == Decimal(1100)


@pytest.mark.unit
def test_amounts_in_different_units_are_brought_to_one_unit() -> None:
    results = check_offer_terms(
        [_c("issue.fresh_issue_amount", "400", scale=1_000_000),
         _c("issue.ofs_amount", "600", scale=1_000_000),
         _c("issue.total_size_gross", "1", scale=1_000_000_000)]  # fmt: skip
    )
    assert _by_name(results)["fresh issue + offer for sale = total size"].status is (
        FootingStatus.PASS
    )


@pytest.mark.unit
def test_pre_issue_plus_fresh_shares_equals_post_issue_shares() -> None:
    ok = check_offer_terms(
        [_c("cap.pre_issue_shares", "9000"), _c("issue.fresh_shares", "1000"),
         _c("cap.post_issue_shares", "10000")]  # fmt: skip
    )
    assert _by_name(ok)["pre-issue + fresh shares = post-issue shares"].status is FootingStatus.PASS
    bad = check_offer_terms(
        [_c("cap.pre_issue_shares", "9000"), _c("issue.fresh_shares", "1000"),
         _c("cap.post_issue_shares", "10500")]  # fmt: skip
    )
    assert (
        _by_name(bad)["pre-issue + fresh shares = post-issue shares"].status is FootingStatus.FAIL
    )


@pytest.mark.unit
def test_a_missing_term_is_not_checked_and_never_read_as_zero() -> None:
    results = check_offer_terms(
        [_c("issue.fresh_issue_amount", "400"), _c("issue.ofs_amount", "600")]
    )
    assert results == []


@pytest.mark.unit
def test_price_band_end_printed_with_two_values_fails_naming_both_pages() -> None:
    results = check_offer_terms(
        [
            _c("issue.price_band_cap", "700", page=1),
            _c("issue.price_band_cap", "701", page=40),
        ]
    )
    result = _by_name(results)["price band cap is the same on every page"]
    assert result.status is FootingStatus.FAIL and result.pages == (2, 41)
    same = check_offer_terms(
        [
            _c("issue.price_band_cap", "700.00", page=1),
            _c("issue.price_band_cap", "700", page=40),
        ]
    )
    assert _by_name(same)["price band cap is the same on every page"].status is FootingStatus.PASS


@pytest.mark.unit
def test_a_failed_check_becomes_one_conflict_item_naming_both_values() -> None:
    from app.extract.offer_checks import offer_conflict_items

    items = offer_conflict_items(
        [_c("issue.fresh_issue_amount", "400"), _c("issue.ofs_amount", "600"),
         _c("issue.total_size_gross", "1100")],
        [],
    )  # fmt: skip
    assert len(items) == 1
    assert items[0].kind == "FOOTING" and items[0].value_a == Decimal(1000)
    assert items[0].value_b == Decimal(1100)
    assert offer_conflict_items(
        [_c("issue.fresh_issue_amount", "400"), _c("issue.ofs_amount", "600"),
         _c("issue.total_size_gross", "1000")],
        [],
    ) == []  # fmt: skip


@pytest.mark.unit
def test_the_offer_table_names_for_pre_and_post_shares_are_accepted() -> None:
    ok = check_offer_terms(
        [_c("issue.pre_offer_shares", "9000"), _c("issue.fresh_shares", "1000"),
         _c("issue.post_offer_shares", "10000")]  # fmt: skip
    )
    assert _by_name(ok)["pre-issue + fresh shares = post-issue shares"].status is FootingStatus.PASS
    nil_fresh = check_offer_terms(
        [_c("issue.pre_offer_shares", "9000"), _c("issue.fresh_shares", "0"),
         _c("issue.post_offer_shares", "9000")]  # fmt: skip
    )
    assert _by_name(nil_fresh)["pre-issue + fresh shares = post-issue shares"].status is (
        FootingStatus.PASS
    )


@pytest.mark.unit
def test_real_offer_page_figures_pass_the_share_check() -> None:
    """Public figures of a real offer document: the Offer table (PDF page 89) and the capital
    structure (PDF page 129). The offer there is entirely a sale of existing shares."""
    results = check_offer_terms(
        [_c("issue.pre_offer_shares", "57282100", page=88), _c("issue.fresh_shares", "0", page=88),
         _c("issue.post_offer_shares", "57282100", page=88),
         _c("cap.pre_issue_shares", "57282100", page=128)]  # fmt: skip
    )
    result = _by_name(results)["pre-issue + fresh shares = post-issue shares"]
    assert result.status is FootingStatus.PASS and result.pages == (89, 129)
