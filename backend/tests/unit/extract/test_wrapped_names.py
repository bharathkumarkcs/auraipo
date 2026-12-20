"""Names that wrap over several lines, and report titles, in the cover tables (SYNTHETIC text)."""

from __future__ import annotations

import pytest
from app.extract.facts_text import _entities, _industry

pytestmark = pytest.mark.unit

HDB_SHAPE = """NAME AND LOGO OF THE BRLM CONTACT PERSON E-MAIL AND TELEPHONE
Alpha Advisors Limited
Person One E-mail: one@example.test
Tel: +91 22 0000 0000
Beta Securities India Limited
Person Two E-mail:
two@example.test
Tel: + 91 22 0000 0001
Gamma Sachs (India) Securities Private
Limited
Person Three E-mail: three@example.test
Tel: +91 22 0000 0002
Delta Securities and Capital Markets (India)
Private Limited
Person Four / Person Five E-mail: four@example.test
"""

ENCUBE_SHAPE = """NAME AND LOGO OF THE BRLM CONTACT PERSON TELEPHONE AND E-MAIL
Alpha Advisors
Limited Person One Telephone: +91 22 0000 0000E-mail: one@example.test
Omega Capital
Limited
Person Two/ Person
Six
Telephone: +91 22 0000 0001
E-mail: two@example.test
Kappa Mahindra
Capital Company
Limited
Person Seven Telephone: +91 22 0000 0002
"""


def test_names_wrapped_onto_a_second_line_are_joined() -> None:
    assert _entities(HDB_SHAPE).split("; ") == [
        "Alpha Advisors Limited",
        "Beta Securities India Limited",
        "Gamma Sachs (India) Securities Private Limited",
        "Delta Securities and Capital Markets (India) Private Limited",
    ]


def test_names_wrapped_over_three_lines_and_followed_by_a_person_are_joined() -> None:
    assert _entities(ENCUBE_SHAPE).split("; ") == [
        "Alpha Advisors Limited",
        "Omega Capital Limited",
        "Kappa Mahindra Capital Company Limited",
    ]


def test_an_industry_report_title_gives_its_subject() -> None:
    title = "Independent Market Assessment of the Global Topical Pharma Market and Contract Services"  # noqa: E501
    assert _industry(title) == "Topical Pharma Market and Contract Services"
    assert (
        _industry("Assessment of the Indian Defence Electronics Industry") == "Defence Electronics"
    )


def test_a_name_whose_second_line_opens_with_the_country_in_brackets_is_joined() -> None:
    block = "Epsilon Financial Advisory and Securities\n(India) Private Limited\nPerson E-mail: p@example.test\n"  # noqa: E501
    assert _entities(block) == "Epsilon Financial Advisory and Securities (India) Private Limited"


NO_SUFFIX = """NAME AND LOGO OF THE BRLM CONTACT PERSON E-MAIL AND TELEPHONE
Alpha Advisors Limited
Person One E-mail: one@example.test
Tel: +91 22 0000 0000
Sigma Paribas
Person Two E-mail: two@example.test
Tel: +91 22 0000 0001
Beta Securities Limited
Person Three E-mail: three@example.test
"""


def test_a_name_without_a_company_suffix_is_read_when_it_sits_between_contact_blocks() -> None:
    assert _entities(NO_SUFFIX).split("; ") == [
        "Alpha Advisors Limited",
        "Sigma Paribas",
        "Beta Securities Limited",
    ]


def test_a_person_line_is_never_taken_for_a_name() -> None:
    block = "HEADER E-mail\nAlpha Advisors Limited\nPerson One\nE-mail: one@example.test\nTel: +91 1\n"  # noqa: E501
    assert _entities(block) == "Alpha Advisors Limited"
