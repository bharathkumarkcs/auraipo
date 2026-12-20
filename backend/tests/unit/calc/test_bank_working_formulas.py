from __future__ import annotations

import re
from decimal import Decimal, localcontext
from pathlib import Path

import pytest
from app.calc.engine import FORMULA_REGISTRY, Fact, evaluate
from app.outputs.excel import MetricSpec, SourceInput, build_workbook, save_workbook
from app.outputs.twin import verify_workbook


def _facts(**values: str) -> dict[str, Fact]:
    return {
        key: Fact(Decimal(value), f"synthetic:{key}", period_kind="STATIC")
        for key, value in values.items()
    }


@pytest.mark.parametrize("number", range(40, 64))
def test_category_split_formulas_hand_calculated(number: int) -> None:
    formula_id = f"FM-{number}"
    expression = FORMULA_REGISTRY[formula_id].expression
    inputs = {
        "issue_shares": "100",
        "allocation_qib_pct": "10",
        "allocation_anchor_qib_pct": "10",
        "allocation_nii_band_1_pct": "10",
        "allocation_nii_band_2_pct": "10",
        "allocation_retail_pct": "10",
        "allocation_employee_pct": "10",
        "price_upper": "20",
        "price_lower": "15",
    }

    # 100 shares * 10% = 10 shares; amount is 10 * price (20 upper, 15 lower).
    expected = Decimal("10")
    if "*price_" in expression:
        expected *= Decimal("20") if "price_upper" in expression else Decimal("15")
    result = evaluate(formula_id, _facts(**inputs))
    assert (result.status, result.value) == ("OK", expected)


@pytest.mark.parametrize(
    "formula_id, values, expected",
    [
        ("FM-64", {"issue_size": "1000", "anchor_amount": "200"}, Decimal("800")),
        (
            "FM-65",
            {"proposal_amount": "120", "issue_size": "1000", "anchor_amount": "200"},
            Decimal("15"),
        ),
        ("FM-66", {"applications": "2", "shares_per_application": "5"}, Decimal("10")),
        (
            "FM-67",
            {"applications": "2", "shares_per_application": "5", "issue_price": "20"},
            Decimal("200"),
        ),
        (
            "FM-68",
            {"proposal_amount": "120", "post_issue_shares": "1000", "face_value": "1"},
            Decimal("12"),
        ),
        (
            "FM-69",
            {
                "proposal_amount": "120",
                "post_issue_shares": "1000",
                "issue_price": "20",
            },
            Decimal("0.6"),
        ),
        (
            "FM-70",
            {"application_shares": "100", "oversubscription_multiple": "10"},
            Decimal("10"),
        ),
        (
            "FM-71",
            {"proposal_amount": "120", "funding_rate_pct": "10", "blocked_days": "30"},
            Decimal("36000") / Decimal("36500"),
        ),
        (
            "FM-72",
            {"proposal_amount": "120", "fd_rate_pct": "5", "blocked_days": "30"},
            Decimal("18000") / Decimal("36500"),
        ),
        ("FM-73", {"listing_price": "25", "issue_price": "20"}, Decimal("5")),
        (
            "FM-74",
            {"allotted_shares": "10", "listing_price": "25", "issue_price": "20"},
            Decimal("50"),
        ),
        (
            "FM-75",
            {
                "allotted_shares": "10",
                "listing_price": "25",
                "issue_price": "20",
                "funding_cost": "1",
            },
            Decimal("49"),
        ),
        (
            "FM-76",
            {
                "allotted_shares": "10",
                "listing_price": "25",
                "issue_price": "20",
                "funding_cost": "1",
                "proposal_amount": "120",
                "blocked_days": "30",
            },
            Decimal("49") / Decimal("120") * Decimal("365") / Decimal("30") * Decimal("100"),
        ),
    ],
)
def test_full_book_application_allotment_cost_and_return_formulas(
    formula_id: str, values: dict[str, str], expected: Decimal
) -> None:
    # Hand arithmetic: full book=1000-200; issue/application amounts multiply shares by price;
    # funding cost = principal * annual percentage * blocked days / 36500.
    if formula_id in {"FM-71", "FM-72", "FM-76"}:
        with localcontext() as context:
            context.prec = 50
            if formula_id == "FM-71":
                expected = Decimal("120") * Decimal("10") * Decimal("30") / Decimal("36500")
            elif formula_id == "FM-72":
                expected = Decimal("120") * Decimal("5") * Decimal("30") / Decimal("36500")
            else:
                expected = (
                    Decimal("49") / Decimal("120") * Decimal("365") / Decimal("30") * Decimal("100")
                )
    result = evaluate(formula_id, _facts(**values))
    assert (result.status, result.value) == ("OK", expected)
    if formula_id in {"FM-70", "FM-71", "FM-72", "FM-73", "FM-74", "FM-75", "FM-76"}:
        assert "REVIEWER_ASSUMPTION" in " ".join(result.flags)


@pytest.mark.parametrize("number", range(40, 77))
def test_each_new_formula_blocks_when_an_input_is_missing(number: int) -> None:
    formula_id = f"FM-{number}"
    names = re.findall(r"[a-z][a-z0-9_]*", FORMULA_REGISTRY[formula_id].expression)
    inputs = _facts(**dict.fromkeys(names, "10"))
    missing = names[0]
    inputs.pop(missing)

    result = evaluate(formula_id, inputs)

    assert result.status == "BLOCKED"
    assert f"MISSING_INPUT:{missing}" == result.reason


def test_excel_formula_twin_recomputes_category_amount(tmp_path: Path) -> None:
    sources = (
        SourceInput("shares", Decimal("100"), "SYNTHETIC.pdf", 0, "1", "A1"),
        SourceInput("allocation", Decimal("10"), "SYNTHETIC.pdf", 0, "1", "A2"),
        SourceInput("upper", Decimal("20"), "SYNTHETIC.pdf", 0, "1", "A3"),
    )
    build = build_workbook(
        sources,
        (
            MetricSpec(
                "qib_upper_amount",
                "FM-41",
                {
                    "issue_shares": "shares",
                    "allocation_qib_pct": "allocation",
                    "price_upper": "upper",
                },
                "Summary",
            ),
        ),
    )
    path = tmp_path / "bank-working.xlsx"
    save_workbook(build, path)

    result = verify_workbook(path, build)

    assert result.status == "PASS"
    assert build.expected["qib_upper_amount"] == Decimal("200")
