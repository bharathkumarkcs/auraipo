"""P3.2 extension: deterministic text-fact rules for issuer and offer fields (no AI).

Snippets are short quotations from the Tonbo RHP page text (public document, test use only).
"""

# ruff: noqa: E501

from __future__ import annotations

import pytest
from app.extract.facts import extract_facts


def facts(pages: list[str]) -> dict[str, str | None]:
    return {f.key: f.value for f in extract_facts(pages)}


@pytest.mark.unit
def test_cover_page_facts() -> None:
    page = (
        "RED HERRING PROSPECTUS\nDated October 10, 2026\nPlease read Section 32\n"
        "CORPORATE IDENTITY NUMBER: U26700KA2003PLC033043\n"
        "our Statutory Auditor, bearing FRN 005455S , by way of their certificate"
    )

    got = facts([page])

    assert got["issue.document_date"] == "2026-10-10"
    assert got["issuer.cin"] == "U26700KA2003PLC033043"
    assert got["issuer.statutory_auditor_frn"] == "005455S"


@pytest.mark.unit
def test_offer_structure_numbers_are_digits_without_grouping() -> None:
    page = (
        "Offer for Sale (2) Up to 12,174,046 Equity Shares of face value of ₹2 each, \n"
        "Employee Reservation Portion(6) Up to 14,000 Equity Shares of face value of ₹2 each\n"
        "resolution passed at their meeting dated December 20, 2025.\n"
    )

    got = facts([page])

    assert got["issue.ofs_shares"] == "12174046"
    assert got["issue.employee_reservation_shares"] == "14000"
    assert got["issue.face_value"] == "2"
    assert got["issue.board_authorisation_date"] == "2025-12-20"


@pytest.mark.unit
def test_bid_dates_table() -> None:
    page = (
        "Anchor Investor Bidding Date Wednesday, October 14, 2026 Bid/Offer opens on "
        "Thursday, October 15, 2026 Bid/Offer closes on(1) Monday, October 19, 2026"
    )

    got = facts([page])

    assert got["issue.anchor_bidding_date"] == "2026-10-14"
    assert got["issue.bid_open_date"] == "2026-10-15"
    assert got["issue.bid_close_date"] == "2026-10-19"


@pytest.mark.unit
def test_capital_table_money_keeps_two_decimals() -> None:
    page = (
        "A) AUTHORISED SHARE CAPITAL(1)\n1. 57,487,500 Equity Shares of face value of ₹2 each 114,975,000.00 -\n"
        "Total 114,564,200.00\nC) PRESENT OFFER(2)\n"
        "1. Before the Offer 3,240,883,137.00 \n"
    )

    got = facts([page])

    assert got["capital.authorised_equity_shares"] == "57487500"
    assert got["capital.paid_up_equity_value"] == "114564200.00"
    assert got["capital.securities_premium_before_offer"] == "3240883137.00"


@pytest.mark.unit
def test_first_match_wins_and_page_is_recorded_and_no_match_gives_nothing() -> None:
    found = extract_facts(
        ["nothing here", "Registration Number: 033043", "Registration Number: 999"]
    )

    assert [(f.key, f.value, f.page_index) for f in found] == [
        ("issuer.registration_number", "033043", 1)
    ]
    assert extract_facts(["no facts"]) == []
