"""Without a chosen period, calculations use the latest full year, matched by date."""

from __future__ import annotations

from decimal import Decimal

import pytest
from app.api.routes_calculations import _pick_fact, default_calc_period
from app.workflow.deal_access import AcceptedFactRecord


def _rec(key: str, period: str, value: str = "1") -> AcceptedFactRecord:
    kind = period.split(":", 1)[0] if ":" in period else "STATIC"
    return AcceptedFactRecord(
        accepted_value_id=f"{key}|{period}", candidate_id="c", field_key=key, period_key=period,
        value_decimal=Decimal(value), value_text=None, unit_canonical="INR", basis="RESTATED",
        scope="CONSOLIDATED", document_id=None, file_name="f", pdf_page_index=1,
        printed_page_label="1", source_cell="c", as_on_date=None, state="ACCEPTED",
        period_kind=kind,
    )  # fmt: skip


_RECORDS = [
    _rec("fin.pat", "FULL_YEAR:2025-03-31", "10"),
    _rec("fin.pat", "FULL_YEAR:2026-03-31", "20"),
    _rec("fin.revenue_from_operations", "FULL_YEAR:2026-03-31", "200"),
    # a quarter column wrongly labelled as a full year must not win
    _rec("fin.pat", "FULL_YEAR:2026-06-30", "-5"),
    _rec("fin.pat", "STUB:2026-06-30", "-5"),
    _rec("bs.total_equity", "POINT:2026-03-31", "500"),
    _rec("bs.total_equity", "UNKNOWN:2026-03-31", "500"),
    _rec("bs.total_equity", "POINT:2026-06-30", "490"),
]


@pytest.mark.unit
def test_default_period_is_the_latest_year_end_in_the_usual_month() -> None:
    assert default_calc_period(_RECORDS) == "FULL_YEAR:2026-03-31"
    assert default_calc_period([_rec("bs.total_equity", "POINT:2026-03-31")]) is None


@pytest.mark.unit
def test_pick_fact_matches_balance_sheet_items_by_date() -> None:
    period = "FULL_YEAR:2026-03-31"
    pat = _pick_fact(_RECORDS, ("fin.pat",), period)
    equity = _pick_fact(_RECORDS, ("bs.total_equity",), period)
    assert pat is not None and pat.value_decimal == Decimal("20")
    assert equity is not None and equity.period_key == "POINT:2026-03-31"


@pytest.mark.unit
def test_pick_fact_without_a_dated_match_avoids_quarter_figures() -> None:
    records = [
        _rec("fin.pat", "FULL_YEAR:2025-03-31", "10"),
        _rec("fin.pat", "STUB:2026-06-30"),
    ]
    chosen = _pick_fact(records, ("fin.pat",), "STATIC")
    assert chosen is not None and chosen.period_key == "FULL_YEAR:2025-03-31"


@pytest.mark.unit
def test_pick_fact_accepts_other_period_labels() -> None:
    chosen = _pick_fact([_rec("revenue", "FY25", "500")], ("revenue",), "STATIC")
    assert chosen is not None and chosen.value_decimal == Decimal("500")


@pytest.mark.unit
def test_price_to_nav_uses_the_disclosed_nav_for_the_same_date() -> None:
    from app.api.routes_calculations import _OPERAND_KEYS

    records = [
        _rec("ratio.nav_per_share_disclosed", "POINT:2026-06-30", "94.01"),
        _rec("ratio.nav_per_share_disclosed", "POINT:2026-03-31", "96.57"),
    ]
    chosen = _pick_fact(records, _OPERAND_KEYS["nav_per_share"], "FULL_YEAR:2026-03-31")
    assert chosen is not None and chosen.value_decimal == Decimal("96.57")


@pytest.mark.unit
def test_note_and_workbook_inputs_use_the_full_year_not_a_later_quarter() -> None:
    from app.api.routes_outputs import _prepare_excel_inputs

    records = [
        _rec("fin.pbt", "FULL_YEAR:2026-03-31", "699.59"),
        _rec("fin.pbt", "FULL_YEAR:2025-03-31", "992.65"),
        _rec("fin.pbt", "STUB:2026-06-30", "-237.48"),
        _rec("fin.finance_costs", "FULL_YEAR:2026-03-31", "106.16"),
        _rec("fin.finance_costs", "STUB:2026-06-30", "36.36"),
        _rec("fin.depreciation_amortisation", "FULL_YEAR:2026-03-31", "313.35"),
        _rec("fin.depreciation_amortisation", "STUB:2026-06-30", "83.91"),
        _rec("fin.other_income", "FULL_YEAR:2026-03-31", "72.91"),
        _rec("fin.other_income", "STUB:2026-06-30", "13.16"),
    ]

    _sources, specs, _values = _prepare_excel_inputs(records, "cap")

    ebitda = next(spec for spec in specs if spec.metric_id == "ebitda")
    assert set(ebitda.inputs.values()) == {
        f"{key}__FULL_YEAR:2026-03-31"
        for key in (
            "fin.pbt",
            "fin.finance_costs",
            "fin.depreciation_amortisation",
            "fin.other_income",
        )
    }
