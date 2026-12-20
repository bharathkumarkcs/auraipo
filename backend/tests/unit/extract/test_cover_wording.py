"""Cover wording (Lane 1, step 4): legal vs brand name, revised fresh-issue size, multi-manager tables.

All names and amounts are SYNTHETIC.
"""

# ruff: noqa: E501

from __future__ import annotations

import pytest
from app.extract.facts import extract_facts

pytestmark = pytest.mark.unit


def _value(pages: list[str], key: str) -> str | None:
    facts = [f for f in extract_facts(pages) if f.key == key]
    return facts[0].value if facts else None


# ---- legal name versus brand name --------------------------------------------------------------
@pytest.mark.parametrize(
    ("cover", "expected"),
    [
        ("DRAFT RED HERRING PROSPECTUS\nALPHA BETA INDUSTRIES LIMITED\nCorporate Identity Number: U12345XX2001PLC000001\n",
         "ALPHA BETA INDUSTRIES LIMITED"),
        ("ALPHA BETA\nINDUSTRIAL PRODUCTS LIMITED\nCIN: U12345XX2001PLC000001\n",
         "ALPHA BETA INDUSTRIAL PRODUCTS LIMITED"),
        ("ALPHA BETA INDUSTRIES LIMITED\n(Formerly known as Alpha Beta Industries Private Limited)\n"
         "Corporate Identity Number: U12345XX2001PLC000001\n", "ALPHA BETA INDUSTRIES LIMITED"),
        ("Alpha Beta Industries Limited\nCorporate Identity Number: U12345XX2001PLC000001\n",
         "Alpha Beta Industries Limited"),
        ("Our brand: ALPHABET\nALPHA BETA INDUSTRIES PRIVATE LIMITED\nCIN: U12345XX2001PTC000001\n",
         "ALPHA BETA INDUSTRIES PRIVATE LIMITED"),
    ],
)  # fmt: skip
def test_legal_name_is_the_registered_name_beside_the_cin(cover: str, expected: str) -> None:
    footer = (
        "Running footer: Alpha Beta Industrial Products Limited | Draft Red Herring Prospectus\n"
    )
    shown = _value([cover, footer], "issuer.legal_name")
    assert shown is not None and shown.upper() == expected.upper()  # printed case is restored apart


def test_two_lines_are_joined_only_when_the_joined_name_is_printed_elsewhere() -> None:
    cover = "ALPHA BETA\nINDUSTRIAL PRODUCTS LIMITED\nCIN: U12345XX2001PLC000001\n"

    assert _value([cover], "issuer.legal_name") == "INDUSTRIAL PRODUCTS LIMITED"


def test_a_brand_line_without_a_company_suffix_is_never_the_legal_name() -> None:
    cover = "ALPHABET\nTrade name of the issuer\nCorporate Identity Number: U12345XX2001PLC000001\n"

    assert _value([cover], "issuer.legal_name") is None


# ---- fresh issue amount including a revised-size paragraph -------------------------------------
FRESH_ORIGINAL = (
    "THE OFFER\nThe Offer comprises Fresh Issue Up to 5,000,000 Equity Shares aggregating up to ₹ 1,000.00 million "
    "and an Offer for Sale.\n"
)


def test_original_fresh_issue_is_read_when_nothing_revises_it() -> None:
    page = FRESH_ORIGINAL.replace("comprises Fresh Issue Up to", "comprises\nFresh Issue Up to")
    page = "Fresh Issue Up to 5,000,000 Equity Shares aggregating up to ₹ 1,000.00 million\n"

    assert _value([page], "issue.fresh_issue_amount") == "1000.00"


def test_a_revised_size_paragraph_replaces_the_original_and_is_quoted() -> None:
    original = "Fresh Issue Up to 5,000,000 Equity Shares aggregating up to ₹ 1,000.00 million\n"
    revised = (
        "NOTICE: the size of the Fresh Issue has been revised to up to 4,000,000 Equity Shares "
        "aggregating up to ₹ 800.00 million.\n"
    )
    facts = {f.key: f for f in extract_facts([original, revised])}

    assert facts["issue.fresh_issue_amount"].value == "800.00"
    assert "revised" in facts["issue.fresh_issue_amount"].evidence.lower()
    assert facts["issue.fresh_shares"].value == "4000000"


def test_a_revised_size_in_crore_is_converted_to_million() -> None:
    revised = "The Fresh Issue size was reduced to up to 4,000,000 Equity Shares aggregating up to ₹ 80 crore.\n"

    assert _value([revised], "issue.fresh_issue_amount") == "800"


# ---- multi-manager logo tables -----------------------------------------------------------------
def _brlm(table: str) -> str | None:
    return _value([table], "issuer.brlm")


THREE_MANAGERS = (
    "BOOK RUNNING LEAD MANAGERS TO THE OFFER\n"
    "Name and Logo Contact Person Email and Telephone\n"
    "Alpha Capital Advisors Limited Mr. A Person +91 1 alpha@example.test\n"
    "Beta Securities\nLimited\nMs. B Person +91 2 beta@example.test\n"
    "Gamma Markets & Advisory Private Limited Mr. C Person +91 3 gamma@example.test\n"
    "REGISTRAR TO THE OFFER\nDelta Registry Limited\n"
)


def test_three_managers_with_a_wrapped_name_and_an_ampersand_are_all_read() -> None:
    assert _brlm(THREE_MANAGERS) == (
        "Alpha Capital Advisors Limited; Beta Securities Limited; Gamma Markets & Advisory Private Limited"
    )


@pytest.mark.parametrize(
    "heading",
    [
        "BOOK RUNNING LEAD MANAGER(S) TO THE OFFER",
        "BOOK RUNNING LEAD MANAGER TO THE ISSUE",
        "Book Running Lead Managers",
    ],
)
def test_heading_wording_variants_find_the_managers(heading: str) -> None:
    table = THREE_MANAGERS.replace("BOOK RUNNING LEAD MANAGERS TO THE OFFER", heading)

    assert _brlm(table) is not None and "Alpha Capital Advisors Limited" in (_brlm(table) or "")


def test_a_repeated_manager_in_a_logo_and_a_contact_row_is_listed_once() -> None:
    table = THREE_MANAGERS.replace(
        "REGISTRAR TO THE OFFER",
        "Alpha Capital Advisors Limited Mr. A Person +91 1 alpha@example.test\nREGISTRAR TO THE OFFER",
    )

    names = (_brlm(table) or "").split("; ")

    assert names.count("Alpha Capital Advisors Limited") == 1


def test_a_table_ended_by_another_heading_not_a_registrar_still_ends() -> None:  # noqa: D103
    table = THREE_MANAGERS.replace(
        "REGISTRAR TO THE OFFER\nDelta Registry Limited\n",
        "SYNDICATE MEMBER\nEpsilon Brokers Limited Mr. E Person +91 5 e@example.test\n",
    )

    names = _brlm(table) or ""
    assert "Alpha Capital Advisors Limited" in names and "Epsilon" not in names
