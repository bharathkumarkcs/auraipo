"""P3.2 pass 3: shareholding and selling-shareholder tables (subject printed as in the document)."""

# ruff: noqa: E501

from __future__ import annotations

import pytest
from app.extract.facts import extract_facts
from app.extract.facts_common import Fact

HOLDING = (
    "Promoters (A)\nArvind Kondangi \nLakshmikumar^%\n4,968,400 2.00 8.67 [] []\n"
    "Ankit Kumar^% 3,036,700 2.00 5.30 [●] [●]\nTotal (A) 9,982,600 17.43 [] []\n"
    "Promoter Group (B)\nVinimaya Advisory LLP^ 659,700 2.00 1.15 [] []\n"
)
PAGE2 = (
    "Selling Shareholders (D)\nArtiman Ventures Select \n2014 L.P.\n178,200 2.00 0.31 [] []\n"
    "Total (D) 21,613,900 37.73 [] []\nTotal (A+B+C+D) 32,422,600 56.60 [] []\n*Subject to finalisation\n"
)
COVER = (
    "COST OF ACQUISITION PER EQUITY SHARE\n(₹)(1)(2)\n"
    "Arvind Kondangi \nLakshmikumar \nPromoter Selling Shareholder Up to 1,150,000 Equity Shares of face value \nof ₹2 each aggregating to ₹[●] million\nNil\n"
    "Ankit Kumar Promoter Selling Shareholder Up to 580,000 Equity Shares of face value \nof ₹2 each aggregating to ₹[●] million\n33.91\n"
    "CEAQ Technologies \nPrivate Limited \nInvestor Selling Shareholder Up to 4,998,100 Equity Shares of face value \nof ₹2 each aggregating to ₹[●] million\nNil^\n"
    "Amit Dilip Shah* Investor Selling Shareholder Up to 84,600 Equity Shares of face value of \n₹2 each aggregating to ₹[●] million\n172.73\n"
    "Timothy Guy Mitchell Investor Selling Shareholder Up to 208,700 Equity Shares of face value \nof ₹2 each aggregating to ₹[●] million\nNegligible\n"
    "(1)As certified by Kalyanasundaram\n"
)


def table(pages: list[str]) -> dict[str, Fact]:
    return {f.key: f for f in extract_facts(pages)}


@pytest.mark.unit
def test_shareholding_rows_across_two_pages() -> None:
    got = {k: f.value for k, f in table([HOLDING, PAGE2]).items()}

    assert got["holding.pre_offer_shares[Arvind Kondangi Lakshmikumar]"] == "4968400"
    assert got["holding.pre_offer_pct[Arvind Kondangi Lakshmikumar]"] == "8.67"
    assert got["holding.pre_offer_shares[Ankit Kumar]"] == "3036700"
    assert got["holding.pre_offer_pct[Ankit Kumar]"] == "5.30"
    assert got["holding.pre_offer_shares[Promoters total (A)]"] == "9982600"
    assert got["holding.pre_offer_pct[Promoters total (A)]"] == "17.43"
    assert got["holding.pre_offer_shares[Vinimaya Advisory LLP]"] == "659700"
    assert got["holding.pre_offer_shares[Artiman Ventures Select 2014 L.P.]"] == "178200"
    assert got["holding.pre_offer_shares[Total (A+B+C+D)]"] == "32422600"
    assert got["holding.pre_offer_pct[Total (A+B+C+D)]"] == "56.60"


@pytest.mark.unit
def test_shareholding_page_is_recorded_per_row() -> None:
    facts = table([HOLDING, PAGE2])

    assert facts["holding.pre_offer_shares[Ankit Kumar]"].page_index == 0
    assert facts["holding.pre_offer_shares[Artiman Ventures Select 2014 L.P.]"].page_index == 1


@pytest.mark.unit
def test_no_shareholding_without_the_table_heading() -> None:
    assert not [
        f
        for f in extract_facts(["Ankit Kumar 3,036,700 2.00 5.30 [] []"])
        if f.key.startswith("holding.")
    ]


@pytest.mark.unit
def test_selling_shareholders_shares_and_cost_as_printed() -> None:
    got = {k: f.value for k, f in table([COVER]).items()}

    assert got["offer.selling_shareholder_shares[Arvind Kondangi Lakshmikumar]"] == "1150000"
    assert got["offer.selling_shareholder_shares[CEAQ Technologies Private Limited]"] == "4998100"
    assert got["offer.selling_shareholder_shares[Amit Dilip Shah]"] == "84600"
    assert got["offer.weighted_avg_cost[Ankit Kumar]"] == "33.91"
    assert got["offer.weighted_avg_cost[Arvind Kondangi Lakshmikumar]"] == "Nil"
    assert got["offer.weighted_avg_cost[CEAQ Technologies Private Limited]"] == "Nil"
    assert got["offer.weighted_avg_cost[Timothy Guy Mitchell]"] == "Negligible"


@pytest.mark.unit
def test_selling_shareholder_amount_is_not_invented_when_blank() -> None:
    assert not [
        f for f in extract_facts([COVER]) if f.key.startswith("offer.selling_shareholder_amount")
    ]
