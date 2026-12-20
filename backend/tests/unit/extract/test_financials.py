"""P3.2: deterministic extractor for restated financial tables (no AI)."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

import pytest
from app.extract.financials import Statement, detect_statement, extract_financials
from app.reading.table_reader import read_tables
from app.reading.types import Table
from tests.unit.reading.layout import PITCH, header, row, statement

PERIODS = [date(2026, 6, 30), date(2026, 3, 31), date(2025, 3, 31), date(2024, 3, 31)]


def tables_for(rows: list[tuple[str, list[str]]], page: int = 5, top: float = 100.0) -> list[Table]:
    words = list(header(top))
    y = top + 4 * PITCH
    for label, values in rows:
        words += row(y, label, values)
        y += PITCH
    return read_tables(words, page_index=page, page_width=612, page_height=792)


PNL = [
    ("Revenue from Operations", ["360.08", "3,626.48", "4,690.80", "4,281.89"]),
    ("Other Income", ["13.16", "72.91", "53.10", "37.07"]),
    ("Total Income", ["373.24", "3,699.39", "4,743.90", "4,318.96"]),
    (
        "Changes in Inventories of Finished Goods",
        ["(610.32)", "119.69", "(106.98)", "66.55"],
    ),
    ("Exceptional items", ["-", "-", "7.76", "4.05"]),
    ("Mystery line", ["1.00", "2.00", "3.00", "4.00"]),
]


@pytest.mark.unit
def test_rows_become_one_candidate_per_period() -> None:
    result = extract_financials(tables_for(PNL))

    revenue = [c for c in result.candidates if c.key == "fin.revenue_from_operations"]
    assert [c.period_end for c in revenue] == PERIODS
    assert [c.value for c in revenue] == [
        Decimal("360.08"), Decimal("3626.48"), Decimal("4690.80"), Decimal("4281.89"),
    ]  # fmt: skip
    assert all(
        c.page_index == 5 and c.unit_scale is None for c in revenue
    )  # no unit caption: unknown, not assumed


@pytest.mark.unit
def test_dash_is_nil_not_zero_and_negatives_keep_their_sign() -> None:
    result = extract_financials(tables_for(PNL))

    exceptional = [c for c in result.candidates if c.key == "fin.exceptional_items"]
    assert [(c.value, c.is_nil) for c in exceptional[:2]] == [
        (None, True),
        (None, True),
    ]
    inventories = [c for c in result.candidates if c.key == "fin.change_in_inventories"]
    assert inventories[0].value == Decimal("-610.32")


@pytest.mark.unit
def test_unknown_label_is_listed_not_guessed() -> None:
    result = extract_financials(tables_for(PNL))

    assert [u.label for u in result.unmapped] == ["Mystery line"]
    assert not any(c.label == "Mystery line" for c in result.candidates)


@pytest.mark.unit
def test_restated_pbt_is_not_the_pre_exceptional_profit_line() -> None:
    rows = [
        ("Revenue from Operations", ["1.00", "2.00", "3.00", "4.00"]),
        ("Total Income", ["1.00", "2.00", "3.00", "4.00"]),
        ("Profit / (Loss) before exceptional and extraordinary items and tax",
         ["5.00", "6.00", "7.00", "8.00"]),
        ("Restated Profit before tax", ["9.00", "10.00", "11.00", "12.00"]),
    ]  # fmt: skip
    result = extract_financials(tables_for(rows))

    pbt = [c for c in result.candidates if c.key == "fin.pbt"]
    assert [c.value for c in pbt] == [Decimal(v) for v in ("9.00", "10.00", "11.00", "12.00")]


@pytest.mark.unit
def test_same_label_maps_by_statement_type() -> None:
    cash_flow = [
        ("Net Profit Before Tax", ["1.00", "2.00", "3.00", "4.00"]),
        ("Finance costs", ["1.00", "2.00", "3.00", "4.00"]),
        (
            "Net Cash from Operating Activities (A) = i+ii+iii",
            ["5.00", "6.00", "7.00", "8.00"],
        ),
    ]
    result = extract_financials(tables_for(cash_flow))

    keys = {c.key for c in result.candidates}
    assert keys == {"cf.profit_before_tax", "cf.net_cash_operating"}
    assert [u.label for u in result.unmapped] == ["Finance costs"]  # a cash-flow add-back, not P&L


@pytest.mark.unit
def test_statement_detection() -> None:
    assert detect_statement(tables_for(PNL)[0]) is Statement.PNL
    balance = [
        ("Total Assets", ["1.00"] * 4),
        ("Total Equity", ["1.00"] * 4),
        ("Inventories", ["1.00"] * 4),
    ]
    assert detect_statement(tables_for(balance)[0]) is Statement.BS


@pytest.mark.unit
def test_headerless_table_inherits_periods_from_the_table_above() -> None:
    first = tables_for(PNL[:3], page=7, top=100.0)
    words = [w for w in statement(top=200.0, with_header=False)]
    second = read_tables(words, page_index=7, page_width=612, page_height=792)

    result = extract_financials(first + second)

    exceptional = [c for c in result.candidates if c.key == "fin.exceptional_items"]
    assert [c.period_end for c in exceptional] == PERIODS


def _col(index: int, end: date | None, kind: object) -> object:
    from app.reading.types import Column

    return Column(index=index, edge=float(index), period_end=end, kind=kind)  # type: ignore[arg-type]


@pytest.mark.unit
def test_a_profit_and_loss_headed_as_at_is_read_as_years_and_one_stub() -> None:
    from app.extract.financials import flow_period_kinds
    from app.reading.types import PeriodKind

    cols = (
        _col(0, date(2025, 6, 30), PeriodKind.POINT),
        _col(1, date(2025, 3, 31), PeriodKind.POINT),
        _col(2, date(2024, 3, 31), PeriodKind.POINT),
        _col(3, date(2023, 3, 31), PeriodKind.POINT),
    )
    kinds = [c.kind for c in flow_period_kinds(cols, Statement.PNL)]  # type: ignore[arg-type]
    assert kinds == [
        PeriodKind.STUB,
        PeriodKind.FULL_YEAR,
        PeriodKind.FULL_YEAR,
        PeriodKind.FULL_YEAR,
    ]


@pytest.mark.unit
def test_a_balance_sheet_keeps_its_point_in_time_columns() -> None:
    from app.extract.financials import flow_period_kinds
    from app.reading.types import PeriodKind

    cols = (
        _col(0, date(2025, 3, 31), PeriodKind.POINT),
        _col(1, date(2024, 3, 31), PeriodKind.POINT),
    )
    assert [c.kind for c in flow_period_kinds(cols, Statement.BS)] == [PeriodKind.POINT] * 2  # type: ignore[arg-type]


@pytest.mark.unit
def test_flow_columns_already_typed_are_left_alone() -> None:
    from app.extract.financials import flow_period_kinds
    from app.reading.types import PeriodKind

    cols = (
        _col(0, date(2025, 3, 31), PeriodKind.FULL_YEAR),
        _col(1, date(2025, 6, 30), PeriodKind.STUB),
    )
    assert flow_period_kinds(cols, Statement.CF) == cols  # type: ignore[arg-type]


@pytest.mark.unit
def test_a_summary_table_types_the_stub_and_the_years_and_maps_its_labels() -> None:
    from app.extract.financials import flow_period_kinds, map_label
    from app.reading.types import PeriodKind

    cols = (
        _col(0, date(2025, 6, 30), PeriodKind.FULL_YEAR),
        _col(1, date(2025, 3, 31), PeriodKind.FULL_YEAR),
        _col(2, date(2024, 3, 31), PeriodKind.FULL_YEAR),
    )
    kinds = [c.kind for c in flow_period_kinds(cols, Statement.SUMMARY)]  # type: ignore[arg-type]
    assert kinds == [PeriodKind.STUB, PeriodKind.FULL_YEAR, PeriodKind.FULL_YEAR]
    assert map_label("Net Worth", Statement.SUMMARY) == "fin.net_worth"
    assert map_label("EBITDA", Statement.SUMMARY) == "fin.ebitda_disclosed"
    assert map_label("Profit / (loss) for the period", Statement.SUMMARY) == "fin.pat"
    assert map_label("Basic/ Diluted earnings per share", Statement.SUMMARY) == "fin.eps_diluted"
    assert map_label("Return on Equity (%)", Statement.SUMMARY) is None


@pytest.mark.unit
def test_a_summary_heading_marks_the_table_as_a_summary() -> None:
    table = Table.model_construct(
        caption=(
            "6. Summary of Restated Consolidated Financial Information",
            "(in lakhs)",
        ),
        columns=(),
        rows=(),
    )
    assert detect_statement(table) is Statement.SUMMARY
