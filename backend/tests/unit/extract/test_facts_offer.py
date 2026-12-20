"""P3.2 extension 2: offer size, price band, dates, share capital, objects (no AI).

Snippets are short quotations from the Tonbo RHP page text (public document, test use only).
A blank or [●] value must come back as NOT_DISCLOSED with value None, never a guess.
"""

# ruff: noqa: E501

from __future__ import annotations

import pytest
from app.extract.facts import extract_facts
from app.extract.facts_common import Fact

BLANK = "[●]"


def by_key(pages: list[str]) -> dict[str, Fact]:
    return {f.key: f for f in extract_facts(pages)}


@pytest.mark.unit
def test_price_band_with_bullets_is_not_disclosed_not_a_guess() -> None:
    page = f"in relation to the Price Band of ₹ {BLANK} to ₹ {BLANK} per Equity Share at face value"

    got = by_key([page])

    assert (
        got["issue.price_floor"].status == "NOT_DISCLOSED"
        and got["issue.price_floor"].value is None
    )
    assert got["issue.price_cap"].status == "NOT_DISCLOSED" and got["issue.price_cap"].value is None


@pytest.mark.unit
def test_price_band_with_numbers_is_read_when_present() -> None:
    page = "in relation to the Price Band of ₹ 1,000.50 to ₹ 1,050 per Equity Share at face value"

    got = by_key([page])

    assert (got["issue.price_floor"].status, got["issue.price_floor"].value) == (
        "FOUND",
        "1000.50",
    )
    assert (got["issue.price_cap"].status, got["issue.price_cap"].value) == (
        "FOUND",
        "1050",
    )


@pytest.mark.unit
def test_offer_expenses_and_ofs_value_blank_are_not_disclosed() -> None:
    page = (
        "Offer for Sale (2) Up to 12,174,046 Equity Shares of face value of ₹2 each, aggregating to "
        f"₹{BLANK} million which includes: Employee Reser\n"
        f"The Offer expenses are estimated to be approximately ₹{BLANK} million.\n"
    )

    got = by_key([page])

    assert got["issue.ofs_value"].status == "NOT_DISCLOSED"
    assert got["issue.offer_expenses"].status == "NOT_DISCLOSED"


@pytest.mark.unit
def test_offer_value_number_is_read_when_printed() -> None:
    page = "Offer for Sale (2) Up to 12,174,046 Equity Shares of face value of ₹2 each, aggregating to ₹ 9,100.25 million which"

    assert by_key([page])["issue.ofs_value"].value == "9100.25"


@pytest.mark.unit
def test_pre_and_post_offer_shares_come_from_the_same_sentence() -> None:
    page = (
        "Equity Shares outstanding prior to and after the Offer (as \nat the date of this Red Herring Prospectus)\n"
        "57,282,100 Equity Shares bearing face value ₹2 each\nUse of proceeds"
    )

    got = by_key([page])

    assert got["issue.pre_offer_shares"].value == "57282100"
    assert got["issue.post_offer_shares"].value == "57282100"


@pytest.mark.unit
def test_category_percentages_and_employee_cap() -> None:
    page = (
        "may allocate up to 60% of the QIB Portion to Anchor Investors on a discretionary basis\n"
        "Available for allocation to Mutual Funds only (5% of\nthe Net QIB Portion)\n"
        "4. Not less than 15% of the Net Offer shall be available for allocation to Non-Institutional Bidders\n"
        "the maximum Bid Amount does not exceed ₹0.50 \nmillion (net of Employee Discount, if any)."
    )

    got = {k: f.value for k, f in by_key([page]).items()}

    assert got["issue.anchor_max_share_of_qib"] == "60"
    assert got["issue.mutual_fund_share_net_qib"] == "5"
    assert got["issue.nii_min_share_net_offer"] == "15"
    assert got["issue.employee_max_bid"] == "0.50"


@pytest.mark.unit
def test_upi_mandate_end_time_is_24_hour() -> None:
    page = "(1) UPI mandate end time and date shall be at 5:00 pm on the Bid/Offer Closing Date."

    assert by_key([page])["issue.upi_mandate_end"].value == "17:00 on Bid/Offer Closing Date"


@pytest.mark.unit
def test_upi_mandate_am_time_and_noon() -> None:
    assert (
        by_key(
            ["UPI mandate end time and date shall be at 12:00 pm on the Bid/Offer Closing Date."]
        )["issue.upi_mandate_end"].value
        == "12:00 on Bid/Offer Closing Date"
    )
    assert (
        by_key(
            ["UPI mandate end time and date shall be at 9:30 am on the Bid/Offer Closing Date."]
        )["issue.upi_mandate_end"].value
        == "09:30 on Bid/Offer Closing Date"
    )


@pytest.mark.unit
def test_anchor_lock_in_periods() -> None:
    page = (
        "50% of the Equity Shares Allotted to Anchor Investors under the Anchor Investor Portion shall be locked-in for \n"
        "a period 90 days from the date of Allotment and the remaining 50% of the Equity Shares Allotted to Anchor \n"
        "Investors in the Anchor Investor Portion shall be locked-in for a period of 30 days from the date of Allotment."
    )

    got = {k: f.value for k, f in by_key([page]).items()}

    assert got["lockin.anchor_50pct_period"] == "90 days"
    assert got["lockin.anchor_other_50pct_period"] == "30 days"


@pytest.mark.unit
def test_objects_of_the_offer_text_and_nil_proceeds() -> None:
    page = (
        "OBJECTS OF THE OFFER\nThe objects of the Offer are to achieve the benefits of listing the Equity Shares of face value of ₹2 each on the \n"
        "Stock Exchanges and for the Offer for Sale of up to 12,174,046 Equity Shares. Each Selling Shareholder has\n"
        "Our Company will not receive any proceeds from the Offer (the “Offer Proceeds”) and the Offer Proceeds will"
    )

    got = by_key([page])

    assert got["objects.purpose"].value.startswith(  # type: ignore[union-attr]
        "The objects of the Offer are to achieve the benefits of listing"
    )
    assert "  " not in (got["objects.purpose"].value or "") and "\n" not in (
        got["objects.purpose"].value or ""
    )
    assert (
        got["objects.proceeds_to_company"].value
        == "Our Company will not receive any proceeds from the Offer"
    )


@pytest.mark.unit
def test_not_disclosed_rule_never_fires_without_the_marker_text() -> None:
    assert by_key(["Price Band is to be announced"]).get("issue.price_floor") is None


@pytest.mark.unit
def test_pe_at_cap_blank_is_not_disclosed() -> None:
    page = f"Based on basic EPS for Fiscal 2026 {BLANK} {BLANK}\nBased on diluted EPS"

    got = by_key([page])

    assert got["valuation.pe_at_cap_price"].status == "NOT_DISCLOSED"


@pytest.mark.unit
@pytest.mark.parametrize("route", ["6(1)", "6(2)"])
def test_icdr_eligibility_route_is_read_as_stated(route: str) -> None:
    page = (
        "THE OFFER IS BEING MADE THROUGH THE BOOK BUILDING PROCESS IN ACCORDANCE WITH "
        f"REGULATION {route} OF THE SEBI ICDR REGULATIONS."
    )

    got = by_key([page])

    assert got["issue.icdr_eligibility_regulation"].value == f"Regulation {route}"


@pytest.mark.unit
def test_icdr_eligibility_route_is_not_guessed_from_other_regulations() -> None:
    page = (
        "in accordance with Regulation 31 of the SEBI ICDR Regulations and Regulation 6 of the SCRR"
    )

    assert "issue.icdr_eligibility_regulation" not in by_key([page])
