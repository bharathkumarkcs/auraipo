"""Extractive AI-draft note sections: verbatim sentences with pages, or "Not available"
(SYNTHETIC).
"""

from __future__ import annotations

import pytest
from app.outputs.note_extractive import (
    EXTRACTIVE_KEYS,
    aligned_year_ends,
    extractive_claims,
    extractive_unavailable,
)
from app.outputs.note_sections import plan_sections
from app.trust.citation import quote_on_page

pytestmark = pytest.mark.unit

TOC = (
    "TABLE OF CONTENTS\n"
    "SECTION I: GENERAL ........ 1\n"
    "OUR BUSINESS ........ 120\n"
    "OUR PROMOTERS AND PROMOTER GROUP ........ 180\n"
    "OUR MANAGEMENT ........ 160\n"
    "FINANCIAL INFORMATION ........ 200\n"
    "OTHER REGULATORY AND STATUTORY DISCLOSURES ........ 300\n"
    "OFFER STRUCTURE ........ 320\n"
)
BUSINESS = (
    "120\n"
    "OUR BUSINESS\n"
    "Overview\n"
    "We are a SYNTHETIC maker of widget housings for industrial customers in India. Our"
    " products are\n"
    "sold through a network of distributors across twelve states.\n"
    "We operate two manufacturing units with an installed capacity stated in this section.\n"
    "Our Strengths\n"
    "Long relationships with customers\n"
    "We have served our top customers for many years and they place repeat orders with us.\n"
    "Our Strategies\n"
    "Expand our distribution network\n"
    "We intend to add distributors in new states to widen the reach of our products.\n"
    "We also plan to raise capacity at our existing unit to meet demand from new customers.\n"
)
PROMOTERS = (
    "180\n"
    "OUR PROMOTERS AND PROMOTER GROUP\n"
    "The Promoters of our Company are Synthetic Person One and Synthetic Holdings Private"
    " Limited.\n"
    "As on the date of this Draft Red Herring Prospectus, our Promoters hold 7,500,000"
    " Equity Shares,\n"
    "constituting 75.00% of the issued, subscribed and paid-up Equity Share capital of our"
    " Company.\n"
)
RATING = (
    "300\n"
    "OTHER REGULATORY AND STATUTORY DISCLOSURES\n"
    "As the Offer is of Equity Shares, credit rating is not required for the Offer.\n"
)
ANCHOR = (
    "320\n"
    "OFFER STRUCTURE\n"
    "Our Company may, in consultation with the BRLMs, allocate up to 60% of the QIB Portion"
    " to Anchor\n"
    "Investors on a discretionary basis.\n"
)
PEERS = (
    "210\n"
    "Comparison of accounting ratios with listed industry peers\n"
    "There are no listed companies in India that engage in a business similar to that of our"
    " Company.\n"
)


def _pages() -> list[str]:
    return [TOC, BUSINESS, PROMOTERS, RATING, ANCHOR, PEERS]


def test_every_sentence_is_verbatim_on_its_page_and_labelled() -> None:
    pages = _pages()
    claims = extractive_claims(pages, file_name="SYNTHETIC.pdf")
    assert {"business_overview", "business_strategies", "promoter_background"} <= set(claims)
    for claim in claims.values():
        for part in (claim, *claim.extra):
            assert part.badge == "AI DRAFT"
            assert part.text.startswith("AI-draft, quoted from PDF page ")
            quote = part.text.split(": ", 1)[1].strip('"')
            assert quote_on_page(quote, pages[part.pdf_page_index])


def test_business_overview_quotes_the_overview_paragraph_not_the_contents_page() -> None:
    claims = extractive_claims(_pages(), file_name="SYNTHETIC.pdf")
    overview = claims["business_overview"]
    assert overview.pdf_page_index == 1
    assert "maker of widget housings" in overview.text


def test_strategies_strengths_promoters_rating_anchor_peers() -> None:
    claims = extractive_claims(_pages(), file_name="SYNTHETIC.pdf")
    texts = {k: " ".join(p.text for p in (c, *c.extra)) for k, c in claims.items()}
    assert "add distributors" in texts["business_strategies"]
    assert "75.00%" in texts["promoter_background"]
    assert "credit rating is not required" in texts["rating_agency"]
    assert "Anchor" in texts["anchor_assessment"]
    assert "no listed companies" in texts["peer_comparison"]
    assert "repeat orders" in texts["strengths"]


def test_missing_section_gives_not_available_and_no_claim() -> None:
    claims = extractive_claims([TOC, RATING], file_name="SYNTHETIC.pdf")
    assert "business_overview" not in claims
    reasons = extractive_unavailable(claims)
    assert reasons["business_overview"].reason.startswith("Not available")


def test_sentence_split_over_two_pages_is_not_quoted() -> None:
    first = "121\nOUR BUSINESS\nOverview\nWe are a SYNTHETIC company that makes"
    second = "122\nwidgets for customers.\n"
    claims = extractive_claims([first, second], file_name="SYNTHETIC.pdf")
    assert "business_overview" not in claims


def test_plan_sections_keeps_fact_claims_first_and_adds_extractive() -> None:
    plan = plan_sections([], _pages(), [], file_name="SYNTHETIC.pdf")
    assert plan.claims["business_overview"].badge == "AI DRAFT"
    assert set(EXTRACTIVE_KEYS) - set(plan.claims) == set(plan.unavailable) & set(EXTRACTIVE_KEYS)


def test_period_alignment_follows_latest_year_in_document() -> None:
    class Row:
        def __init__(self, key: str, period: str) -> None:
            self.field_key, self.period_key = key, period

    rows = [
        Row("fin.revenue_from_operations", "FULL_YEAR:2024-03-31"),
        Row("fin.revenue_from_operations", "FULL_YEAR:2023-03-31"),
        Row("fin.pat", "FULL_YEAR:2022-03-31"),
        Row("issuer.legal_name", "STATIC"),
    ]
    assert aligned_year_ends(rows) == ("2024-03-31", "2023-03-31", "2022-03-31")
    assert aligned_year_ends([]) == ("2026-03-31", "2025-03-31", "2024-03-31")


def test_period_alignment_ignores_a_lone_stub_period_end() -> None:
    """SYNTHETIC: one stub-period figure (June) must not move the note's year ends off March."""

    class Row:
        def __init__(self, key: str, period: str) -> None:
            self.field_key, self.period_key = key, period

    rows = [
        Row("fin.revenue_from_operations", "FULL_YEAR:2026-03-31"),
        Row("fin.revenue_from_operations", "FULL_YEAR:2025-03-31"),
        Row("fin.pat", "FULL_YEAR:2026-03-31"),
        Row("fin.pat", "FULL_YEAR:2025-03-31"),
        Row("fin.contingent_liabilities", "FULL_YEAR:2026-06-30"),
    ]
    assert aligned_year_ends(rows) == ("2026-03-31", "2025-03-31", "2024-03-31")


def test_period_alignment_follows_a_december_year_end() -> None:
    class Row:
        def __init__(self, key: str, period: str) -> None:
            self.field_key, self.period_key = key, period

    rows = [
        Row("fin.pat", "FULL_YEAR:2025-12-31"),
        Row("fin.pat", "FULL_YEAR:2024-12-31"),
        Row("fin.revenue_from_operations", "FULL_YEAR:2025-12-31"),
    ]
    assert aligned_year_ends(rows) == ("2025-12-31", "2024-12-31", "2023-12-31")
