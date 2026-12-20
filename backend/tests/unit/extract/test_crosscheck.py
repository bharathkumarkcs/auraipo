"""SYNTHETIC cross-section identities; values never come from a bank pack."""

from datetime import date
from decimal import Decimal

from app.extract.crosscheck import (
    CrossValue,
    check_cross_sections,
    failing_terms,
    values_from_candidates,
)

PERIOD = date(2025, 3, 31)


def _v(key: str, value: str, scope: str = "consolidated") -> CrossValue:
    return CrossValue(key, Decimal(value), PERIOD, scope)


def test_all_cross_section_checks_pass_on_consistent_values() -> None:
    values = [
        _v("fin.pat", "100"),
        _v("fin.weighted_avg_shares", "10"),
        _v("fin.eps_basic", "10"),
        _v("fin.net_worth", "500"),
        _v("ratio.ronw_disclosed", "20"),
        _v("cap.pre_issue_shares", "10"),
        _v("ratio.nav_per_share_disclosed", "50"),
        _v("issue.fresh_issue_amount", "300"),
        _v("issue.ofs_amount", "700"),
        _v("issue.total_size_gross", "1000"),
    ]
    results = check_cross_sections(values)
    assert all(result.status == "PASS" for result in results)
    assert len(results) == 7
    assert not failing_terms(results)


def test_missing_terms_skip_and_mixed_scope_fails() -> None:
    values = [_v("fin.pat", "100"), _v("fin.eps_basic", "10", "standalone")]
    results = check_cross_sections(values)
    assert next(r for r in results if r.identity == "entity scope").status == "FAIL"
    assert (
        next(r for r in results if r.identity == "PAT / weighted shares = EPS").status == "SKIPPED"
    )
    assert ("fin.pat", PERIOD, "consolidated") in failing_terms(results)


def test_scale_sign_and_exact_issue_failure() -> None:
    values = [
        _v("issue.fresh_issue_amount", "-300"),
        _v("issue.ofs_amount", "700"),
        _v("issue.total_size_gross", "1000000"),
    ]
    results = check_cross_sections(values)
    assert next(r for r in results if r.identity == "issue parts = total").status == "FAIL"
    assert next(r for r in results if r.identity == "scale bounds").status == "FAIL"
    assert next(r for r in results if r.identity == "sign bounds").status == "FAIL"
    assert ("issue.total_size_gross", PERIOD, "consolidated") in failing_terms(results)


def test_candidate_adapter_scales_money_but_not_per_share() -> None:
    from dataclasses import dataclass

    @dataclass(frozen=True)
    class SyntheticCandidate:
        field_key: str
        value_decimal: Decimal | None
        period_end: date | None
        scope: str | None
        unit_scale: int | None
        status: str = "FOUND"

    values = values_from_candidates(
        [
            SyntheticCandidate("fin.pat", Decimal("100"), PERIOD, "consolidated", 1_000_000),
            SyntheticCandidate(
                "fin.weighted_avg_shares", Decimal("10"), PERIOD, "consolidated", 1_000_000
            ),
            SyntheticCandidate("fin.eps_basic", Decimal("10"), PERIOD, "consolidated", 1_000_000),
            SyntheticCandidate("fin.net_worth", None, PERIOD, "consolidated", 1_000_000, "NIL"),
        ]
    )
    assert {value.key: value.value for value in values} == {
        "fin.pat": Decimal("100000000"),
        "fin.weighted_avg_shares": Decimal("10000000"),
        "fin.eps_basic": Decimal("10"),
    }
    assert (
        next(
            r for r in check_cross_sections(values) if r.identity == "PAT / weighted shares = EPS"
        ).status
        == "PASS"
    )


def test_missing_financial_scope_skips_entity_lock() -> None:
    values = [_v("fin.pat", "100"), CrossValue("fin.net_worth", Decimal(500), PERIOD, None)]
    result = next(r for r in check_cross_sections(values) if r.identity == "entity scope")
    assert result.status == "SKIPPED"


def test_scale_bounds_find_thousandfold_eps_gap() -> None:
    values = [
        _v("fin.pat", "100000"),
        _v("fin.weighted_avg_shares", "10"),
        _v("fin.eps_basic", "10"),
    ]
    result = next(r for r in check_cross_sections(values) if r.identity == "scale bounds")
    assert result.status == "FAIL"
    assert result.left == Decimal(1000)
