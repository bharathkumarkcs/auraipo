"""Tests for A27/A28 critical offer-doc fields, allocation shares, net worth basis, Reader B."""

# ruff: noqa: E501

from __future__ import annotations

import json
from typing import Any

import pytest
from app.extract.facts import extract_facts
from app.extract.facts_common import FOUND, NOT_DISCLOSED
from app.llm.contracts import LLMRequest, Mode, ProviderResponse
from app.llm.providers import local_config
from app.llm.router import Router, RouterSettings
from app.rag.reader_b import InMemoryCandidateStore, ReaderB


class _StubProvider:
    def __init__(self, payloads: dict[str, list[dict[str, Any]]]) -> None:
        self.config = local_config("stub", "test-stub")
        self._payloads = payloads

    def complete(self, request: LLMRequest) -> ProviderResponse:
        for field_key, items in self._payloads.items():
            if field_key in request.user:
                return ProviderResponse(text=json.dumps({"items": items}))
        return ProviderResponse(text=json.dumps({"items": []}))


@pytest.mark.unit
def test_pure_ofs_vs_fresh_issue_and_allocation_fields() -> None:
    pure_ofs_pages = [
        (
            "SYNTHETIC TECH LIMITED\n"
            "OFFER SUMMARY\n"
            "Offer of up to 10,000,000 Equity Shares of face value of ₹2 each aggregating to ₹5,000.00 million\n"
        ),
        (
            "THE OFFER\n"
            "The Offer comprises:\n"
            "Offer for Sale (1) Up to 10,000,000 Equity Shares of face value of ₹2 each aggregating to ₹[●] million\n"
            "A) QIB Portion Not more than 5,000,000 Equity Shares bearing face value ₹2 each\n"
            "1. Anchor Investor Portion Up to 3,000,000 Equity Shares of face value ₹2 each\n"
            "B) Non-Institutional Portion Not less than 1,500,000 Equity Shares bearing face value ₹2 each\n"
            "C) Retail Portion Not less than 3,500,000 Equity Shares bearing face value ₹2 each\n"
            "Not more than 50% of the Net Offer shall be available for allocation to QIBs.\n"
            "Not less than 15% of the Net Offer shall be available for allocation to Non-Institutional Bidders.\n"
            "Not less than 35% of the Net Offer shall be available for allocation to Retail Individual Bidders.\n"
            "Use of proceeds of the Offer Our Company will not receive any portion of the proceeds from the Offer.\n"
        ),
    ]
    facts = {f.key: f for f in extract_facts(pure_ofs_pages)}

    assert facts["issue.fresh_issue_amount"].value == "0"
    assert facts["issue.fresh_shares"].value == "0"
    assert facts["issue.total_size_gross"].value == "5000.00"
    assert facts["issue.qib_pct"].value == "50"
    assert facts["issue.nii_pct"].value == "15"
    assert facts["issue.retail_pct"].value == "35"
    assert facts["issue.qib_shares"].value == "5000000"
    assert facts["issue.anchor_portion_shares"].value == "3000000"
    assert facts["issue.nii_shares"].value == "1500000"
    assert facts["issue.retail_shares"].value == "3500000"


@pytest.mark.unit
def test_fresh_issue_with_blank_allocation_shares_marks_not_disclosed() -> None:
    pages = [
        (
            "THE OFFER\n"
            "The Offer comprises:\n"
            "Fresh Issue Up to [●] Equity Shares aggregating to ₹2,500.00 million\n"
            "Offer for Sale Up to 4,000,000 Equity Shares aggregating to ₹[●] million\n"
            "A) QIB Portion Not more than [●] Equity Shares\n"
            "1. Anchor Investor Portion Up to [●] Equity Shares\n"
            "B) Non-Institutional Portion Not less than [●] Equity Shares\n"
            "C) Retail Portion Not less than [●] Equity Shares\n"
        )
    ]
    facts = {f.key: f for f in extract_facts(pages)}

    assert facts["issue.fresh_issue_amount"].value == "2500.00"
    assert facts["issue.fresh_shares"].status == NOT_DISCLOSED
    assert facts["issue.qib_shares"].status == NOT_DISCLOSED
    assert facts["issue.anchor_portion_shares"].status == NOT_DISCLOSED
    assert facts["issue.nii_shares"].status == NOT_DISCLOSED
    assert facts["issue.retail_shares"].status == NOT_DISCLOSED


