"""Cell-level citation check on a SYNTHETIC page: the header names the period, not the extractor."""

from __future__ import annotations

import sys
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest
from app.extract.financials import Candidate
from app.extract.statements import Statement
from app.reading.types import PeriodKind, Word

ROOT = Path(__file__).resolve().parents[4]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from eval.scoring.cell_check import CORRECT, UNCHECKED, WRONG, check_cell  # noqa: E402


def _w(text: str, x0: float, top: float) -> Word:
    return Word(text=text, x0=x0, x1=x0 + 30, top=top, bottom=top + 8)


PAGE = [
    _w("June", 300, 100), _w("30,", 330, 100), _w("2026", 360, 100),
    _w("March", 420, 100), _w("31,", 450, 100), _w("2026", 480, 100),
    _w("Revenue", 40, 140), _w("360.08", 345, 140), _w("3,626.48", 465, 140),
    _w("Exceptional", 40, 160), _w("-", 355, 160), _w("12.00", 465, 160),
]  # fmt: skip


def _cand(value: str | None, end: date, top: float, nil: bool = False) -> Candidate:
    return Candidate(
        key="fin.x",
        label="x",
        value=None if value is None else Decimal(value),
        is_nil=nil,
        period_end=end,
        period_kind=PeriodKind.FULL_YEAR,
        page_index=93,
        row_top=Decimal(top),
        unit_scale=1,
        scope=None,
        statement=Statement.PNL,
        raw=value or "-",
        bbox=(Decimal(30), Decimal(top), Decimal(520), Decimal(top + 8)),
        cell="t0:r0:c0",
    )


@pytest.mark.unit
def test_value_under_its_period_header_is_correct() -> None:
    assert check_cell(_cand("3626.48", date(2026, 3, 31), 140), PAGE).outcome == CORRECT
    assert check_cell(_cand("360.08", date(2026, 6, 30), 140), PAGE).outcome == CORRECT


@pytest.mark.unit
def test_value_from_the_other_column_is_wrong() -> None:
    result = check_cell(_cand("360.08", date(2026, 3, 31), 140), PAGE)
    assert result.outcome == WRONG
    assert result.printed == "3,626.48"


@pytest.mark.unit
def test_printed_dash_is_checked_as_nil() -> None:
    assert check_cell(_cand(None, date(2026, 6, 30), 160, nil=True), PAGE).outcome == CORRECT


@pytest.mark.unit
def test_no_header_for_the_period_leaves_the_cell_unchecked() -> None:
    assert check_cell(_cand("1.00", date(2024, 3, 31), 140), PAGE).outcome == UNCHECKED


@pytest.mark.unit
def test_number_split_into_touching_pieces_is_read_whole() -> None:
    page = [
        *PAGE[:6],
        Word(text="1", x0=455, x1=460, top=180, bottom=188),
        Word(text="19.69", x0=460.4, x1=490, top=180, bottom=188),
    ]
    assert check_cell(_cand("119.69", date(2026, 3, 31), 180), page).outcome == CORRECT
