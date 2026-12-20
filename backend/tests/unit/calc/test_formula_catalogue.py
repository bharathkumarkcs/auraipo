"""Annex B regression seeds; identifiers are stable traceability IDs."""

from dataclasses import replace
from datetime import date
from decimal import Decimal
from typing import Any, cast

import pytest
from app.calc.engine import FORMULA_REGISTRY, Fact, evaluate


def facts(**values: str) -> dict[str, Fact]:
    return {
        key: Fact(Decimal(value), evidence_id=key, as_on_date=date(2026, 9, 30))
        for key, value in values.items()
    }


CATALOGUE_CASES = [
    ("T-FRM-01", "FM-01", {"rev": "120", "rev_prior": "100"}, "20"),
    (
        "T-FRM-02",
        "FM-02",
        {
            "pbt": "10",
            "finance_costs": "2",
            "depreciation_amortisation": "3",
            "other_income": "1",
        },
        "14",
    ),
    ("T-FRM-03", "FM-03", {"ebitda": "20", "revenue": "100"}, "20"),
    ("T-FRM-04", "FM-04", {"pat": "10", "revenue": "100"}, "10"),
    ("T-FRM-05", "FM-05", {"pat": "12", "pat_prior": "10"}, "20"),
    ("T-FRM-06", "FM-06", {"pbt": "10", "finance_costs": "2"}, "12"),
    ("T-FRM-07", "FM-07", {"ebit": "12", "finance_costs": "2"}, "6"),
    (
        "T-FRM-08",
        "FM-08",
        {"pat": "10", "net_worth": "120", "net_worth_prior": "80"},
        "10",
    ),
    (
        "T-FRM-09",
        "FM-09",
        {"ebit": "20", "total_equity": "80", "borrowings_total": "20"},
        "20",
    ),
    ("T-FRM-10", "FM-10", {"borrowings_total": "20", "total_equity": "80"}, "0.25"),
    (
        "T-FRM-11",
        "FM-11",
        {"current_assets": "100", "current_liabilities": "50"},
        "2",
    ),
    (
        "T-FRM-12",
        "FM-12",
        {"trade_receivables": "10", "revenue": "100", "days_in_period": "365"},
        "36.5",
    ),
    (
        "T-FRM-13",
        "FM-13",
        {"inventories": "10", "cost_of_materials": "100", "days_in_period": "365"},
        "36.5",
    ),
    (
        "T-FRM-14",
        "FM-14",
        {
            "trade_payables": "10",
            "cost_of_materials": "100",
            "days_in_period": "365",
        },
        "36.5",
    ),
    ("T-FRM-15", "FM-15", {"net_worth": "100", "post_issue_shares": "10"}, "10"),
    (
        "T-FRM-16",
        "FM-16",
        {"post_issue_shares": "57282100", "price": "700"},
        "40097470000",
    ),
    ("T-FRM-17", "FM-17", {"price": "100", "eps_diluted": "10"}, "10"),
    ("T-FRM-18", "FM-18", {"price": "100", "nav_per_share": "10"}, "10"),
    (
        "T-FRM-19",
        "FM-19",
        {"market_cap": "100", "borrowings_total": "20", "cash_equivalents": "10"},
        "110",
    ),
    ("T-FRM-20", "FM-20", {"ev": "100", "ebitda": "10"}, "10"),
    (
        "T-FRM-21",
        "FM-21",
        {"price": "10", "fresh_shares": "20", "ofs_shares": "10"},
        "300",
    ),
    ("T-FRM-22", "FM-22", {"ofs_amount": "20", "fresh_issue_amount": "80"}, "20"),
    (
        "T-FRM-23",
        "FM-23",
        {
            "total_size_gross": "100",
            "employee_reservation_shares": "10",
            "employee_discount_per_share": "2",
        },
        "80",
    ),
    (
        "T-FRM-24",
        "FM-24",
        {"public_post_shares": "10", "post_issue_shares": "100"},
        "10",
    ),
    (
        "T-FRM-25",
        "FM-25",
        {
            "existing_holding_shares": "2",
            "proposed_shares": "3",
            "post_issue_shares": "100",
        },
        "5",
    ),
    (
        "T-FRM-26",
        "FM-26",
        {"post_issue_shares": "57282100", "limit_pct": "1"},
        "572820",
    ),
    (
        "T-FRM-27",
        "FM-27",
        {"max_shares": "10", "price": "10", "existing_holding_amount": "20"},
        "80",
    ),
    (
        "T-FRM-28",
        "FM-28",
        {"limit": "100", "existing_exposure": "30", "proposed_amount": "20"},
        "50",
    ),
    (
        "T-FRM-29",
        "FM-29",
        {"limit": "100", "existing_exposure": "30", "proposed_amount": "20"},
        "50",
    ),
    ("T-FRM-31", "FM-31", {"acquisition_price": "100", "stop_loss_pct": "5"}, "95"),
    ("T-FRM-37", "FM-37", {"num_applications": "100", "num_investors": "50"}, "2"),
    (
        "T-FRM-38",
        "FM-38",
        {"employee_discount_per_share": "5", "price": "100"},
        "5",
    ),
    ("T-FRM-39", "FM-39", {"value": "3626.48"}, "3626480000"),
]