@pytest.mark.unit
def test_net_worth_states_closing_or_average_and_scope_never_guesses_silently() -> None:
    explicit_pages = [
        (
            "OTHER FINANCIAL INFORMATION\n"
            "The details derived from our Restated Consolidated Financial Statements are below:\n"
            "Particulars As at March 31, 2026 As at March 31, 2025\n"
            "Net Worth (in ₹ million) 5,531.59 4,901.38\n"
        ),
        (
            "BASIS FOR OFFER PRICE\n"
            "Derived from Restated Standalone Financial Information:\n"
            "Weighted Average Net Worth (in ₹ million) 3,200.00\n"
        ),
    ]
    facts = [f for f in extract_facts(explicit_pages) if f.key.startswith("fin.net_worth")]
    assert len(facts) >= 2
    by_key = {f.key: f for f in facts}
    f_closing = by_key["fin.net_worth[2026-03-31]"]
    assert f_closing.value == "5531.59"
    assert "closing" in f_closing.basis
    assert "Restated Consolidated" in f_closing.basis

    f_avg = by_key["fin.net_worth[average]"]
    assert f_avg.value == "3200.00"
    assert "average" in f_avg.basis
    assert "Restated Standalone" in f_avg.basis

    # Missing scope (neither consolidated nor standalone) -> never pick silently
    ambiguous_pages = [
        (
            "OTHER FINANCIAL INFORMATION\n"
            "Particulars As at March 31, 2026\n"
            "Net Worth (in ₹ million) 1,250.00\n"
        )
    ]
    amb_facts = [f for f in extract_facts(ambiguous_pages) if f.key.startswith("fin.net_worth")]
    assert amb_facts == []


@pytest.mark.unit
def test_post_offer_capital_fields_extract_or_mark_not_disclosed() -> None:
    disclosed_pages = [
        (
            "CAPITAL STRUCTURE\n"
            "Shareholding Pattern pre-Offer and post-Offer\n"
            "Category Pre-Offer % Post-Offer Shares Post-Offer %\n"
            "Promoters and Promoter Group (A) 75.00% 45,000,000 55.00%\n"
            "Public (B) 25.00% 36,818,182 45.00%\n"
        )
    ]
    facts = {f.key: f for f in extract_facts(disclosed_pages)}
    assert facts["cap.promoter_post_pct"].value == "55.00"
    assert facts["cap.public_post_shares"].value == "36818182"
    assert facts["cap.public_post_pct"].value == "45.00"

    blank_pages = [
        (
            "CAPITAL STRUCTURE\n"
            "Category Pre-Offer % Post-Offer Shares Post-Offer %\n"
            "Promoters and Promoter Group (A) 75.00% [●] [●]\n"
            "Public (B) 25.00% [●] [●]\n"
        )
    ]
    blank_facts = {f.key: f for f in extract_facts(blank_pages)}
    assert blank_facts["cap.promoter_post_pct"].status == NOT_DISCLOSED
    assert blank_facts["cap.public_post_shares"].status == NOT_DISCLOSED
    assert blank_facts["cap.public_post_pct"].status == NOT_DISCLOSED


