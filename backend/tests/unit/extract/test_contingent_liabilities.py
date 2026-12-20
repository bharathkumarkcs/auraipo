"""Contingent liabilities (Lane 1, step 2): printed total only; components labelled as calculated.

All pages and amounts are SYNTHETIC. A sum is never shown as a printed fact.
"""

# ruff: noqa: E501

from __future__ import annotations

import pytest
from app.extract.facts import extract_facts

pytestmark = pytest.mark.unit
KEY = "fin.contingent_liabilities"
CLAIMS = "(a) claims against the company not acknowledged as debt"
GUARANTEES = "(b) guarantees excluding financial guarantees; and"
OTHER_MONEY = "(c) other money for which the company is contingently\nliable"


def _facts(page: str):
    return [f for f in extract_facts([page]) if f.key.startswith(KEY)]


WRAPPED_HEADER = (
    "SUMMARY OF CONTINGENT LIABILITIES\n"
    "Contingent liabilities, as derived from our Restated Consolidated Financial Statements\n"
    "(Rs. In Lakhs)\n"
    "Particulars As at \n31-03-2026\n As at \n31-03-2025\n"
    "I. Contingent Liabilities\n"
    f"{CLAIMS} 500.25 300.00\n{GUARANTEES} - -\n{OTHER_MONEY}\n- -\n"
    "II. Commitments\n"
    "(a) estimated amount of contracts remaining to be executed\non capital account and not provided for\n- -\n"
    "(b) uncalled liability on shares and other investments partly\npaid\n- -\n"
    "(c) other commitments - -\n"
    "Total 500.25 300.00\n"
    "Note:\n1) Some note.\n"
)


def test_total_far_below_a_wrapped_numeric_date_header_is_read_with_its_unit() -> None:
    facts = {f.key: f for f in _facts(WRAPPED_HEADER)}

    assert facts[f"{KEY}[2026-03-31]"].value == "500.25"
    assert facts[f"{KEY}[2025-03-31]"].value == "300.00"
    assert facts[f"{KEY}[2026-03-31]"].unit == "INR lakh"
    assert "calculated" not in facts[f"{KEY}[2026-03-31]"].basis


def test_a_total_that_mixes_in_a_non_nil_commitment_is_not_called_contingent() -> None:
    page = WRAPPED_HEADER.replace("(c) other commitments - -", "(c) other commitments 40.00 10.00")
    page = page.replace("Total 500.25 300.00", "Total 540.25 310.00")

    facts = {f.key: f for f in _facts(page)}

    fact = facts[f"{KEY}[2026-03-31]"]
    assert fact.value == "500.25"  # claims only, from the printed components
    assert fact.basis.startswith("calculated, for review")


NO_TOTAL = (
    "SUMMARY OF CONTINGENT LIABILITIES\n"
    "Contingent liabilities, as derived from our Restated Standalone Financial Statements\n"
    "(₹ in million)\n"
    "Particulars As at March 31, 2026 As at March 31, 2025\n"
    f"{CLAIMS} 12.50 8.00\n{GUARANTEES} 3.50 -\n{OTHER_MONEY}\n- -\n"
    "Note:\n1) Some note.\n"
)


def test_components_with_no_printed_total_are_labelled_calculated_for_review() -> None:
    facts = {f.key: f for f in _facts(NO_TOTAL)}

    fact = facts[f"{KEY}[2026-03-31]"]
    assert fact.value == "16.00"
    assert fact.basis.startswith("calculated, for review")
    assert "Standalone" in fact.basis
    assert facts[f"{KEY}[2025-03-31]"].value == "8.00"
    assert "12.50" in fact.evidence and "3.50" in fact.evidence


def test_an_unrecognised_component_row_blocks_the_calculated_sum() -> None:
    page = NO_TOTAL.replace(GUARANTEES, "Some unusual dispute 3.50")

    assert _facts(page) == []


def test_components_all_nil_and_no_total_shows_nothing() -> None:
    page = NO_TOTAL.replace("12.50 8.00", "- -").replace("3.50 -", "- -")

    assert _facts(page) == []


def test_a_printed_total_is_preferred_over_the_components() -> None:
    page = NO_TOTAL.replace("Note:", "Total contingent liabilities 99.00 98.00\nNote:")

    facts = {f.key: f for f in _facts(page)}

    assert facts[f"{KEY}[2026-03-31]"].value == "99.00"
    assert "calculated" not in facts[f"{KEY}[2026-03-31]"].basis


