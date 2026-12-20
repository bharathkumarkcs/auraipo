"""Companion documents in their published layouts: label then value, no colon. SYNTHETIC values."""

from __future__ import annotations

from decimal import Decimal

import pytest
from app.extract.companion_documents import NOT_FOUND, read_companion_document
from app.extract.facts_common import FOUND
from app.vault.registry import DocType

EXCHANGE_PAGE = """Issue Information
Symbol SYNA
Issue Period 03-Feb-2031 to 05-Feb-2031
"Initial Public Offer comprising of Fresh Issue of up to 1,000,000 Equity Shares and Offer for
Sale of up to 2,345,678 Equity Shares (including Employee Reservation Portion of up to 5,000
Equity Shares and Anchor reservation portion of 7,03,703 Equity Shares)"
Issue Type 100% Book Building
Price Range Rs. 120 to Rs. 126 per Equity Share
Discount Rs. 6 per equity share to Eligible Employees
Face Value Rs. 10 per Equity Share
Bid Lot 119 Equity Shares and in multiples thereof
Book Running Lead
Synthetic Capital Limited and Example Securities Limited
Managers
Registrar to Issue Example Registry Services Limited
"""

PARAMETER_PAGE = """Security Parameters - Synthetic Example Limited - EQ (Mainboard) IPO
Face Value Rs. 10 per Equity Share
Price Range Rs. 120 to Rs. 126 per Equity Share
Lot size 119 Equity shares and in multiples thereof
Book Running Lead Managers Synthetic Capital Limited and Example Securities Limited
Registrar to Issue Example Registry Services Limited
Issue Period 03-Feb-2031 to 05-Feb-2031
"""

RATING_PAGE = """Rating Rationale
January 9, 2031 | Mumbai
Synthetic Example Limited
Rating Action
Total Bank Loan Facilities Rated Rs.100 Crore
Long Term Rating Crisil A-/Positive (Assigned)
Short Term Rating Crisil A2+ (Assigned)
"""


def _found(doc_type: DocType, pages: list[str]) -> dict[str, tuple[str | None, Decimal | None]]:
    return {
        c.key: (c.value, c.decimal_value)
        for c in read_companion_document(doc_type, pages)
        if c.status == FOUND
    }


def test_exchange_issue_page_in_its_published_layout() -> None:
    found = _found(DocType.EXCHANGE_ISSUE_INFO, [EXCHANGE_PAGE])
    assert found["issue.price_band_floor"][1] == Decimal("120")
    assert found["issue.price_band_cap"][1] == Decimal("126")
    assert found["issue.lot_size"][1] == Decimal("119")
    assert found["issue.face_value"][1] == Decimal("10")
    assert found["issue.employee_discount_per_share"][1] == Decimal("6")
    assert found["issue.open_date"][0] == "2031-02-03"
    assert found["issue.close_date"][0] == "2031-02-05"
    assert found["issue.ofs_shares"][1] == Decimal("2345678")
    assert found["issue.fresh_shares"][1] == Decimal("1000000")
    assert found["issue.employee_reservation_shares"][1] == Decimal("5000")
    assert found["anchor.total_shares"][1] == Decimal("703703")
    assert found["issuer.brlm"][0] == "Synthetic Capital Limited and Example Securities Limited"
    assert found["issuer.registrar"][0] == "Example Registry Services Limited"


def test_security_parameters_page_in_its_published_layout() -> None:
    found = _found(DocType.POST_ANCHOR_PARAMETERS, [PARAMETER_PAGE])
    assert found["issue.price_band_cap"][1] == Decimal("126")
    assert found["issue.lot_size"][1] == Decimal("119")
    assert found["issuer.brlm"][0] == "Synthetic Capital Limited and Example Securities Limited"
    assert found["issue.close_date"][0] == "2031-02-05"


def test_rating_rationale_long_term_rating_line() -> None:
    found = _found(DocType.RATING_RATIONALE, [RATING_PAGE])
    assert found["rating.agency"][0] == "Crisil"
    assert found["rating.grade"][0] == "A-"
    assert found["rating.outlook"][0] == "Positive"
    assert found["rating.date"][0] == "2031-01-09"


def test_other_rating_line_styles() -> None:
    for line, agency, grade, outlook in (
        ("Long Term Rating CARE BBB+; Stable (Reaffirmed)", "CARE", "BBB+", "Stable"),
        ("Long-term rating [ICRA]A (Stable); assigned", "ICRA", "A", "Stable"),
        ("Long Term Rating IND BBB-/Negative", "IND", "BBB-", "Negative"),
    ):
        found = _found(DocType.RATING_RATIONALE, [f"Rating Rationale\n{line}\n"])
        assert (found["rating.agency"][0], found["rating.grade"][0]) == (
            agency,
            grade,
        ), line
        assert found["rating.outlook"][0] == outlook, line


def test_a_short_term_rating_alone_is_not_a_long_term_grade() -> None:
    found = _found(DocType.RATING_RATIONALE, ["Short Term Rating Crisil A1 (Assigned)\n"])
    assert "rating.grade" not in found


@pytest.mark.unit
def test_run_together_ocr_text_is_not_offered_as_a_lead_manager() -> None:
    junk = "Asonthedateoftheprospectustheauthorisedcapitalconsistsof"
    pages = [f"Book Running Lead Managers: {junk} and more words"]
    cands = read_companion_document(DocType.PRICE_BAND_AD, pages, document_id="d")
    brlm = next(c for c in cands if c.key == "issuer.brlm")
    assert brlm.status == NOT_FOUND and brlm.value is None


@pytest.mark.unit
def test_readable_lead_manager_names_are_kept() -> None:
    pages = ["Book Running Lead Managers: Example Capital Limited and Sample Securities Limited"]
    cands = read_companion_document(DocType.PRICE_BAND_AD, pages, document_id="d")
    brlm = next(c for c in cands if c.key == "issuer.brlm")
    assert brlm.value and "Example Capital" in brlm.value
