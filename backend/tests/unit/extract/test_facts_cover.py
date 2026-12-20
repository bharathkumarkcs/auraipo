"""ACCURACY_PLAN WS3.4: cover-page facts read by the SEBI cover layout, not one issuer's wording.

Texts are excerpts of real public offer documents (train split only; datasets/HOLDOUT.yaml).
"""

from __future__ import annotations

import pytest
from app.extract.facts import extract_facts
from app.extract.facts_common import FOUND, NOT_DISCLOSED, Fact
from app.extract.facts_cover import extract_cover_facts

# Fresh issue and offer for sale, amounts in million, share counts blank (a DRHP).
FRESH_AND_OFS = """DRAFT RED HERRING PROSPECTUS
100% Book Built Offer
.
HDB FINANCIAL SERVICES LIMITED
Corporate Identity Number: U65993GJ2007PLC051028
OUR PROMOTER: HDFC BANK LIMITED
DETAILS OF THE OFFER TO THE PUBLIC
Type Fresh Issue
Size
Size of the Offer
for Sale
Total Offer
Size
Eligibility and Reservation
Fresh Issue
and Offer for
Sale
Up to [●]
Equity Shares
of face value of
₹10 each
aggregating up
to ₹25,000.0
million****
Up to [●] Equity
Shares of face
value of ₹10 each
aggregating up to
₹100,000.0 million
Up to [●] Equity
Shares of face
value of ₹10
each
aggregating up
to ₹125,000.0
million
This Offer is being made in terms of Regulation 6(1) of the Securities
"""

# Pure offer for sale: fresh issue "Not applicable", amounts in million.
PURE_OFS = """DRAFT RED HERRING PROSPECTUS
ENCUBE ETHICALS LIMITED
Corporate Identity Number: U24230MH1995PLC092485
THE PROMOTER OF OUR COMPANY IS MEHUL MADHUSUDAN SHAH
DETAILS OF THE OFFER TO THE PUBLIC
TYPE FRESH
ISSUE SIZE
SIZE OF THE
OFFER FOR
SALE
TOTAL OFFER SIZE ELIGIBILITY AND RESERVATIONS
Offer for
Sale
Not applicable Up to [●]
Equity Shares
of face value ₹1
each
aggregating up
to ₹ 30,000
million
Up to [●] Equity Shares of face value
₹1 each aggregating up to ₹30,000
million
The Offer is being made in terms of Regulation 6(1) of the
"""

# Pure offer for sale with share counts and blank amounts (an RHP before the price is set).
OFS_SHARES = """RED HERRING PROSPECTUS
TONBO IMAGING INDIA LIMITED
CORPORATE IDENTITY NUMBER: U26700KA2003PLC033043
OUR PROMOTERS: ANKIT KUMAR, ARVIND KONDANGI LAKSHMIKUMAR AND CECILIA D’SOUZA
DETAILS OF THE OFFER TO PUBLIC
TYPE
FRESH
ISSUE
SIZE
OFFER FOR SALE
SIZE TOTAL OFFER SIZE ELIGIBILITY AND SHARE RESERVATION
Offer for
Sale
Not
applicable
Up to 12,174,046 Equity
Shares of face value of ₹2
each aggregating to ₹[●]
million
Up to 12,174,046
Equity Shares of face
value of ₹2 each
aggregating to ₹[●]
million
The Offer is being made pursuant to Regulation 6(1)
"""

REGISTRAR_ONE_LINE = """Tel: +91 22 6155 6000
REGISTRAR TO THE OFFER
Name of the Registrar Contact person Email and Telephone
Link Intime India Private Limited Shanti Gopalkrishnan E-mail: x.ipo@linkintime.co.in
Tel: +91 810 811 4949
BID/OFFER PROGRAMME
ANCHOR INVESTOR
"""

REGISTRAR_WRAPPED = """E-mail: encube.ipo@kotak.com
REGISTRAR TO THE OFFER
NAME AND LOGO OF THE
REGISTRAR
CONTACT PERSON TELEPHONE AND E-MAIL
MUFG Intime India Private
Limited (Formerly Link Intime
India Private Limited)
Shanti Gopalkrishnan Telephone: +91 810 811 4949
E-mail: encubeethicals.ipo@in.mpms.mufg.com
BID/ OFFER PROGRAMME
"""


def _by_key(pages: list[str]) -> dict[str, Fact]:
    return {f.key: f for f in extract_cover_facts(pages)}