def test_a_calculated_figure_reaches_the_candidate_flagged_for_review() -> None:
    from app.reading.pipeline import CALCULATED_FLAG, _fact_candidates

    found = [c for c in _fact_candidates([NO_TOTAL]) if c.field_key.startswith(KEY)]

    assert found and all(CALCULATED_FLAG in c.flags for c in found)
    assert all(c.excerpt.startswith("calculated, for review") for c in found)


def test_a_printed_total_carries_no_calculated_flag() -> None:
    from app.reading.pipeline import CALCULATED_FLAG, _fact_candidates

    found = [c for c in _fact_candidates([WRAPPED_HEADER]) if c.field_key.startswith(KEY)]

    assert found and not any(CALCULATED_FLAG in c.flags for c in found)


AMOUNT_HEADER = (
    "SUMMARY OF CONTINGENT LIABILITIES\n"
    "A summary of our contingent liabilities as at June 30, 2026, derived from our Restated Financial\n"
    "Information is set forth below:\n(in ₹ millions)\n"
    "Particulars Amount as on \nJune 30, 2026\nBank Guarantee 12.34\nTotal 12.34\nNotes:\nOther text\n"
)
ABBREVIATED = (
    "Notes forming part of the Restated Consolidated Financial Statements\n"
    "(All amounts are in Million of Indian Rupees)\nNote 40 - Contingent liabilities\n"
    "Particulars 30-Jun-26 31-Mar-26 31-Mar-25\n"
    "Contingent Liabilities\na) Bank Guarantees 12.34 10.00 8.00\nCommitments\n- - -\n"
)


def test_an_amount_column_header_with_one_date_is_read() -> None:
    facts = {f.key: f for f in _facts(AMOUNT_HEADER)}

    assert facts[f"{KEY}[2026-06-30]"].value == "12.34"
    assert facts[f"{KEY}[2026-06-30]"].unit == "INR million"
    assert "calculated" not in facts[f"{KEY}[2026-06-30]"].basis


def test_dd_mon_yy_headers_are_read_and_a_missing_total_is_calculated() -> None:
    facts = {f.key: f for f in _facts(ABBREVIATED)}

    assert facts[f"{KEY}[2026-03-31]"].value == "10.00"
    assert facts[f"{KEY}[2025-03-31]"].basis.startswith("calculated, for review")


def test_a_capitalised_notes_line_ends_the_table() -> None:
    page = AMOUNT_HEADER.replace("Notes:\nOther text", "Notes:\nSome stray figure 1.50 2.50\n")

    facts = {f.key: f for f in _facts(page)}

    assert facts[f"{KEY}[2026-06-30]"].value == "12.34"


def test_singular_particular_header_and_printed_total() -> None:
    page = (
        "SUMMARY OF CONTINGENT LIABILITIES OF THE COMPANY\n"
        "Following is the summary of the Contingent Liabilities of the Company.\n"
        "(₹ in Lakh)\n"
        "Particular September 30, \n2026\nMarch 31,\n2026\nMarch 31,\n2025\n"
        "Income Tax Matters under dispute - Holding \nCompany*\n- 10.00 10.00\n"
        "GST Matters under dispute * 1.50 1.50 -\n"
        "TOTAL 1.50 11.50 10.00\n"
        "Note:\n"
    )
    found = {f.period: f.value for f in _facts(page)}
    assert found == {"2026-09-30": "1.50", "2026-03-31": "11.50", "2025-03-31": "10.00"}


def test_single_disputed_claims_line_is_calculated_for_review() -> None:
    page = (
        "Summary table of contingent liabilities\n"
        "The following is a summary table of our contingent liabilities as at March 31, 2024:\n"
        "(₹ in million)\n"
        "Particulars As at March 31, 2024\n"
        "Disputed claims against our Company not acknowledged as debts 12.3\n"
        "For details, see “Notes to Restated Financial Information” on page 312.\n"
    )
    facts = _facts(page)
    assert [(f.period, f.value) for f in facts] == [("2024-03-31", "12.30")]
    assert facts[0].basis.startswith("calculated")


def test_other_table_on_a_page_that_only_mentions_contingent_liabilities_later() -> None:
    page = (
        "Other liabilities\n"
        "Particulars As at March 31, 2024 As at March 31, 2023\n"
        "Others 1,907.9 1,672.1\n"
        "Total 2,341.4 2,116.2\n"
        "Our material cash requirements include contractual commitments, contingent liabilities and\n"
        "capital expenditures.\n"
    )
    assert _facts(page) == []
