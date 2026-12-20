"""Structural fact rules (Task 5): shareholding pattern, subtotals, lock-in, peer P/E, board.

All page text is SYNTHETIC, shaped like the structures in the HDB, Harit, Encube and Tonbo
documents; no holder name or value from any document or gold file is used.
"""

from __future__ import annotations

import pytest
from app.extract.facts import extract_facts
from app.extract.facts_common import NOT_DISCLOSED, Fact
from app.extract.facts_structural import extract_structural_facts

PATTERN = "\n".join(
    [
        "Category",
        "(I)",
        "Category of shareholder (II)",
        "Number of shareholders (III)",
        "(VIII) As a % of (A+B+C2)",
        "(A) Promoter",
        "s and",
        "Promoter",
        "Group",
        "4 1,40,27,93",  # the number is split over two lines, as printed
        "0",
        "- - 1,40,27,930 94.57 1,40,27,930 94.57 - -",
        "(B) Public 49 8,04,070 - - 8,04,070 5.43 8,04,070 5.43 - -",
        "(C) Non Promoter- Non Public - - - - - 0.00 - -",
        "Total 53 1,48,32,000 - - 1,48,32,000 100.00 1,48,32,000 100.00",
    ]
)


def facts_of(pages: list[str]) -> dict[str, Fact]:
    return {f.key: f for f in extract_structural_facts(pages)}


@pytest.mark.unit
def test_shareholding_pattern_categories_by_roman_column_position() -> None:
    got = facts_of(["intro", PATTERN])

    assert got["cap.promoter_pre_pct"].value == "94.57"
    assert got["holding.pre_offer_shares[Promoters and Promoter Group (A)]"].value == "14027930"
    assert got["holding.pre_offer_pct[Public (B)]"].value == "5.43"
    assert got["cap.pre_issue_shares"].value == "14832000"
    assert got["cap.promoter_pre_pct"].page_index == 1


@pytest.mark.unit
def test_a_category_row_whose_total_does_not_add_up_is_not_read() -> None:
    broken = PATTERN.replace(
        "(B) Public 49 8,04,070 - - 8,04,070", "(B) Public 49 8,04,070 - - 9,99,999"
    )

    got = facts_of([broken])

    assert "holding.pre_offer_pct[Public (B)]" not in got
    assert got["cap.promoter_pre_pct"].value == "94.57"


PROMOTER_TABLE = "\n".join(
    [
        "Promoters (A)",
        "Alpha One 1,000 10.00 [●] [●]",
        "Total (A) 1,000 10.00 [●] [●]",
        "Promoter Group (B)",
        "Beta Two 400 4.00 [●] [●]",
        "Sub-total (B) 400 4.00 [●] [●]",
        "Selling Shareholders (D)",
        "Gamma Three [●] [●] [●] [●]",
        "Total (D) [●] [●] [●] [●]",
        "Total (A+B+D) 1,400 14.00 [●] [●]",
    ]
)


@pytest.mark.unit
def test_section_subtotals_are_named_by_their_section_heading() -> None:
    got = {f.key: f for f in extract_facts([PROMOTER_TABLE])}

    assert got["holding.pre_offer_shares[Promoters total (A)]"].value == "1000"
    assert got["holding.pre_offer_pct[Promoter Group total (B)]"].value == "4.00"
    assert got["holding.pre_offer_shares[Total (A+B+D)]"].value == "1400"
    assert got["holding.pre_offer_shares[Alpha One]"].value == "1000"


@pytest.mark.unit
def test_blank_cells_in_the_holding_table_are_not_disclosed() -> None:
    got = {f.key: f for f in extract_facts([PROMOTER_TABLE])}

    for key in (
        "holding.pre_offer_shares[Gamma Three]",
        "holding.pre_offer_pct[Selling Shareholders total (D)]",
    ):
        assert got[key].status == NOT_DISCLOSED and got[key].value is None


