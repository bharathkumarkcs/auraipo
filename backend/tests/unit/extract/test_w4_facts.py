"""Wave 4: cover-page name rules for other layouts (SYNTHETIC pages, invented issuers)."""

# ruff: noqa: E501

from __future__ import annotations

import pytest
from app.extract.facts import extract_facts

pytestmark = pytest.mark.unit


def value(pages: list[str], key: str) -> str | None:
    for fact in extract_facts(pages):
        if fact.key == key and fact.value is not None:
            return fact.value
    return None


@pytest.mark.parametrize(
    "line",
    ["100% Book Built Issue", "100% Book Building Issue", "75% Book Built Offer"],
)
def test_issue_type_wording_book_built_issue(line: str) -> None:
    assert value([f"DRAFT RED HERRING PROSPECTUS\n{line}\n(Please read)"], "issue.type") == line


def test_company_name_followed_by_cin_on_one_line() -> None:
    page = "(Please scan this QR code)\nZENITH WIDGETS LIMITED CIN: U17299MH2006PTC164026\nDRAFT RED HERRING PROSPECTUS"
    assert (value([page], "issuer.legal_name") or "").upper() == "ZENITH WIDGETS LIMITED"


def test_company_name_then_formerly_line_then_cin() -> None:
    page = "ZENITH WIDGETS LIMITED\n(Formerly known as Zenith Widgets Private Limited)\nCorporate Identity Number: U17299MH2006PTC164026"
    assert (value([page], "issuer.legal_name") or "").upper() == "ZENITH WIDGETS LIMITED"


BRLM_PAGE = (
    "DETAILS OF THE BOOK RUNNING LEAD MANAGERS\nName of the BRLMs and logo Contact Person(s) Email and Telephone\n"
    "Alpha Advisory Services \nLimited\nA Person Email: ipo@alpha.example\nTel: +91-22-0000 0000\n"
    "Beta Capital Markets \nPrivate Limited\nB Person Email: ipo@beta.example\nTel: +91-22-1111 1111\n"
    "REGISTRAR TO THE OFFER\nName of the Registrar Contact Person Email and Telephone\n"
    "Gamma Registry Private \nLimited (Formerly Delta Registry Private Limited)\nC Person\nBID/OFFER PERIOD\n"
)


def test_lead_managers_under_a_details_heading_with_wrapped_names() -> None:
    assert (
        value([BRLM_PAGE], "issuer.brlm")
        == "Alpha Advisory Services Limited; Beta Capital Markets Private Limited"
    )


def test_single_lead_manager_heading_with_the_name_in_capitals() -> None:
    page = (
        "BOOK RUNNING LEAD MANAGER TO THE ISSUE \nName and Logo Contact Person Email & Telephone \n"
        "OMEGA SECURITIES LIMITED Some Person Email: ib@omega.example \nTel. No.: +91-22- 49060000 \n"
        "REGISTRAR TO THE ISSUE \nName and Logo Contact Person Email & Telephone \nPI REGISTRY \nPRIVATE LIMITED \nPerson\n"
        "BID/ISSUE PERIOD\n"
    )
    assert (value([page], "issuer.brlm") or "").lower() == "omega securities limited"


def test_registrar_header_row_with_an_ampersand_is_not_part_of_the_name() -> None:
    page = (
        "REGISTRAR TO THE ISSUE\nName And Logo Contact Person Email & Telephone\n"
        "Kappa Technologies Limited\nM. Person Email: x@kappa.example\nBID/ISSUE PERIOD\n"
    )
    assert value([page], "issuer.registrar") == "Kappa Technologies Limited"


def test_registrar_name_in_capitals_over_wrapped_lines() -> None:
    page = (
        "REGISTRAR TO THE ISSUE \nName and Logo Contact Person Email & Telephone \nPI REGISTRY \nPRIVATE LIMITED \n"
        "(Formerly Link Registry Private \nLimited) \nA Person\nBID/ISSUE PERIOD\n"
    )
    assert (
        (value([page], "issuer.registrar") or "").upper().startswith("PI REGISTRY PRIVATE LIMITED")
    )