@pytest.mark.unit
def test_prose_heavy_fields_via_reader_b_stub_and_rejection_checks() -> None:
    page_text = (
        "INDUSTRY OVERVIEW & OBJECTS\n"
        "The Company operates in Defence Electronics and Electro-Optics Systems.\n"
        "Objects of the Offer: Capital expenditure INR 450.00 million (60%); Debt repayment INR 300.00 million (40%).\n"
        "Summary of Outstanding Litigation: Total 14 criminal and civil cases pending against Company and Promoters.\n"
    )
    stub = _StubProvider(
        {
            "issuer.industry": [
                {
                    "field_key": "issuer.industry",
                    "value_text": "Defence Electronics and Electro-Optics Systems",
                    "unit_text": None,
                    "period_text": None,
                    "basis_text": None,
                    "quote": "The Company operates in Defence Electronics and Electro-Optics Systems.",
                    "page_marker": 4,
                },
                {
                    "field_key": "obj.items",
                    "value_text": "Capital expenditure INR 450.00 million (60%)",
                    "unit_text": None,
                    "period_text": None,
                    "basis_text": None,
                    "quote": "Objects of the Offer: Capital expenditure INR 450.00 million (60%); Debt repayment INR 300.00 million (40%).",
                    "page_marker": 4,
                },
                {
                    "field_key": "lit.total_cases_count",
                    "value_text": "14",
                    "unit_text": None,
                    "period_text": None,
                    "basis_text": None,
                    "quote": "Summary of Outstanding Litigation: Total 14 criminal and civil cases pending against Company and Promoters.",
                    "page_marker": 4,
                },
                {
                    # Unquoted hallucination must be rejected by citation check
                    "field_key": "lit.total_cases_count",
                    "value_text": "99",
                    "unit_text": None,
                    "period_text": None,
                    "basis_text": None,
                    "quote": "Total 99 pending cases.",
                    "page_marker": 4,
                },
            ]
        }
    )
    router = Router(providers=[stub], settings=RouterSettings(mode=Mode.LOCAL))
    sink = InMemoryCandidateStore()
    reader = ReaderB(router, sink)

    outcome = reader.read_page(
        deal_id="syn-a28",
        page_index=4,
        text=page_text,
        fields=["issuer.industry", "obj.items", "lit.total_cases_count"],
        rule_candidates=0,
    )

    assert [p.field_key for p in outcome.proposed] == [
        "issuer.industry",
        "obj.items",
        "lit.total_cases_count",
    ]
    assert all(p.state == "PROPOSED" for p in outcome.proposed)
    assert len(outcome.rejected) == 1
    assert outcome.rejected[0].field_key == "lit.total_cases_count"
    assert FOUND == "FOUND"


@pytest.mark.unit
def test_net_worth_printed_in_whole_millions_is_read_with_its_scope() -> None:
    pages = [
        (
            "OTHER FINANCIAL INFORMATION\n"
            "The details derived from our Restated Consolidated Financial Information are below:\n"
            "Particulars As at March 31, 2026 As at March 31, 2025\n"
            "Net Worth (in ₹ million) 5,531 4,901\n"
        )
    ]
    facts = {f.key: f for f in extract_facts(pages) if f.key.startswith("fin.net_worth")}
    assert facts["fin.net_worth[2026-03-31]"].value == "5531"
    assert facts["fin.net_worth[2025-03-31]"].value == "4901"


@pytest.mark.unit
def test_net_worth_line_ending_in_a_date_is_not_read_as_amounts() -> None:
    pages = [
        (
            "Derived from Restated Consolidated Financial Information:\n"
            "Particulars As at March 31, 2026\n"
            "Net Worth as at March 31, 2026\n"
        )
    ]
    assert [f for f in extract_facts(pages) if f.key.startswith("fin.net_worth")] == []


@pytest.mark.unit
def test_pure_offer_for_sale_cites_the_printed_words_not_a_paraphrase() -> None:
    page = (
        "THE OFFER\nThe Offer comprises: Offer for Sale of 1,000 Equity Shares.\n"
        "The Company will not receive any proceeds from the Offer.\n"
    )
    facts = {f.key: f for f in extract_facts([page]) if f.key.startswith("issue.fresh")}
    assert facts["issue.fresh_issue_amount"].value == "0"
    for fact in facts.values():
        assert "will not receive any proceeds from the Offer" in fact.evidence
        assert fact.evidence.startswith("The Offer comprises: Offer for Sale")


CONTINGENT_PAGE = (
    "SUMMARY OF CONTINGENT LIABILITIES\n"
    "A summary of our contingent liabilities as at March 31, 2026, derived from our Restated\n"
    "Consolidated Financial Information, is set forth below:\n"
    "(₹ in million)\n"
    "Particulars As at March 31, 2026\n"
    "Income tax 8\nSales tax liability 65\nTotal contingent liabilities 81\n"
)


@pytest.mark.unit
def test_total_contingent_liabilities_is_read_with_its_date_and_scope() -> None:
    facts = {f.key: f for f in extract_facts([CONTINGENT_PAGE])}
    fact = facts["fin.contingent_liabilities[2026-03-31]"]
    assert fact.value == "81"
    assert fact.period == "2026-03-31"
    assert "Consolidated" in fact.basis
    assert fact.unit == "INR million"
    assert fact.evidence.endswith("Total contingent liabilities 81")