@pytest.mark.parametrize(
    ("case_id", "formula", "inputs", "expected"),
    CATALOGUE_CASES,
)
def test_catalogue(case_id: str, formula: str, inputs: dict[str, str], expected: str) -> None:
    result = evaluate(formula, facts(**inputs), unit="million" if formula == "FM-39" else None)
    assert result.status == "OK", case_id
    assert result.value == Decimal(expected), case_id
    assert result.lineage == tuple(inputs), case_id


_GUARD_CASES = {formula: inputs for _, formula, inputs, _ in CATALOGUE_CASES}
_GUARD_CASES.update(
    {
        "FM-30": {"issuer": "10", "annual": "20"},
        "FM-32": {"anchor_total_amount": "100", "allocation": "20"},
        "FM-33": {"anchor_total_amount": "100", "allocation": "100"},
        "FM-34": {},
        "FM-35": {},
        "FM-36": {"shares_freed": "50", "post_issue_shares": "100"},
    }
)


@pytest.mark.parametrize(
    "formula",
    [formula for formula in sorted(FORMULA_REGISTRY) if int(formula[3:]) < 40],
)
def test_catalogue_rejects_incompatible_and_missing_inputs(formula: str) -> None:
    clean = facts(**_GUARD_CASES[formula])
    opts = cast(
        dict[str, dict[str, Any]],
        {
            "FM-32": {"k": 1},
            "FM-33": {
                "categories": {"allocation": "SYNTHETIC"},
                "target_category": "SYNTHETIC",
            },
            "FM-34": {"dates": {"anchor_allotment_date": date(2026, 9, 30)}},
            "FM-35": {"dates": {"anchor_allotment_date": date(2026, 9, 30)}},
            "FM-39": {"unit": "crore"},
        },
    ).get(formula, {})
    assert evaluate(formula, clean, **opts).status == "OK"
    if not clean:
        missing = evaluate(formula, clean)
        assert (missing.status, missing.reason) == (
            "BLOCKED",
            "MISSING_INPUT:anchor_allotment_date",
        )
        return
    first = next(iter(clean))
    missing_inputs = {key: value for key, value in clean.items() if key != first}
    if formula == "FM-30":
        missing = evaluate(formula, {})
        assert (missing.status, missing.reason) == ("BLOCKED", "ALL_LIMITS_BLOCKED")
    elif formula == "FM-15":
        # NAV requests the historical share count when the post-issue count is absent.
        missing = evaluate(formula, missing_inputs, **opts)
        assert (missing.status, missing.reason) == (
            "BLOCKED",
            "MISSING_INPUT:net_worth",
        )
    else:
        missing = evaluate(formula, missing_inputs, **opts)
        assert (missing.status, missing.reason) == ("BLOCKED", f"MISSING_INPUT:{first}")
    assert first not in missing.lineage
    per_share = {
        "price",
        "eps_diluted",
        "nav_per_share",
        "employee_discount_per_share",
        "acquisition_price",
    }
    wrong_unit = "INR" if first in per_share else "INR_PER_SHARE"
    variants: list[tuple[dict[str, Any], str]] = [({"unit": wrong_unit}, "UNIT_MISMATCH")]
    if len(clean) > 1:
        variants.extend(
            [
                ({"period_kind": "STUB"}, "NON_COMPARABLE_PERIOD"),
                ({"scope": "STANDALONE"}, "BASIS_MISMATCH"),
            ]
        )
    for changes, reason in variants:
        mixed = {**clean, first: replace(clean[first], **changes)}
        result = evaluate(formula, mixed, **opts)
        assert (result.status, result.reason) == ("BLOCKED", reason)
        assert result.value is None
        assert first in result.lineage


def test_tonbo_rupees_and_crore() -> None:
    result = evaluate("FM-16", facts(post_issue_shares="57282100", price="700"))
    assert isinstance(result.value, Decimal)
    assert result.value / Decimal("10000000") == Decimal("4009.747")


def test_guard_blocks_number() -> None:
    result = evaluate("FM-01", facts(rev="100", rev_prior="0"))
    assert result.status == "BLOCKED"
    assert result.value is None
    assert result.reason == "DENOM_NONPOSITIVE"


def test_t_frm_30_minimum_limit() -> None:
    assert evaluate("FM-30", facts(issuer="50", annual="80", cme="100")).value == 50


def test_t_frm_32_top_five() -> None:
    values = {
        "anchor_total_amount": "100",
        "a": "30",
        "b": "20",
        "c": "20",
        "d": "10",
        "e": "10",
        "f": "10",
    }
    assert evaluate("FM-32", facts(**values), k=5).value == 90


def test_t_frm_33_category_share() -> None:
    result = evaluate(
        "FM-33",
        facts(anchor_total_amount="100", a="30", b="70"),
        categories={"a": "MF", "b": "FPI"},
        target_category="FPI",
    )
    assert result.value == 70


def test_t_frm_34_lock_one() -> None:
    assert evaluate("FM-34", {}, dates={"anchor_allotment_date": date(2026, 10, 14)}).value == date(
        2026, 11, 13
    )


def test_t_frm_35_lock_two() -> None:
    assert evaluate("FM-35", {}, dates={"anchor_allotment_date": date(2026, 10, 14)}).value == date(
        2027, 1, 12
    )


def test_t_frm_36_supply_freed() -> None:
    assert evaluate("FM-36", facts(shares_freed="10", post_issue_shares="100")).value == 10