def test_issue_type_line_with_a_leading_blank_and_crlf() -> None:
    assert (
        value(
            ["DRAFT RED HERRING PROSPECTUS\r\n 100% Book Built Issue\r\n(Please scan)"],
            "issue.type",
        )
        == "100% Book Built Issue"
    )


def test_company_name_with_formerly_line_blank_line_and_crlf() -> None:
    page = "(This DRHP)\r\nZENITH WIDGETS (I) LIMITED\r\n(Formerly Known as Zenith Widgets (I) Private Limited)\r\n \r\nCorporate Identity Numbers: U41002MH2025PLC442318\r\n"
    assert (value([page], "issuer.legal_name") or "").upper() == "ZENITH WIDGETS (I) LIMITED"


def test_lead_manager_block_ends_at_a_details_of_the_registrar_heading() -> None:
    page = (
        "DETAILS OF THE BOOK RUNNING LEAD MANAGER\r\nName and Logo Contact Person Email and Telephone\r\n"
        "Omega Corporate Advisors Private Limited\r\nA Person\r\nDETAILS OF THE REGISTRAR TO THE ISSUE\r\nName and Logo\r\n"
    )
    assert value([page], "issuer.brlm") == "Omega Corporate Advisors Private Limited"


def test_person_name_under_a_logo_only_lead_manager_table_is_not_a_company() -> None:
    page = (
        "BOOK RUNNING LEAD MANAGER\nName of Book Running Lead Manager and Logo Contact Person Email and Telephone\n"
        "Ravi Kumar\nE-mail: mb@lead.example;\nTelephone: +91 22 0000 0000\n"
        "REGISTRAR TO THE OFFER\nName of Registrar and logo Contact Person Email and Telephone\n"
        "Anil Mehta\nE-mail: ipo@reg.example;\nTelephone: 022 0000 0000\nBID/OFFER PROGRAMME\n"
    )
    assert value([page], "issuer.brlm") is None
    assert value([page], "issuer.registrar") is None


def test_two_column_heading_gives_lead_manager_first_and_registrar_second() -> None:
    page = (
        "BOOK RUNNING LEAD MANAGER REGISTRAR TO THE OFFER\n"
        "Sigma Capital Private Limited\nA/ 1, Some Road, Mumbai.\nContact Person: A Person\n"
        "Tau Registry Services Private Limited \nOffice 2, Some Road, Pune.\nContact Person: B Person\n"
    )
    assert value([page], "issuer.brlm") == "Sigma Capital Private Limited"
    assert value([page], "issuer.registrar") == "Tau Registry Services Private Limited"


@pytest.mark.parametrize(
    ("label", "expected"),
    [
        ("Net Worth", "fin.net_worth"),
        ("EBITDA", "fin.ebitda_disclosed"),
        ("PAT", "fin.pat"),
    ],
)
def test_key_figure_rows_inside_an_income_table_use_the_summary_labels(
    label: str, expected: str
) -> None:
    from app.extract.financials import map_label
    from app.extract.statements import Statement

    assert map_label(label, Statement.PNL) == expected
    assert map_label("Net worth margin of safety", Statement.PNL) is None


def test_offer_for_sale_share_count_in_a_capitalised_sentence() -> None:
    page = (
        "THE OFFER COMPRISES OF A FRESH ISSUE OF UP TO [●] EQUITY SHARES AND AN OFFER FOR SALE OF UP TO "
        "1,234,500 EQUITY SHARES OF FACE VALUE OF ₹ 10EACH AGGREGATING UP TO ₹ [●] MILLION"
    )
    assert value([page], "issue.ofs_shares") == "1234500"


def test_an_illustrative_price_band_in_the_bidding_example_is_not_the_price_band() -> None:
    page = "Bidders can bid at any price within the Price Band. For instance, assume a Price Band of ₹20 to ₹ 24 per share, Issue size of 3,000"
    assert value([page], "issue.price_floor") is None
    assert value([page], "issue.price_cap") is None
    real = "The Issue is at a Price Band of ₹ 100 to ₹ 105 per Equity Share."
    assert value([real], "issue.price_floor") == "100"
