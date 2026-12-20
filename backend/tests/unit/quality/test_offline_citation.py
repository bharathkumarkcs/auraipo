"""Item 6: the page of a model's quote is found by code, never trusted from the model's number."""

from __future__ import annotations

import pytest
from eval.offline.page_citation import find_quote_page

PAGES = {
    10: "Alpha Limited was incorporated in the year 1990.\nIts office is in Pune.",
    11: "The registered office is situated at Gate 4, Pune 411001.\nSee page 10.",
    12: "Alpha Limited was incorporated in the year 1990.",
}


@pytest.mark.unit
def test_quote_found_on_exactly_one_page_gives_that_page() -> None:
    assert find_quote_page("registered office is situated at Gate 4", PAGES) == 11


@pytest.mark.unit
def test_quote_on_two_pages_is_ambiguous_and_gives_no_page() -> None:
    assert find_quote_page("Alpha Limited was incorporated in the year 1990", PAGES) is None


@pytest.mark.unit
def test_a_paraphrased_quote_is_not_found() -> None:
    assert find_quote_page("The office of the company is at Gate 4 in Pune", PAGES) is None


@pytest.mark.unit
def test_empty_quote_gives_no_page() -> None:
    assert find_quote_page("   ", PAGES) is None


@pytest.mark.unit
def test_matching_ignores_spacing_and_line_breaks_but_not_case() -> None:
    assert find_quote_page("registered  office\nis situated at Gate 4", PAGES) == 11
    assert find_quote_page("registered OFFICE is situated at Gate 4", PAGES) is None
