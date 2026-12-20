"""Statement-page detection of the parse pipeline (generic rules, SYNTHETIC page text)."""

from __future__ import annotations

import pytest
from app.reading.pipeline import statement_pages

pytestmark = pytest.mark.unit

AMOUNTS = " ".join(f"{n},100.25" for n in range(1, 13))
PNL = f"7\nSummary of restated consolidated statement of profit and loss\nParticulars {AMOUNTS}"
ASSETS = f"8\nSummary of restated statement of assets and liabilities\nParticulars {AMOUNTS}"
CONTINUATION = f"9\nParticulars As at March 31\nOther Current Liabilities {AMOUNTS}"
PROSE = "10\nOur revenue grew because of new orders in the year. " * 5
SHORT_TITLE = "11\nStatement of profit and loss\nParticulars 1,000.00 2,000.00"


def test_the_assets_and_liabilities_title_marks_a_statement_page() -> None:
    assert statement_pages([PROSE, ASSETS, PROSE]) == [1]


def test_a_titleless_continuation_right_after_a_statement_page_is_included() -> None:
    assert statement_pages([PROSE, ASSETS, CONTINUATION, PNL, PROSE]) == [1, 2, 3]


def test_a_continuation_chain_stops_at_the_first_non_table_page() -> None:
    assert statement_pages([ASSETS, CONTINUATION, PROSE, CONTINUATION]) == [0, 1]


def test_a_particulars_page_that_does_not_follow_a_statement_is_not_a_statement() -> None:
    assert statement_pages([PROSE, CONTINUATION, PROSE]) == []


def test_a_title_with_too_few_amounts_is_not_a_statement_page() -> None:
    assert statement_pages([SHORT_TITLE]) == []


WHOLE_NUMBERS = " ".join(f"{n},487 {n},005 ({n}12)" for n in range(1, 8))
WHOLE_PNL = f"85\nSummary of restated statement of profit and loss\nParticulars {WHOLE_NUMBERS}"
CONTENTS = "3\nBalance sheet 41 Profit and loss 42 Cash flows 43 Risk factors 44 Capital 45 " * 3


def test_a_statement_printed_in_whole_millions_is_a_statement_page() -> None:
    assert statement_pages([PROSE, WHOLE_PNL, PROSE]) == [1]


def test_a_contents_page_with_bare_page_numbers_is_not_a_statement_page() -> None:
    assert statement_pages([CONTENTS]) == []


RATIO_PAGE = (
    "42\nAccounting ratios\nParticulars Year ended March 31, 2026 March 31, 2025\n"
    "Basic EPS (INR) 4.25 3.10\nDiluted EPS (INR) 4.20 3.05\nOther text " * 1
)
PROSE_WITH_EPS_WORD = "43\nBasic and diluted EPS is explained in the notes. " * 5


def test_a_page_with_basic_and_diluted_per_share_rows_is_read_as_a_table() -> None:
    assert statement_pages([PROSE, RATIO_PAGE, PROSE]) == [1]


def test_prose_that_only_names_eps_is_not_a_table_page() -> None:
    assert statement_pages([PROSE_WITH_EPS_WORD]) == []


WRAPPED_MERGED = (
    "308\nOther Financial Information\nParticulars Period ended March 31, 2026\n"
    "C For Basic/Diluted\nearnings (in number) 11,949,182 10,560,060\n"
    "D Basic/Diluted earnings\nper share 1.54 4.25 1.60 1.50 \nE Return on Net Worth 10.61 39.77\n"
)
SHARE_COUNT_ONLY = (
    "309\nParticulars\nC For Basic/Diluted\nearnings (in number) 11,949,182 10,560,060\n"
)


def test_a_merged_per_share_row_with_a_wrapped_label_marks_a_table_page() -> None:
    assert statement_pages([PROSE, WRAPPED_MERGED]) == [1]


def test_a_merged_share_count_row_is_not_a_per_share_row() -> None:
    assert statement_pages([SHARE_COUNT_ONLY]) == []
