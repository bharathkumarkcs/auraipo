"""SYNTHETIC comparability and dimension regressions."""

from decimal import Decimal

import pytest
from app.calc.engine import Fact, evaluate


def test_market_cap_accepts_share_count_and_per_share_price() -> None:
    result = evaluate(
        "FM-16",
        {
            "post_issue_shares": Fact(Decimal(10), "SYNTHETIC.shares", unit="SHARES"),
            "price": Fact(Decimal(5), "SYNTHETIC.price", unit="INR_PER_SHARE"),
        },
    )
    assert result.status == "OK"
    assert result.value == Decimal(50)


def test_pat_margin_accepts_matching_financial_period_and_scope() -> None:
    result = evaluate(
        "FM-04",
        {
            "pat": Fact(Decimal(50), "SYNTHETIC.pat", unit="INR"),
            "revenue": Fact(Decimal(500), "SYNTHETIC.revenue", unit="INR"),
        },
    )
    assert result.status == "OK"
    assert result.value == Decimal(10)


def test_margin_rejects_financials_from_different_full_years() -> None:
    result = evaluate(
        "FM-04",
        {
            "pat": Fact(Decimal(25), "SYNTHETIC.pat", period_key="FY25"),
            "revenue": Fact(Decimal(500), "SYNTHETIC.revenue", period_key="FY26"),
        },
    )
    assert (result.status, result.reason) == ("BLOCKED", "NON_COMPARABLE_PERIOD")
    assert result.lineage == ("pat", "revenue")


def test_conflicted_operand_reports_its_state_before_comparability() -> None:
    result = evaluate(
        "FM-04",
        {
            "pat": Fact(Decimal(25), "SYNTHETIC.pat", period_kind="STUB", state="CONFLICT"),
            "revenue": Fact(Decimal(500), "SYNTHETIC.revenue"),
        },
    )
    assert (result.status, result.reason) == ("BLOCKED", "CONFLICT")


def test_catalogue_rejects_unknown_formula_id() -> None:
    with pytest.raises(ValueError, match="Unknown formula"):
        evaluate("FM-UNKNOWN", {})


def test_nonfinite_fact_is_invalid() -> None:
    with pytest.raises(TypeError, match="finite Decimal"):
        Fact(Decimal("NaN"), "SYNTHETIC.invalid")


def test_anchor_concentration_requires_a_supported_top_k() -> None:
    facts = {"anchor_total_amount": Fact(Decimal(100), "SYNTHETIC.anchor")}
    with pytest.raises(ValueError, match="k must"):
        evaluate("FM-32", facts, k=2)


def test_anchor_category_requires_category_mapping() -> None:
    facts = {"anchor_total_amount": Fact(Decimal(100), "SYNTHETIC.anchor")}
    result = evaluate("FM-33", facts)
    assert (result.status, result.reason) == ("BLOCKED", "MISSING_INPUT:categories")
