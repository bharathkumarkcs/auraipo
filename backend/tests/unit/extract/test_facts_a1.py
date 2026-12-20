"""Synthetic-text tests for Task A1: table headers, D10 evidence pages, rules, and scorer."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest
from app.extract.facts import extract_facts
from app.extract.facts_common import NOT_DISCLOSED, Fact

ROOT = Path(__file__).resolve().parents[4]


def _by_key(pages: list[str]) -> dict[str, Fact]:
    return {f.key: f for f in extract_facts(pages)}


@pytest.mark.unit
def test_shareholding_skips_repeated_page_number_and_column_header() -> None:
    page1 = (
        "Promoters (A)\n"
        "Alpha One 1,000 2.00 10.00 [●] [●]\n"
        "Total (A) 1,000 2.00 10.00 [●] [●]\n"
    )
    page2 = (
        "116\n"
        "Name of Shareholder Pre-Offer Post-Offer\n"
        "Number of\nEquity Shares\nFace value\nper Equity\nShare (₹)\n"
        "Percentage of\npre-Offer equity\nshare capital (on\na fully diluted\nbasis) (%)\n"
        "Number of\nEquity\nShares\nPercentage of\npost-Offer\nequity share\ncapital (%)*\n"
        "Delta Holdings 2,500 2.00 25.00 [●] [●]\n"
        "Epsilon\nVentures LP\n500 2.00 5.00 [●] [●]\n"
        "Total (A+B+C+D) 4,000 40.00 [●] [●]\n"
    )

    got = _by_key([page1, page2])

    assert got["holding.pre_offer_shares[Delta Holdings]"].value == "2500"
    assert got["holding.pre_offer_pct[Delta Holdings]"].value == "25.00"
    assert got["holding.pre_offer_shares[Delta Holdings]"].page_index == 1
    assert got["holding.pre_offer_shares[Epsilon Ventures LP]"].value == "500"
    assert got["holding.pre_offer_shares[Total (A+B+C+D)]"].value == "4000"


@pytest.mark.unit
def test_selling_shareholders_d10_keeps_cover_and_prefers_full_section_list() -> None:
    cover = (
        "DETAILS OF THE SELLING SHAREHOLDERS\n"
        "NAME# TYPE NUMBER OF EQUITY SHARES OFFERED/ AMOUNT "
        "WEIGHTED AVERAGE COST OF ACQUISITION PER EQUITY SHARE (₹)(1)(2)\n"
        "Alpha One Promoter Selling Shareholder Up to 1,000 Equity Shares of face value "
        "of ₹2 each aggregating to ₹[●] million Nil\n"
        "Beta Two Investor Selling Shareholder Up to 2,000 Equity Shares of face value "
        "of ₹2 each aggregating to ₹[●] million 12.50\n"
    )
    authority = (
        "SECTION VIII - OTHER REGULATORY AND STATUTORY DISCLOSURES\n"
        "Authority for the Offer\n"
        "Approvals from the Selling Shareholders\n"
        "Selling Shareholders Number of Offered Shares Date of consent letter "
        "Date of corporate\nauthorisation / board\nresolution\n"
        "Alpha One\nUp to 1,000 Equity Shares bearing face value of ₹2 each "
        "December 19, 2025 Not applicable\n"
        "Beta Two\nUp to 2,000 Equity Shares bearing face value of ₹2 each "
        "October 1, 2026 November 6, 2025\n"
        "Gamma\nThree\nUp to 3,000 Equity Shares bearing face value of ₹2 each "
        "December 19, 2025 Not applicable\n"
        "Delta Corp\nUp to [●] Equity Shares of face value ₹2 each "
        "aggregating up to 500 million NA August 1, 2026\n"
    )
    pages = [cover, "filler 1", "filler 2", "filler 3", authority]

    got = _by_key(pages)

    alpha = got["offer.selling_shareholder_shares[Alpha One]"]
    assert alpha.value == "1000"
    assert alpha.page_index == 4
    assert alpha.is_primary is True
    assert [(c.page_index, c.is_primary) for c in alpha.candidates] == [
        (4, True),
        (0, False),
    ]
    assert got["offer.weighted_avg_cost[Alpha One]"].page_index == 0
    assert got["offer.selling_shareholder_shares[Gamma Three]"].value == "3000"
    assert got["offer.selling_shareholder_shares[Gamma Three]"].page_index == 4
    assert got["offer.selling_shareholder_shares[Delta Corp]"].status == NOT_DISCLOSED
    assert got["offer.selling_shareholder_shares[Delta Corp]"].value is None


@pytest.mark.unit
def test_d10_prefers_the_offer_section_over_definitions_and_cover() -> None:
    cover = (
        "RED HERRING PROSPECTUS\nGENERAL RISK\n"
        "Equity Shares of face value of ₹5 each\n"
        "may allocate up to 60% of the QIB Portion to Anchor Investors\n"
    )
    definitions = (
        "DEFINITIONS AND ABBREVIATIONS\nTerm Description\n"
        "Equity Shares Equity Shares of face value of ₹5 each\n"
    )
    the_offer = (
        "SECTION III - INTRODUCTION\nTHE OFFER\n"
        "Offer for Sale Up to 500,000 Equity Shares of face value of ₹5 each\n"
        "may allocate up to 60% of the QIB Portion to Anchor Investors\n"
    )

    got = _by_key([cover, definitions, "other", the_offer])

    fv = got["issue.face_value"]
    assert fv.value == "5"
    assert fv.page_index == 3
    assert [c.page_index for c in fv.candidates if c.is_primary] == [3]
    assert {c.page_index for c in fv.candidates} == {0, 1, 3}
    assert got["issue.anchor_max_share_of_qib"].page_index == 3


@pytest.mark.unit
def test_d10_prefers_objects_of_the_offer_over_risk_factors() -> None:
    risk = (
        "RISK FACTORS\n" "27. Our Company will not receive any proceeds from the Offer for Sale.\n"
    )
    objects_page = (
        "OBJECTS OF THE OFFER\n"
        "Utilisation of the Offer Proceeds by the Selling Shareholders\n"
        "Our Company will not receive any proceeds from the Offer and the Offer Proceeds\n"
    )

    got = _by_key(["cover", risk, "other", objects_page])

    proceeds = got["objects.proceeds_to_company"]
    assert proceeds.page_index == 3
    assert [(c.page_index, c.is_primary) for c in proceeds.candidates] == [
        (3, True),
        (1, False),
    ]


@pytest.mark.unit
def test_line_wrapped_bid_dates_match_on_cover_period_box() -> None:
    cover_period = (
        "BID/OFFER PERIOD\n"
        "ANCHOR INVESTOR BIDDING DATE\nWednesday, October 14,\n2026\n"
        "BID/OFFER OPENS ON\nThursday,\nOctober 15,\n2026\n"
        "BID/OFFER CLOSES ON(1)\nMonday,\nOctober 19,\n2026\n"
    )
    inner_cover = (
        "BID/OFFER PROGRAMME\n"
        "Anchor Investor Bidding Date Wednesday, October 14, 2026 "
        "Bid/Offer opens on Thursday, October 15, 2026 "
        "Bid/Offer closes on(1) Monday, October 19, 2026\n"
    )

    got = _by_key(["front", cover_period, inner_cover])

    for key, val in (
        ("issue.anchor_bidding_date", "2026-10-14"),
        ("issue.bid_open_date", "2026-10-15"),
        ("issue.bid_close_date", "2026-10-19"),
    ):
        assert got[key].value == val
        assert got[key].page_index == 1
        assert {c.page_index for c in got[key].candidates} == {1, 2}


@pytest.mark.unit
def test_board_matches_regulation_6_on_cover_and_keeps_listing_page_candidate() -> None:
    page0 = "The Offer is being made pursuant to Regulation 6(1) of the SEBI ICDR Regulations."
    page1 = (
        "proposed to be listed on the Stock Exchanges being BSE Limited "
        "and National Stock Exchange"
    )

    got = _by_key([page0, page1])

    board = got["issuer.board"]
    assert board.value == "MAINBOARD"
    assert board.page_index == 0
    assert {c.page_index for c in board.candidates} == {0, 1}


@pytest.mark.unit
@pytest.mark.parametrize(
    ("text", "expected"),
    [
        (
            "all creditors of our Company to whom the amount due exceeds 5.00% of the total trade "
            "payables are material creditors (i.e., 5.00% of ₹463.11 million which is "
            "₹ 23.16 million based on the Restated).",
            "23.16",
        ),
        (
            "a creditor of our Company has been considered ‘material’ if the amount due to such "
            "creditor is equivalent to or exceeds ₹123 million as at March 31, 2026.",
            "123",
        ),
    ],
)
def test_material_creditor_threshold_matches_generic_wording(text: str, expected: str) -> None:
    got = _by_key([text])

    assert got["legal.material_creditor_threshold"].value == expected


@pytest.mark.unit
def test_score_facts_case_insensitive_page_lookup_and_per_row_id_reporting() -> None:
    sys.path.insert(0, str(ROOT / "eval" / "extract"))
    import score_facts as sf

    rows = [
        {
            "id": "ROW-1",
            "key": "holding.pre_offer_shares[Alpha One]",
            "value": "1000",
            "period": "",
            "pdf_page_index0": "4",
        },
        {
            "id": "ROW-2",
            "key": "valuation.ronw_pct",
            "value": "9.75",
            "period": "FY2026",
            "pdf_page_index0": "10",
        },
        {
            "id": "ROW-3",
            "key": "valuation.ronw_pct",
            "value": "20.20",
            "period": "FY2025",
            "pdf_page_index0": "10",
        },
    ]
    extracted = [
        Fact("holding.pre_offer_shares[Alpha One]", "1000", 4, "Alpha One 1,000"),
        Fact("ratio.ronw_disclosed[2026-03-31]", "9.75", 10, "March 31, 2026 9.75"),
        Fact("ratio.ronw_disclosed[2025-03-31]", "20.20", 10, "March 31, 2025 20.20"),
    ]

    report = sf.evaluate_rows(rows, extracted)

    assert report["hits"] == 3
    assert report["page_agrees_with_gold"]["holding.pre_offer_shares[alpha one]"] == [
        4,
        4,
    ]
    assert report["page_agrees_with_gold_by_id"]["ROW-1"] == {
        "key": "holding.pre_offer_shares[Alpha One]",
        "got": 4,
        "gold": 4,
        "agrees": True,
    }
    assert report["page_agrees_with_gold_by_id"]["ROW-2"]["agrees"] is True
    assert report["page_agrees_with_gold_by_id"]["ROW-3"]["agrees"] is True