@pytest.mark.unit
@pytest.mark.parametrize(
    "sentence",
    [
        "In terms of Regulation 17, the entire pre-Offer equity share capital of our Company "
        "will be locked-in for a period of six months from the date of Allotment.",
        "The pre-Offer share capital held by persons other than our Promoters shall be locked "
        "in for a period of six months from the date of Allotment in the Offer.",
    ],
)
def test_non_promoter_lock_in(sentence: str) -> None:
    got = facts_of(["cover", sentence])

    assert got["lockin.non_promoter_pre_offer"].value == "6 months from Allotment"


@pytest.mark.unit
def test_promoter_excess_lock_in_sentence_is_not_the_non_promoter_lock_in() -> None:
    text = (
        "the shareholding of the Promoter in excess of 20% of the fully diluted post-Offer Equity "
        "Share capital shall be locked in for a period of six months from the date of Allotment."
    )

    assert "lockin.non_promoter_pre_offer" not in facts_of([text])


@pytest.mark.unit
def test_peer_pe_summary_rows_on_a_pe_page() -> None:
    page = "Industry peer group P/E ratio\nParticulars P/E\nHighest 30.50\nLowest 10.25\nAverage 20.10"  # noqa: E501
    other = "Average Yield (%) 14.18 14.18\nHighest 9.99"  # not a P/E page

    got = facts_of([other, page])

    assert got["valuation.peer_pe_highest"].value == "30.50"
    assert got["valuation.peer_pe_lowest"].value == "10.25"
    assert got["valuation.peer_pe_average"].value == "20.10"
    assert got["valuation.peer_pe_highest"].page_index == 1


@pytest.mark.unit
def test_peer_pe_printed_blank_is_not_disclosed() -> None:
    got = facts_of(["Industry P/E\nHighest [●]\nLowest [●]\nAverage [●]"])

    assert got["valuation.peer_pe_average"].status == NOT_DISCLOSED


@pytest.mark.unit
@pytest.mark.parametrize(
    ("cover", "board"),
    [
        ("Equity Shares are proposed to be listed on the SME Platform of the Exchange", "SME"),
        (
            "proposed to be listed on the Stock Exchanges being BSE Limited and National Stock "
            "Exchange of India Limited",
            "MAINBOARD",
        ),
    ],
)  # fmt: skip
def test_board_from_the_listing_venue_on_the_cover(cover: str, board: str) -> None:
    assert facts_of([cover])["issuer.board"].value == board


@pytest.mark.unit
def test_no_listing_venue_on_the_cover_gives_no_board() -> None:
    assert "issuer.board" not in facts_of(["A cover page", "", "", "listed on the SME Platform"])


@pytest.mark.unit
def test_peer_pe_rows_continue_on_the_next_page() -> None:
    got = facts_of(
        [
            "Industry P/E\nParticulars P/E\nHighest 30.50",
            "Lowest 10.25\nAverage 20.10\nNotes",
        ]
    )

    assert [got[f"valuation.peer_pe_{k}"].page_index for k in ("highest", "lowest", "average")] == [
        0,
        1,
        1,
    ]


@pytest.mark.unit
def test_rows_of_a_following_pb_block_are_not_pe() -> None:
    page = (
        "Industry Peer Group P/E ratio\nP/E Ratio (x)\nHighest 30.5\nLowest 10.5\nAverage 20.5\n"
        "Industry Peer Group P/B ratio\nP/B Ratio (x)\nHighest 5.7\nLowest 1.5\nAverage 4.4"
    )

    got = extract_structural_facts([page])

    pe = [(f.key, f.value) for f in got if f.key.startswith("valuation.peer_pe")]
    assert pe == [("valuation.peer_pe_highest", "30.5"), ("valuation.peer_pe_lowest", "10.5"),
                  ("valuation.peer_pe_average", "20.5")]  # fmt: skip


@pytest.mark.unit
def test_pattern_table_found_when_the_viii_label_is_split() -> None:
    split = PATTERN.replace("(VIII) As a % of (A+B+C2)", "Total as a % of (A+B+C2) (VII\nI)")
    split = split.replace("Number of shareholders (III)", "Number of shareholders (III)\nheld (IV)")

    assert facts_of([split])["cap.promoter_pre_pct"].value == "94.57"
