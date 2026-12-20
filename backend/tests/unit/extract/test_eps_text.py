"""EPS read from page text: issue-price table and wrapped accounting-ratio table (SYNTHETIC)."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

import pytest
from app.extract.eps_text import EPS_BASIC, EPS_DILUTED, eps_from_page
from app.reading.types import PeriodKind

pytestmark = pytest.mark.unit

ISSUE_PRICE = """BASIS FOR ISSUE PRICE
1. Basic and Diluted Earnings Per Share (EPS)
Period Basic EPS (in Rs.)2 Diluted EPS (in Rs.)3 Weights4
For the Financial Year ended March 31, 2026 7.25 7.20 3
For the Financial Year ended March 31, 2025 (1.10) (1.10) 2
Weighted Average 3.28 3.26
"""
RATIO = """Other Financial Information
Sl.
No. Particulars
For the stub
Period ended
June 30, 2026
For the
Period ended
March 31,
2026
For the
Period ended
March 31,
2025
C For Basic/Diluted
earnings (in number) 1,200,000 1,100,000 1,100,000
D Basic/Diluted earnings
per share 1.54 7.25 1.60
E Return on Net Worth
(%) 10.61 39.77 24.28
"""
SEPARATE = """Accounting Ratios
Particulars Year ended March 31, 2026 Year ended March 31, 2025
Basic EPS (in Rs.) 5.00 4.00
Diluted EPS (in Rs.) 4.90 3.90
"""


def _by(readings, key):
    return {r.period_end: r.value for r in readings if r.key == key}


def test_issue_price_table_gives_each_period_for_both_measures() -> None:
    readings = eps_from_page(ISSUE_PRICE, 4)

    assert _by(readings, EPS_DILUTED) == {
        date(2026, 3, 31): Decimal("7.20"),
        date(2025, 3, 31): Decimal("-1.10"),
    }
    assert _by(readings, EPS_BASIC)[date(2026, 3, 31)] == Decimal("7.25")
    assert {r.page_index for r in readings} == {4}


def test_wrapped_ratio_row_reads_one_value_per_period_column() -> None:
    readings = eps_from_page(RATIO, 9)

    assert _by(readings, EPS_DILUTED) == {
        date(2026, 6, 30): Decimal("1.54"),
        date(2026, 3, 31): Decimal("7.25"),
        date(2025, 3, 31): Decimal("1.60"),
    }
    assert _by(readings, EPS_BASIC) == _by(readings, EPS_DILUTED)
    kinds = {r.period_end: r.kind for r in readings}
    assert kinds[date(2026, 6, 30)] is PeriodKind.STUB
    assert kinds[date(2026, 3, 31)] is PeriodKind.FULL_YEAR


def test_a_share_count_row_is_not_read_as_eps() -> None:
    assert [r for r in eps_from_page(RATIO, 9) if r.value > Decimal(1000)] == []


def test_separate_basic_and_diluted_rows_each_read() -> None:
    readings = eps_from_page(SEPARATE, 2)

    assert _by(readings, EPS_BASIC)[date(2025, 3, 31)] == Decimal("4.00")
    assert _by(readings, EPS_DILUTED)[date(2026, 3, 31)] == Decimal("4.90")


def test_count_mismatch_between_values_and_headers_reads_nothing() -> None:
    text = RATIO.replace("1.54 7.25 1.60", "1.54 7.25")

    assert [r for r in eps_from_page(text, 1) if r.key == EPS_DILUTED] == []