@pytest.mark.unit
def test_contingent_liabilities_without_a_stated_scope_is_labelled_not_guessed() -> None:
    page = CONTINGENT_PAGE.replace(
        "Restated\nConsolidated Financial Information", "Financial Information"
    )
    facts = [f for f in extract_facts([page]) if f.key.startswith("fin.contingent")]
    assert len(facts) == 1 and "scope not stated" in facts[0].basis


@pytest.mark.unit
def test_a_contingent_total_with_a_different_number_of_dates_is_not_read() -> None:
    page = CONTINGENT_PAGE.replace(
        "Total contingent liabilities 81", "Total contingent liabilities 81 90"
    )
    assert not [f for f in extract_facts([page]) if f.key.startswith("fin.contingent")]


EBITDA_PAGE = (
    "KEY PERFORMANCE INDICATORS derived from our Restated Consolidated Financial Information\n"
    "Particulars As of/ For the three months ended June 30, 2026\n"
    "As of/ For the year ended March 31, 2026 2025 2024\n"
    "Revenue from operations (₹ million) 360.08 3,626.48 4,690.80 4,281.89\n"
    "EBITDA(5) (₹ million) (130.37) 1,046.18 1,390.64 1,123.24\n"
    "EBITDA Margin (%) (36.21) 28.85 29.65 26.23\n"
)


@pytest.mark.unit
def test_disclosed_ebitda_is_read_per_full_year_and_skips_the_quarter_column() -> None:
    facts = {f.key: f for f in extract_facts([EBITDA_PAGE]) if "ebitda" in f.key}
    assert facts["fin.ebitda_disclosed[2026-03-31]"].value == "1046.18"
    assert facts["fin.ebitda_disclosed[2024-03-31]"].value == "1123.24"
    assert not any("2026-06-30" in k for k in facts)
    assert "Consolidated" in facts["fin.ebitda_disclosed[2025-03-31]"].basis
    assert not any("margin" in k for k in facts)


@pytest.mark.unit
def test_ebitda_without_a_printed_scope_is_labelled_not_guessed() -> None:
    page = EBITDA_PAGE.replace("Consolidated ", "")
    fact = {f.key: f for f in extract_facts([page])}["fin.ebitda_disclosed[2026-03-31]"]
    assert "scope not stated" in fact.basis


@pytest.mark.unit
def test_ebitda_row_with_unmatched_column_count_is_not_read() -> None:
    page = EBITDA_PAGE.replace("1,123.24", "1,123.24 55.00")
    assert not [f for f in extract_facts([page]) if "ebitda" in f.key]


@pytest.mark.unit
def test_net_worth_under_a_financial_year_ended_heading_uses_only_the_table_dates() -> None:
    pages = [
        "The computation, derived from the Restated Consolidated Financial Information, as at\n"
        "March 31, 2024, March 31, 2023 and March 31, 2022 is set forth below:\n"
        "Particulars For the financial year ended\n"
        "March 31, 2024 March 31, 2023 March 31, 2022\n"
        "Net tangible assets (A) (₹ in million)(1)\n1,24,541.0 1,01,714.2 82,740.6\n"
        "Net worth (C) (₹ in million)(3) 1,28,027.6 1,04,360.9 84,885.6\n"
    ]
    facts = {f.key: f.value for f in extract_facts(pages) if f.key.startswith("fin.net_worth")}
    assert facts == {
        "fin.net_worth[2024-03-31]": "128027.6",
        "fin.net_worth[2023-03-31]": "104360.9",
        "fin.net_worth[2022-03-31]": "84885.6",
    }


@pytest.mark.unit
def test_ebitda_header_where_the_quarter_and_year_dates_interleave_keeps_columns_apart() -> None:
    page = (
        "Derived from our Restated Consolidated Financial Information\n"
        "Particulars As of/ For the three months ended June 30,\n"
        "As of/ For the year ended March 31,\n"
        "2026 2026 2025 2024\n"
        "EBITDA (₹ million) (130.37) 1,046.18 1,390.64 1,123.24\n"
    )
    facts = {f.key: f.value for f in extract_facts([page]) if "ebitda" in f.key}
    assert facts == {
        "fin.ebitda_disclosed[2026-03-31]": "1046.18",
        "fin.ebitda_disclosed[2025-03-31]": "1390.64",
        "fin.ebitda_disclosed[2024-03-31]": "1123.24",
    }
