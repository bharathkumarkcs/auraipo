"""Cover-page wording variants on SME and fixed-price offer documents (SYNTHETIC text, shapes
only).
"""

from __future__ import annotations

import pytest
from app.extract.facts_cover import extract_cover_facts
from app.extract.facts_text import TEXT_RULES

pytestmark = pytest.mark.unit


def _values(pages: list[str]) -> dict[str, str | None]:
    return {f.key: f.value for f in extract_cover_facts(pages)}


def test_details_of_the_issue_heading_without_to_the_public_and_bare_na() -> None:
    page = (
        "DETAILS OF THE ISSUE\n"
        "TYPE FRESH ISSUE SIZE OFFER FOR SALE\nSIZE\n"
        "TOTAL ISSUE SIZE ELIGIBILITY AND RESERVATIONS AMONG QIBs,\nNIBs AND RBIs\n"
        "Fresh Issue\nFresh Issue of upto\n12,34,000 Equity Shares\naggregating up to ₹"
        " [●]\nlakhs\n"
        "NA Up to 12,34,000 Equity\nShares aggregating up to\n₹ [●] lakhs\n"
        "The Issue is being made pursuant to Regulation 229(2)\n"
    )
    values = _values([page])
    assert values["issue.fresh_shares"] == "1234000"
    assert values["issue.ofs_shares"] == "0"
    assert values["issue.fresh_issue_amount"] is None  # printed blank


def test_details_of_offer_to_public_without_the() -> None:
    page = (
        "DETAILS OF OFFER TO PUBLIC, PROMOTERS/SELLING SHAREHOLDERS\n"
        "Type Fresh Issue\nSize OFS Size Total Issue Size\nEligibility – 229(1) / 229(2) &\n"
        "Fresh\nIssue\nUp to\n11,00,000\nEquity Shares\naggregating to\n₹ 990.00\nLakhs\nNil\n"
        "Up to\n11,00,000\nEquity Shares\naggregating to\n₹ 990.00\nLakhs\n"
        "The Issue is being made pursuant to Regulation 229(2)\n"
    )
    values = _values([page])
    assert values["issue.fresh_shares"] == "1100000"
    assert values["issue.fresh_issue_amount"] == "99.000"
    assert values["issue.total_size_gross"] == "99.000"


def test_offer_for_sale_heading_is_not_taken_as_the_offer_table() -> None:
    page = "DETAILS OF THE OFFER FOR SALE BY SELLING SHAREHOLDERS\nName Number of shares\n"
    assert _values([page]) == {}


@pytest.mark.parametrize(
    "line",
    [
        "100% Fixed Price Issue",
        "Fixed Price Issue",
        "100% Fixed Price Offer",
        "100% Book Built Issue",
    ],
)
def test_offer_type_reads_fixed_price_and_book_built(line: str) -> None:
    rule = next(r for k, _, r, _ in TEXT_RULES if k == "issue.type")
    match = rule.search(f"Dated: SYNTHETIC\n{line}\nSYNTHETIC LIMITED\n")
    assert match is not None and match.group(1) == line


def test_legal_name_above_a_bracketed_corporate_identity_number() -> None:
    rules = [r for k, _, r, _ in TEXT_RULES if k == "issuer.legal_name"]
    text = (
        "100% Fixed Price Offer\n"
        "SYNTHETIC WIDGETS INDIA LIMITED\n(Corporate Identity Number: U00000XX0000PLC000000)\n"
    )
    assert any(
        (m := r.search(text)) and m.group(1) == "SYNTHETIC WIDGETS INDIA LIMITED" for r in rules
    )
