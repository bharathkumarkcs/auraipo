"""Annex H formula guards and boundary regressions (hand written expectations)."""

from datetime import date
from decimal import Decimal

import pytest
from app.calc.engine import FORMULA_REGISTRY, Fact, evaluate


def f(**values: str) -> dict[str, Fact]:
    return {
        key: Fact(Decimal(value), key, as_on_date=date(2026, 9, 30))
        for key, value in values.items()
    }


@pytest.mark.parametrize("number", range(1, 40), ids=lambda n: f"T-FRM-{n + 39:02}")
def test_missing_inputs_block(number: int) -> None:
    result = evaluate(f"FM-{number:02}", {})
    assert result.status == "BLOCKED"
    assert result.value is None


@pytest.mark.parametrize(
    ("case_id", "formula", "values", "reason"),
    [
        ("T-FRM-79", "FM-01", {"rev": "10", "rev_prior": "0"}, "DENOM_NONPOSITIVE"),
        ("T-FRM-80", "FM-03", {"ebitda": "1", "revenue": "0"}, "DENOM_NONPOSITIVE"),
        ("T-FRM-81", "FM-04", {"pat": "1", "revenue": "-1"}, "DENOM_NONPOSITIVE"),
        ("T-FRM-82", "FM-05", {"pat": "1", "pat_prior": "0"}, "DENOM_NONPOSITIVE"),
        ("T-FRM-83", "FM-07", {"ebit": "1", "finance_costs": "0"}, "DENOM_NONPOSITIVE"),
        (
            "T-FRM-84",
            "FM-10",
            {"borrowings_total": "1", "total_equity": "0"},
            "DENOM_NONPOSITIVE",
        ),
        (
            "T-FRM-85",
            "FM-11",
            {"current_assets": "1", "current_liabilities": "0"},
            "DENOM_NONPOSITIVE",
        ),
        ("T-FRM-86", "FM-17", {"price": "1", "eps_diluted": "0"}, "DENOM_NONPOSITIVE"),
        ("T-FRM-87", "FM-20", {"ev": "1", "ebitda": "0"}, "DENOM_NONPOSITIVE"),
        (
            "T-FRM-88",
            "FM-29",
            {"limit": "0", "existing_exposure": "1", "proposed_amount": "1"},
            "DENOM_NONPOSITIVE",
        ),
        ("T-FRM-89", "FM-39", {"value": "1"}, "UNIT_UNKNOWN"),
    ],
)
def test_guards(case_id: str, formula: str, values: dict[str, str], reason: str) -> None:
    result = evaluate(formula, f(**values))
    assert result.reason == reason, case_id
    assert result.value is None, case_id


@pytest.mark.parametrize(
    ("case_id", "change", "reason"),
    [
        ("T-FRM-90", {"rev": {"period_kind": "STUB"}}, "NON_COMPARABLE_PERIOD"),
        ("T-FRM-91", {"rev_prior": {"period_kind": "STUB"}}, "NON_COMPARABLE_PERIOD"),
        ("T-FRM-92", {"rev": {"basis": "REPORTED"}}, "BASIS_MISMATCH"),
        ("T-FRM-93", {"rev_prior": {"basis": "REPORTED"}}, "BASIS_MISMATCH"),
        ("T-FRM-94", {"rev": {"scope": "STANDALONE"}}, "BASIS_MISMATCH"),
        ("T-FRM-95", {"rev_prior": {"scope": "STANDALONE"}}, "BASIS_MISMATCH"),
        ("T-FRM-96", {"rev": {"currency": "USD"}}, "UNIT_MISMATCH"),
        ("T-FRM-97", {"rev_prior": {"currency": "USD"}}, "UNIT_MISMATCH"),
        ("T-FRM-98", {"rev": {"unit": "CRORE"}}, "UNIT_MISMATCH"),
        ("T-FRM-99", {"rev_prior": {"unit": "CRORE"}}, "UNIT_MISMATCH"),
    ],
)
def test_comparability(case_id: str, change: dict[str, dict[str, str]], reason: str) -> None:
    facts = {
        "rev": Fact(Decimal(120), "rev"),
        "rev_prior": Fact(Decimal(100), "rev_prior"),
    }
    for key, properties in change.items():
        prior = facts[key]
        facts[key] = Fact(
            prior.value,
            prior.evidence_id,
            period_kind=properties.get("period_kind", prior.period_kind),
            basis=properties.get("basis", prior.basis),
            scope=properties.get("scope", prior.scope),
            currency=properties.get("currency", prior.currency),
            unit=properties.get("unit", prior.unit),
        )
    assert evaluate("FM-01", facts).reason == reason, case_id


