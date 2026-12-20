"""Hand-computed Decimal tests for every formula FM-01 through FM-39 (T2 / P10.2)."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

import pytest
from app.calc.engine import FORMULA_REGISTRY, Fact, evaluate

_D = date(2026, 3, 31)


def _f(val: str, eid: str = "SYNTHETIC.ev", *, as_on: date | None = None) -> Fact:
    return Fact(Decimal(val), eid, as_on_date=as_on)


@pytest.mark.unit
@pytest.mark.parametrize(
    ("formula_id", "inputs", "kwargs", "expected"),
    [
        ("FM-01", {"rev": _f("125"), "rev_prior": _f("100")}, {}, Decimal("25")),
        (
            "FM-02",
            {
                "pbt": _f("100"),
                "finance_costs": _f("20"),
                "depreciation_amortisation": _f("30"),
                "other_income": _f("10"),
            },
            {},
            Decimal("140"),
        ),
        ("FM-03", {"ebitda": _f("140"), "revenue": _f("700")}, {}, Decimal("20")),
        ("FM-04", {"pat": _f("70"), "revenue": _f("700")}, {}, Decimal("10")),
        ("FM-05", {"pat": _f("30"), "pat_prior": _f("-20")}, {}, Decimal("250")),
        ("FM-06", {"pbt": _f("100"), "finance_costs": _f("25")}, {}, Decimal("125")),
        ("FM-07", {"ebit": _f("125"), "finance_costs": _f("25")}, {}, Decimal("5")),
        (
            "FM-08",
            {"pat": _f("90"), "net_worth": _f("500"), "net_worth_prior": _f("400")},
            {},
            Decimal("20"),
        ),
        (
            "FM-09",
            {
                "ebit": _f("120"),
                "total_equity": _f("400"),
                "borrowings_total": _f("200"),
            },
            {},
            Decimal("20"),
        ),
        (
            "FM-10",
            {"borrowings_total": _f("200"), "total_equity": _f("400")},
            {},
            Decimal("0.5"),
        ),
        (
            "FM-11",
            {"current_assets": _f("300"), "current_liabilities": _f("150")},
            {},
            Decimal("2"),
        ),
        (
            "FM-12",
            {
                "trade_receivables": _f("73"),
                "revenue": _f("365"),
                "days_in_period": _f("365"),
            },
            {},
            Decimal("73"),
        ),
        (
            "FM-13",
            {
                "inventories": _f("50"),
                "cost_of_materials": _f("250"),
                "days_in_period": _f("365"),
            },
            {},
            Decimal("73"),
        ),
        (
            "FM-14",
            {
                "trade_payables": _f("100"),
                "cost_of_materials": _f("250"),
                "days_in_period": _f("365"),
            },
            {},
            Decimal("146"),
        ),
        (
            "FM-15",
            {"net_worth": _f("1000000"), "post_issue_shares": _f("10000")},
            {},
            Decimal("100"),
        ),
        (
            "FM-16",
            {"post_issue_shares": _f("10000"), "price": _f("250")},
            {},
            Decimal("2500000"),
        ),
        ("FM-17", {"price": _f("250"), "eps_diluted": _f("10")}, {}, Decimal("25")),
        ("FM-18", {"price": _f("250"), "nav_per_share": _f("50")}, {}, Decimal("5")),
        (
            "FM-19",
            {
                "market_cap": _f("2500000", as_on=_D),
                "borrowings_total": _f("300000", as_on=_D),
                "cash_equivalents": _f("100000", as_on=_D),
            },
            {},
            Decimal("2700000"),
        ),
        ("FM-20", {"ev": _f("2700000"), "ebitda": _f("270000")}, {}, Decimal("10")),
        (
            "FM-21",
            {"price": _f("200"), "fresh_shares": _f("1000"), "ofs_shares": _f("500")},
            {},
            Decimal("300000"),
        ),
        (
            "FM-22",
            {"ofs_amount": _f("100"), "fresh_issue_amount": _f("300")},
            {},
            Decimal("25"),
        ),
        (
            "FM-23",
            {
                "total_size_gross": _f("1000000"),
                "employee_reservation_shares": _f("1000"),
                "employee_discount_per_share": _f("15"),
            },
            {},
            Decimal("985000"),
        ),
        (
            "FM-24",
            {"public_post_shares": _f("250000"), "post_issue_shares": _f("1000000")},
            {},
            Decimal("25"),
        ),
        (
            "FM-25",
            {
                "existing_holding_shares": _f("5000"),
                "proposed_shares": _f("4000"),
                "post_issue_shares": _f("1000000"),
            },
            {},
            Decimal("0.9"),
        ),
        (
            "FM-26",
            {"post_issue_shares": _f("1005"), "limit_pct": _f("1")},
            {},
            Decimal("10"),
        ),
        (
            "FM-27",
            {
                "max_shares": _f("9"),
                "price": _f("200"),
                "existing_holding_amount": _f("500"),
            },
            {},
            Decimal("1300"),
        ),
        (
            "FM-28",
            {
                "limit": _f("1000", as_on=_D),
                "existing_exposure": _f("400", as_on=_D),
                "proposed_amount": _f("250", as_on=_D),
            },
            {},
            Decimal("350"),
        ),
        (
            "FM-29",
            {
                "limit": _f("1000", as_on=_D),
                "existing_exposure": _f("400", as_on=_D),
                "proposed_amount": _f("250", as_on=_D),
            },
            {},
            Decimal("65"),
        ),
        ("FM-30", {"a": _f("500"), "b": _f("300"), "c": _f("700")}, {}, Decimal("300")),
        (
            "FM-31",
            {"acquisition_price": _f("200"), "stop_loss_pct": _f("5")},
            {},
            Decimal("190"),
        ),
        (
            "FM-32",
            {
                "anchor_total_amount": _f("100"),
                "inv1": _f("40"),
                "inv2": _f("35"),
                "inv3": _f("25"),
            },
            {"k": 1},
            Decimal("40"),
        ),
        (
            "FM-33",
            {
                "anchor_total_amount": _f("100"),
                "inv1": _f("40"),
                "inv2": _f("35"),
                "inv3": _f("25"),
            },
            {
                "categories": {"inv1": "MF", "inv2": "FPI", "inv3": "MF"},
                "target_category": "MF",
            },
            Decimal("65"),
        ),
        (
            "FM-34",
            {},
            {"dates": {"anchor_allotment_date": date(2026, 10, 20)}},
            date(2026, 11, 19),
        ),
        (
            "FM-35",
            {},
            {"dates": {"anchor_allotment_date": date(2026, 10, 20)}},
            date(2027, 1, 18),
        ),
        (
            "FM-36",
            {"shares_freed": _f("50000"), "post_issue_shares": _f("1000000")},
            {},
            Decimal("5"),
        ),
        (
            "FM-37",
            {"num_applications": _f("15"), "num_investors": _f("10")},
            {},
            Decimal("1.5"),
        ),
        (
            "FM-38",
            {"employee_discount_per_share": _f("15"), "price": _f("300")},
            {},
            Decimal("5"),
        ),
        ("FM-39", {"value": _f("12.5")}, {"unit": "crore"}, Decimal("125000000")),
    ],
)
def test_every_fm_formula_matches_hand_computed_decimal(
    formula_id: str,
    inputs: dict[str, Fact],
    kwargs: dict[str, object],
    expected: Decimal | date,
) -> None:
    result = evaluate(formula_id, inputs, **kwargs)  # type: ignore[arg-type]
    assert result.status == "OK"
    assert result.value == expected


@pytest.mark.unit
def test_all_registered_formulas_are_in_the_hand_calculation_catalogue() -> None:
    expected_ids = {f"FM-{i:02d}" for i in range(1, 77)}
    assert set(FORMULA_REGISTRY) == expected_ids
