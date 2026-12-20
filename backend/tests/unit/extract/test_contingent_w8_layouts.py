"""Contingent liabilities: three printed layouts met after W7 (SYNTHETIC figures).

1. Each period column carries an amount and its percentage of net worth: take the amounts.
2. The table runs onto the next page under a repeated header, where "Grand Total [A]" is printed.
3. A percentage line printed with "NA" for the earliest periods.
"""

# ruff: noqa: E501

from __future__ import annotations

import pytest
from app.extract.facts import extract_facts

pytestmark = pytest.mark.unit
KEY = "fin.contingent_liabilities"


def _values(pages: list[str]) -> dict[str, str]:
    return {f.period: f.value for f in extract_facts(pages) if f.key.startswith(KEY)}


PAIRED = (
    "The details of our contingent liabilities are set out below:\n"
    "(₹ in million)\n"
    "Particulars As at\n"
    "June 30, 2026\n"
    "(Standalone)\n"
    "March 31,\n"
    "2026\n"
    "(Standalone)\n"
    "Amou\n"
    "nt\n"
    "As a\n"
    "% of\n"
    "Net\n"
    "Wort\n"
    "h (%)\n"
    "Amou\n"
    "nt\n"
    "As a\n"
    "% of\n"
    "Net\n"
    "Worth (%)\n"
    "Claims against the company not acknowledged as debts\n"
    "100.00 4.00 90.00 3.50\n"
    "Guarantees given by banks 20.50 0.82 10.25 0.40\n"
    "Total 120.50 4.82 100.25 3.90\n"
    "While most of these contingent liabilities arise in the normal course of business.\n"
)


def test_amount_and_percentage_columns_give_the_amounts() -> None:
    assert _values([PAIRED]) == {"2026-06-30": "120.50", "2026-03-31": "100.25"}


FIRST_PAGE = (
    "Our total contingent liabilities represented 70.00% of our net worth.\n"
    "The table below sets forth our contingent liabilities as disclosed in our Restated Consolidated Financial Information:\n"
    "Particulars As of\n"
    "September 30,\n"
    "2026\n"
    "As of March\n"
    "31, 2026\n"
    "(₹ million, except percentages)\n"
    "Claims against the Company not acknowledged as debts\n"
    "Income tax 1,000.00 900.00\n"
    "Sub-Total 1,000.00 900.00\n"
    "Others: (if any)\n"
    "Suits against the Company not acknowledged as debts\n"
    "500.00 400.00\n"
    "Sub-Total 500.00 400.00\n"
)
SECOND_PAGE = (
    "47\n"
    "Particulars As of\n"
    "September 30,\n"
    "2026\n"
    "As of March\n"
    "31, 2026\n"
    "(₹ million, except percentages)\n"
    "Grand Total [A] 1,500.00 1,300.00\n"
    "Net Worth(1) [B] 3,000.00 2,600.00\n"
    "Total contingent liabilities as a percentage of net worth [A/B] (%) 50.00 50.00\n"
)


def test_grand_total_on_the_continued_page_is_read() -> None:
    assert _values([FIRST_PAGE, SECOND_PAGE]) == {
        "2026-09-30": "1500.00",
        "2026-03-31": "1300.00",
    }


def test_a_continued_page_without_the_first_page_is_not_read() -> None:
    assert _values(["Unrelated text on the earlier page.\n", SECOND_PAGE]) == {}


NA_LINE = (
    "Contingent liabilities: the table below sets forth details of guarantees as at the dates indicated.\n"
    "Particulars As at September 30,\n"
    "2026\n"
    "As at March 31,\n"
    "2026\n"
    "As at March 31,\n"
    "2025\n"
    "₹ in million, except percentages\n"
    "Performance guarantees:\n"
    "Issued by banks 450.00 250.00 –\n"
    "Sub-Total 450.00 250.00 –\n"
    "Total 450.00 250.00 –\n"
    "Total as a percentage of Net Worth (%) 26.81 11.26 NA\n"
    "If any such guarantee is invoked, we would be required to reimburse the bank.\n"
)


def test_na_in_a_percentage_line_does_not_void_the_table() -> None:
    assert _values([NA_LINE]) == {"2026-09-30": "450.00", "2026-03-31": "250.00"}


BASIS_HEADER = (
    "Contingent liabilities: the table below sets forth details of guarantees.\n"
    "Particulars Proforma Special Purpose Carved-Out Combined basis\n"
    "As at September 30,\n"
    "2026\n"
    "As at March 31,\n"
    "2026\n"
    "₹ in million, except percentages\n"
    "Guarantees issued by banks 450.00 250.00\n"
    "Total 450.00 250.00\n"
)

FIVE_COLUMNS = (
    "The table below sets forth our contingent liabilities:\n"
    "Particulars As of\nSeptember 30,\n2026\nAs of\nSeptember 30,\n2025\nAs of March\n31, 2026\n"
    "As of March\n31, 2025\nAs of March\n31, 2024\n(₹ million, except percentages)\n"
    "Claims against the Company not acknowledged as debts 5.00 4.00 3.00 2.00 1.00\n"
    "Grand Total [A] 5.00 4.00 3.00 2.00 1.00\n"
)


def test_basis_words_on_the_particulars_line_keep_the_header() -> None:
    assert _values([BASIS_HEADER]) == {"2026-09-30": "450.00", "2026-03-31": "250.00"}


def test_five_period_header_over_thirteen_lines() -> None:
    assert _values([FIVE_COLUMNS])["2024-03-31"] == "1.00"


def test_prose_with_amounts_after_the_printed_total_does_not_void_the_table() -> None:
    page = (
        BASIS_HEADER
        + "If invoked, we would pay ₹ 1,234.56 million to the bank under the guarantee.\n"
    )
    assert _values([page]) == {"2026-09-30": "450.00", "2026-03-31": "250.00"}


def test_percentage_signs_in_a_ratio_row_after_the_total() -> None:
    page = (
        FIVE_COLUMNS
        + "Total contingent liabilities as a percentage of net worth\n72.08% 68.12% 58.24% 71.41% 88.70%\n"
    )
    assert _values([page])["2026-09-30"] == "5.00"


SECTION_TOTALS = (
    "The following table sets forth the principal components of our contingent liabilities:\n"
    "Sr.\nNo.\nParticulars As of June 30, 2026\n(₹ million)\n"
    "I. Contingent Liabilities\n"
    "(a) Claims against Group not acknowledged as debts -\n"
    "(i) Vendor claims 100.00\n"
    "Total (a) 100.00\n"
    "(b) Disputed Duties/Tax Demands\n"
    "(i) Income Tax 40.00\n"
    "Total (b) 40.00\n"
    "Total (a+b) 140.00\n"
    "II. Contingent Assets 5.00\n"
)


def test_combined_total_of_section_totals_is_the_answer() -> None:
    assert _values([SECTION_TOTALS]) == {"2026-06-30": "140.00"}