@pytest.mark.unit
def test_fresh_issue_and_ofs_amounts_are_read_from_the_cover_table() -> None:
    facts = _by_key([FRESH_AND_OFS])
    assert facts["issue.fresh_issue_amount"].value == "25000.0"
    assert facts["issue.ofs_value"].value == "100000.0"
    assert facts["issue.total_size_gross"].value == "125000.0"
    assert facts["issue.fresh_issue_amount"].unit == "INR million"
    assert facts["issue.fresh_shares"].status == NOT_DISCLOSED
    assert facts["issue.ofs_shares"].status == NOT_DISCLOSED
    assert all(f.page_index == 0 for f in facts.values())


@pytest.mark.unit
def test_pure_offer_for_sale_has_zero_fresh_issue() -> None:
    facts = _by_key([PURE_OFS])
    assert facts["issue.fresh_issue_amount"].value == "0"
    assert facts["issue.fresh_issue_amount"].status == FOUND
    assert facts["issue.ofs_value"].value == "30000"
    assert facts["issue.total_size_gross"].value == "30000"


@pytest.mark.unit
def test_share_counts_found_and_blank_amounts_not_disclosed() -> None:
    facts = _by_key([OFS_SHARES])
    assert facts["issue.ofs_shares"].value == "12174046"
    assert facts["issue.ofs_value"].status == NOT_DISCLOSED
    assert facts["issue.total_size_gross"].status == NOT_DISCLOSED
    assert facts["issue.fresh_shares"].value == "0"


@pytest.mark.unit
@pytest.mark.parametrize(
    ("unit", "printed", "million"),
    [("crore", "1,250.00", "12500.00"), ("lakh", "4,500.00", "450.000")],
)
def test_crore_and_lakh_amounts_become_million(unit: str, printed: str, million: str) -> None:
    text = FRESH_AND_OFS.replace("₹25,000.0\nmillion", f"₹{printed}\n{unit}")
    facts = _by_key([text])
    assert facts["issue.fresh_issue_amount"].value == million


@pytest.mark.unit
def test_type_and_cells_that_disagree_give_nothing() -> None:
    # the type says pure OFS but the fresh column holds an amount: abstain, never guess
    text = PURE_OFS.replace(
        "Not applicable", "Up to [●] Equity Shares aggregating up to ₹5 million"
    )
    assert extract_cover_facts([text]) == []


@pytest.mark.unit
def test_no_cover_table_after_the_first_pages() -> None:
    assert extract_cover_facts(["", "", "", FRESH_AND_OFS]) == []


@pytest.mark.unit
def test_registrar_name_on_one_line_after_a_header() -> None:
    facts = _by_key([REGISTRAR_ONE_LINE])
    assert facts["issuer.registrar"].value == "Link Intime India Private Limited"


@pytest.mark.unit
def test_registrar_name_wrapped_with_former_name() -> None:
    facts = _by_key([REGISTRAR_WRAPPED])
    assert facts["issuer.registrar"].value == (
        "MUFG Intime India Private Limited (Formerly Link Intime India Private Limited)"
    )


@pytest.mark.unit
@pytest.mark.parametrize(
    ("text", "name"),
    [
        (FRESH_AND_OFS, "HDB FINANCIAL SERVICES LIMITED"),
        (PURE_OFS, "ENCUBE ETHICALS LIMITED"),
        (OFS_SHARES, "TONBO IMAGING INDIA LIMITED"),
    ],
)
def test_legal_name_above_the_cin_label_in_any_case(text: str, name: str) -> None:
    facts = {f.key: f for f in extract_facts([text])}
    assert facts["issuer.legal_name"].value == name


@pytest.mark.unit
@pytest.mark.parametrize(
    ("text", "promoters"),
    [
        (FRESH_AND_OFS, "HDFC BANK LIMITED"),
        (PURE_OFS, "MEHUL MADHUSUDAN SHAH"),
        (OFS_SHARES, "ANKIT KUMAR; ARVIND KONDANGI LAKSHMIKUMAR; CECILIA D’SOUZA"),
    ],
)
def test_promoters_in_both_cover_wordings(text: str, promoters: str) -> None:
    facts = {f.key: f for f in extract_facts([text])}
    assert facts["issuer.promoters"].value == promoters


@pytest.mark.unit
def test_cover_value_fills_a_key_the_offer_section_left_blank() -> None:
    offer_page = (
        "THE OFFER\nOffer Up to [●] Equity Shares of face value of ₹10 each "
        "aggregating up to ₹[●] million\n"
    )
    facts = [
        f for f in extract_facts([FRESH_AND_OFS, offer_page]) if f.key == "issue.total_size_gross"
    ]
    assert len(facts) == 1
    assert (facts[0].value, facts[0].page_index) == ("125000.0", 0)
    assert len(facts[0].candidates) >= 2  # the blank page stays as a candidate
