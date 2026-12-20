"""Derived inputs for the public-regulation packs, from accepted facts (SYNTHETIC values)."""

from __future__ import annotations

from decimal import Decimal

from app.policy.derived_inputs import AnnualFact, derive_public_inputs
from app.policy.engine import Input


def _inputs(**values: object) -> dict[str, Input]:
    return {
        key.replace("__", "."): Input(value=value, evidence_id=f"ev:{key}")  # type: ignore[arg-type]
        for key, value in values.items()
    }


SYNTHETIC_OFFER = _inputs(
    issue__price_band_floor=Decimal("665"),
    issue__price_band_cap=Decimal("700"),
    issue__lot_size=Decimal("21"),
    cap__post_issue_shares=Decimal("57282100"),
    issue__pre_offer_shares=Decimal("57282100"),
    issue__ofs_shares=Decimal("12174046"),
    issue__employee_discount_per_share=Decimal("65"),
    issue__anchor_bid_date="2026-10-14",
    issue__open_date="2026-10-15",
)


def test_price_band_and_lot_values_are_exact() -> None:
    derived = derive_public_inputs(SYNTHETIC_OFFER, ())
    ratio = derived["derived.price_band_cap_pct_of_floor"]
    assert ratio.value == Decimal("700") / Decimal("665") * 100
    assert derived["derived.lot_value_at_floor"].value == Decimal("13965")
    assert derived["derived.lot_value_at_cap"].value == Decimal("14700")
    assert derived["derived.employee_discount_pct_of_floor"].value == (
        Decimal("65") / Decimal("665") * 100
    )
    assert derived["derived.anchor_bid_weekdays_before_open"].value == Decimal("1")


def test_derived_values_name_every_fact_they_use() -> None:
    derived = derive_public_inputs(SYNTHETIC_OFFER, ())
    sources = derived["derived.lot_value_at_cap"].evidence_id
    assert "ev:issue__lot_size" in sources and "ev:issue__price_band_cap" in sources


def test_offer_size_uses_fresh_shares_from_the_share_count_change() -> None:
    derived = derive_public_inputs(SYNTHETIC_OFFER, ())
    pct = derived["derived.offer_pct_of_post_issue"].value
    assert pct == Decimal("12174046") / Decimal("57282100") * 100
    assert derived["derived.offer_value_at_floor"].value == Decimal("12174046") * 665
    assert derived["derived.post_issue_mcap_at_cap"].value == Decimal("57282100") * 700


def test_explicit_fresh_shares_win_over_the_share_count_change() -> None:
    values = dict(SYNTHETIC_OFFER)
    values["issue.fresh_shares"] = Input(Decimal("1000"), "ev:fresh")
    derived = derive_public_inputs(values, ())
    assert derived["derived.offer_value_at_cap"].value == (Decimal("12174046") + 1000) * 700


def test_missing_or_bad_facts_give_no_derived_value() -> None:
    derived = derive_public_inputs(
        _inputs(
            issue__price_band_floor=Decimal("0"),
            issue__price_band_cap=Decimal("700"),
            cap__post_issue_shares=Decimal("100"),
            issue__pre_offer_shares=Decimal("200"),
            issue__anchor_bid_date="not a date",
            issue__open_date="2026-10-15",
        ),
        (),
    )
    assert "derived.price_band_cap_pct_of_floor" not in derived
    assert "derived.offer_pct_of_post_issue" not in derived
    assert "derived.anchor_bid_weekdays_before_open" not in derived


def test_anchor_gap_counts_weekdays_so_friday_to_monday_is_one() -> None:
    derived = derive_public_inputs(
        _inputs(issue__anchor_bid_date="2026-10-16", issue__open_date="2026-10-19"), ()
    )
    assert derived["derived.anchor_bid_weekdays_before_open"].value == Decimal("1")
    later = derive_public_inputs(
        _inputs(issue__anchor_bid_date="2026-10-19", issue__open_date="2026-10-16"), ()
    )
    assert "derived.anchor_bid_weekdays_before_open" not in later


def test_a_fact_under_review_passes_its_state_on() -> None:
    values = dict(SYNTHETIC_OFFER)
    values["issue.lot_size"] = Input(Decimal("21"), "ev:lot", state="IN_REVIEW")
    derived = derive_public_inputs(values, ())
    assert derived["derived.lot_value_at_cap"].state == "IN_REVIEW"
    assert derived["derived.price_band_cap_pct_of_floor"].state == "ACCEPTED"


def _year(field: str, period: str, value: str) -> AnnualFact:
    return AnnualFact(field, period, Decimal(value), f"ev:{field}:{period}", "ACCEPTED")


def test_ebitda_from_operations_for_the_last_three_full_years() -> None:
    years = []
    for period, pbt in (
        ("FULL_YEAR:2022-03-31", "1"),
        ("FULL_YEAR:2023-03-31", "100"),
        ("FULL_YEAR:2024-03-31", "200"),
        ("FULL_YEAR:2025-03-31", "300"),
    ):
        years += [
            _year("fin.pbt", period, pbt),
            _year("fin.finance_costs", period, "10"),
            _year("fin.depreciation_amortisation", period, "5"),
            _year("fin.other_income", period, "3"),
        ]
    derived = derive_public_inputs({}, tuple(years))
    assert derived["derived.ebitda_last3"].value == (
        Decimal("112"),
        Decimal("212"),
        Decimal("312"),
    )


def test_ebitda_skips_years_with_a_missing_line() -> None:
    years = [
        _year("fin.pbt", "FULL_YEAR:2025-03-31", "1"),
        _year("fin.finance_costs", "FULL_YEAR:2025-03-31", "1"),
    ]
    assert "derived.ebitda_last3" not in derive_public_inputs({}, tuple(years))
