"""Lot size, industry and objects-table rules (synthetic page text, no company data)."""

# ruff: noqa: E501

from __future__ import annotations

import pytest
from app.extract.facts import extract_facts
from app.extract.facts_common import Fact

pytestmark = pytest.mark.unit


def by_key(pages: list[str]) -> dict[str, Fact]:
    return {f.key: f for f in extract_facts(pages)}


def test_lot_size_blank_in_the_offer_structure_is_not_disclosed() -> None:
    page = "Mode of Allotment Compulsorily in dematerialised form\nBid Lot [●] Equity Shares of face value of ₹2 each and in multiples of [●] Equity Shares\n"

    fact = by_key([page])["issue.lot_size"]

    assert fact.status == "NOT_DISCLOSED" and fact.value is None
    assert "Bid Lot [●] Equity Shares" in fact.evidence


def test_lot_size_printed_is_read_as_digits() -> None:
    page = "Bid Lot 1,250 Equity Shares of face value of ₹10 each and in multiples of 1,250 Equity Shares thereafter"

    assert by_key([page])["issue.lot_size"].value == "1250"


def test_lot_size_in_a_sentence_is_read() -> None:
    page = "Bids can be made for a minimum Bid Lot of 75 Equity Shares and in multiples thereof."

    assert by_key([page])["issue.lot_size"].value == "75"


def test_lot_size_is_absent_when_no_lot_is_stated() -> None:
    page = "The allocation shall not be less than the minimum Bid Lot, subject to availability."

    assert "issue.lot_size" not in by_key([page])


def test_industry_is_the_subject_of_the_commissioned_industry_report() -> None:
    page = "derived from the industry report titled “Assessment of Global and Indian Marine Electronics\nIndustry” dated October (the “Report”)"

    fact = by_key([page])["issuer.industry"]

    assert fact.value == "Marine Electronics"
    assert "industry report titled" in fact.evidence


def test_industry_strips_report_and_location_words() -> None:
    page = "the industry report titled “Report on Packaged Foods Industry in India” prepared by"

    assert by_key([page])["issuer.industry"].value == "Packaged Foods"


def test_objects_table_lists_each_item_and_the_total() -> None:
    page = (
        "OBJECTS OF THE OFFER\nParticulars Amount (in ₹ million) Percentage of Net Proceeds (%)\n"
        "Repayment of borrowings 1,200.50 40%\nGeneral corporate\npurposes 1,800.00 60%\nTotal 3,000.50 100%\n"
    )

    facts = by_key([page])

    assert facts["obj.items"].value == "Repayment of borrowings; General corporate purposes"
    assert facts["obj.total_fresh_utilisation"].value == "3000.50"


def test_objects_table_blank_total_is_not_disclosed() -> None:
    page = "Particulars Amount (in ₹ million) Percentage of Net Proceeds (%)\nAugmenting the capital base [●] 100%\nTotal [●] 100%\n"

    facts = by_key([page])

    assert facts["obj.items"].value == "Augmenting the capital base"
    assert facts["obj.total_fresh_utilisation"].status == "NOT_DISCLOSED"


def test_objects_total_unit_follows_the_table_header() -> None:
    page = "Particulars Amount (₹ in crore) Percentage of Net Proceeds (%)\nWorking capital 12.50 100%\nTotal 12.50 100%\n"

    assert by_key([page])["obj.total_fresh_utilisation"].unit == "INR crore"


COVER_CAPS = (
    "100% Book Built Offer\nORBIT WORKS INDIA LIMITED\nCORPORATE IDENTITY NUMBER: U26700KA2003PLC033043\n"
    "OUR PROMOTERS: ANITA RAO AND VIKRAM D’COSTA\nDETAILS OF THE OFFER"
)
PRINTED = "Orbit Works India Limited is incorporated. Promoters are Anita Rao and Vikram D’Costa."


def test_a_name_printed_in_capitals_on_the_cover_takes_its_printed_mixed_case_form() -> None:
    facts = by_key([COVER_CAPS, "x", PRINTED])

    assert facts["issuer.legal_name"].value == "Orbit Works India Limited"
    assert facts["issuer.promoters"].value == "Anita Rao; Vikram D’Costa"


def test_a_name_with_no_mixed_case_occurrence_stays_as_printed() -> None:
    facts = by_key([COVER_CAPS])

    assert facts["issuer.legal_name"].value == "ORBIT WORKS INDIA LIMITED"


def test_the_cover_page_and_quote_stay_with_the_restored_name() -> None:
    fact = by_key([COVER_CAPS, PRINTED])["issuer.legal_name"]

    assert fact.page_index == 0 and "ORBIT WORKS INDIA LIMITED" in fact.evidence