@pytest.mark.parametrize(
    ("case_id", "formula", "values", "expected"),
    [
        (
            "T-FRM-100",
            "FM-01",
            {"rev": "100000000000000000001", "rev_prior": "100000000000000000000"},
            "0.000000000000000001",
        ),
        (
            "T-FRM-101",
            "FM-02",
            {
                "pbt": "-5",
                "finance_costs": "2",
                "depreciation_amortisation": "1",
                "other_income": "1",
            },
            "-3",
        ),
        ("T-FRM-102", "FM-05", {"pat": "5", "pat_prior": "-5"}, "200"),
        (
            "T-FRM-103",
            "FM-09",
            {"ebit": "-5", "total_equity": "10", "borrowings_total": "10"},
            "-25",
        ),
        (
            "T-FRM-104",
            "FM-16",
            {"post_issue_shares": "1000000000000000000", "price": "1000"},
            "1000000000000000000000",
        ),
        (
            "T-FRM-105",
            "FM-23",
            {
                "total_size_gross": "100",
                "employee_reservation_shares": "10",
                "employee_discount_per_share": "3",
            },
            "70",
        ),
        ("T-FRM-106", "FM-26", {"post_issue_shares": "100", "limit_pct": "1"}, "0"),
        (
            "T-FRM-107",
            "FM-27",
            {"max_shares": "1", "price": "10", "existing_holding_amount": "20"},
            "0",
        ),
        (
            "T-FRM-108",
            "FM-28",
            {"limit": "100", "existing_exposure": "120", "proposed_amount": "1"},
            "-21",
        ),
        ("T-FRM-109", "FM-39", {"value": "3.62648"}, "36264800"),
    ],
)
def test_large_and_negative(
    case_id: str, formula: str, values: dict[str, str], expected: str
) -> None:
    result = evaluate(formula, f(**values), unit="crore" if formula == "FM-39" else None)
    assert result.value == Decimal(expected), case_id


def test_t_frm_110_non_strict_share_cap() -> None:
    assert evaluate("FM-26", f(post_issue_shares="100", limit_pct="1"), strict=False).value == 1


def test_t_frm_111_ebitda_includes_other_income() -> None:
    result = evaluate(
        "FM-02",
        f(pbt="10", finance_costs="2", depreciation_amortisation="3", other_income="1"),
        ebitda_definition="INCL_OTHER_INCOME",
    )
    assert result.value == 16
    assert result.flags == ("EBITDA_INCL_OTHER_INCOME",)


def test_t_frm_112_roe_closing_basis() -> None:
    result = evaluate("FM-08", f(pat="10", net_worth="100"))
    assert result.value == 10
    assert result.flags == ("CLOSING_BASIS",)


def test_t_frm_113_sign_change_flag() -> None:
    assert evaluate("FM-05", f(pat="5", pat_prior="-5")).flags == ("SIGN_CHANGE",)


def test_t_frm_114_fm30_partial() -> None:
    inputs = {
        "issuer": Fact(Decimal(500), "issuer"),
        "cme": Fact(Decimal(1000), "cme", state="STALE"),
    }
    result = evaluate("FM-30", inputs)
    assert (result.status, result.value, result.reason) == (
        "PARTIAL",
        Decimal(500),
        "cme",
    )


def test_t_frm_115_date_mismatch() -> None:
    inputs = {
        key: Fact(Decimal(10), key, as_on_date=date(2026, 1, day))
        for key, day in (
            ("market_cap", 1),
            ("borrowings_total", 1),
            ("cash_equivalents", 2),
        )
    }
    assert evaluate("FM-19", inputs).reason == "DATE_MISMATCH"


def test_t_frm_116_anchor_top_one() -> None:
    result = evaluate("FM-32", f(anchor_total_amount="100", a="60", b="40"), k=1)
    assert result.value == 60


def test_t_frm_117_anchor_category() -> None:
    result = evaluate(
        "FM-33",
        f(anchor_total_amount="100", a="60", b="40"),
        categories={"a": "MF", "b": "FPI"},
        target_category="MF",
    )
    assert result.value == 60


def test_t_frm_118_anchor_lock_one() -> None:
    assert evaluate("FM-34", {}, dates={"anchor_allotment_date": date(2026, 10, 14)}).value == date(
        2026, 11, 13
    )


def test_t_frm_119_anchor_lock_two() -> None:
    assert evaluate("FM-35", {}, dates={"anchor_allotment_date": date(2026, 10, 14)}).value == date(
        2027, 1, 12
    )


def test_t_frm_120_supply_freed() -> None:
    assert evaluate("FM-36", f(shares_freed="10", post_issue_shares="100")).value == 10


def test_registry_contains_exact_annex_b_ids() -> None:
    assert set(FORMULA_REGISTRY) == {f"FM-{number:02}" for number in range(1, 77)}
    assert all(
        item.version == ("annex-b-1" if int(item.formula_id[3:]) < 40 else "annex-b-2")
        for item in FORMULA_REGISTRY.values()
    )


def test_exposure_date_must_be_known() -> None:
    inputs = {
        key: Fact(Decimal(value), key)
        for key, value in (
            ("limit", "100"),
            ("existing_exposure", "10"),
            ("proposed_amount", "10"),
        )
    }
    assert evaluate("FM-28", inputs).reason == "DATE_MISMATCH"
