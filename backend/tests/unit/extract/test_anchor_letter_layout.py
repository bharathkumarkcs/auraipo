# ruff: noqa: E501  (long regex and sample-text lines are kept whole for readability)
"""Anchor allocation letter in the standard published layout. All names and numbers SYNTHETIC."""

from __future__ import annotations

from decimal import Decimal

from app.extract.anchor_letter import read_anchor_letter_layout

HEADER = """Bid Price /
No. of Equity
Anchor Total Amount
Shares Allocated
S. No. of Equity Investor Allocated at the
Name of the Anchor Investor as a % of
No. Shares allocated Allocation Anchor Investor
Anchor Investor
Price (Rs per Allocation Price (Rs)
Portion
Equity Share)"""

PAGE_ONE = f"""Date: March 3, 2031
The Board of Directors of our Company at their meeting held on March 2, 2031, in consultation
with the BRLMs, has finalized the allocation of 1,000 Equity Shares in aggregate, to Anchor
Investors at the Anchor Investor Allocation Price of Rs 100.00/- per Equity Share in the
following manner:
{HEADER}
SYNTHETIC MUTUAL FUND - SYNTHETIC
1. 300 30.00% 100.00 30,000.00
GROWTH FUND
2. EXAMPLE INVESTMENTS PTE. LTD. 200 20.00% 100.00 20,000.00
SAMPLE TRUSTEE CO
3. LTD A/C SAMPLE VALUE 150 15.00% 100.00 15,000.00
FUND
Synthetic Example Limited,
Registered office line
"""

PAGE_TWO = f"""{HEADER}
4. DEMO FUND 100 10.00% 100.00 10,000.00
5. TEST ASSURANCE 100 10.00% 100.00 10,000.00
6. ALPHA 50 5.00% 100.00 5,000.00
7. BETA 50 5.00% 100.00 5,000.00
8. GAMMA 25 2.50% 100.00 2,500.00
9. DELTA 15 1.50% 100.00 1,500.00
10. EPSILON 5 0.50% 100.00 500.00
11. ZETA 5 0.50% 100.00 500.00
TOTAL 1,000 100.00% 1,00,000.00
Out of the total allocation of 1,000 Equity Shares to the Anchor Investors, 550 Equity Shares (i.e. 55.00%
of the total allocation to Anchor Investors) were allocated to 3 domestic Mutual Funds applied through a total of 4
schemes. Set forth below is the scheme-wise details of the Mutual Funds:
TOTAL 550 55.00% 55,000.00
Out of the total allocation of 1,000 Equity Shares to the Anchor Investors, 100 Equity Shares (i.e. 10.00% of
the total allocation to Anchor Investors) were allocated to 1 Life Insurance Companies (through 2 schemes), whose
"""


def test_rows_totals_and_footing() -> None:
    result = read_anchor_letter_layout([PAGE_ONE, PAGE_TWO])
    assert len(result.rows) == 11
    assert result.rows[0].shares == Decimal("300")
    assert result.rows[2].amount == Decimal("15000.00")
    assert result.rows[3].page_index == 1
    assert result.total_shares == Decimal("1000")
    assert result.total_amount == Decimal("100000.00")
    assert result.price == Decimal("100.00")
    assert result.allocation_date == "2031-03-02"
    assert result.footing_ok is True


def test_names_wrapped_around_the_row_line() -> None:
    names = [row.name for row in read_anchor_letter_layout([PAGE_ONE, PAGE_TWO]).rows]
    assert names[0] == "SYNTHETIC MUTUAL FUND - SYNTHETIC GROWTH FUND"
    assert names[1] == "EXAMPLE INVESTMENTS PTE. LTD."
    assert names[2] == "SAMPLE TRUSTEE CO LTD A/C SAMPLE VALUE FUND"
    assert names[3] == "DEMO FUND"


def test_concentration_and_category_shares() -> None:
    result = read_anchor_letter_layout([PAGE_ONE, PAGE_TWO])
    assert result.top_pct(5) == Decimal("85")
    assert result.top_pct(10) == Decimal("99.5")
    assert result.mutual_funds is not None
    assert result.mutual_funds.shares == Decimal("550")
    assert result.mutual_funds.pct == Decimal("55.00")
    assert result.mutual_funds.investors == 3
    assert result.mutual_funds.schemes == 4
    assert result.insurers is not None
    assert result.insurers.pct == Decimal("10.00")
    assert result.insurers.schemes == 2


def test_a_row_that_breaks_the_footing_is_reported() -> None:
    broken = PAGE_TWO.replace("11. ZETA 5 0.50%", "11. ZETA 9 0.50%")
    result = read_anchor_letter_layout([PAGE_ONE, broken])
    assert result.footing_ok is False


def test_a_letter_without_the_table_gives_nothing() -> None:
    result = read_anchor_letter_layout(["A letter with no anchor table."])
    assert result.rows == ()
    assert result.total_shares is None
    assert result.top_pct(5) is None


STREAM_PAGE = f"""has finalized the allocation of 600 Equity Shares in aggregate, to Anchor Investors at the
Anchor Investor Allocation Price of Rs 100.00/- per Equity Share in the following manner:
{HEADER}
1. SYNTHETIC GROWTH FUND 300 50.00% 100.00 30,000.00
2. SYNTHETIC MUTUAL FUND - SYNTHETIC
VALUE FUND 200 33.33% 100.00 20,000.00
3.
SAMPLE TRUSTEE CO
LTD A/C SAMPLE
INDIA FUND
100 16.67% 100.00 10,000.00
4. EXAMPLE LTD\x02A/C DEMO 0 0.00% 100.00 0.00
TOTAL 600 100.00% 60,000.00
"""


def test_rows_when_the_text_puts_number_name_and_figures_in_sequence() -> None:
    result = read_anchor_letter_layout([STREAM_PAGE])
    assert [row.name for row in result.rows] == [
        "SYNTHETIC GROWTH FUND",
        "SYNTHETIC MUTUAL FUND - SYNTHETIC VALUE FUND",
        "SAMPLE TRUSTEE CO LTD A/C SAMPLE INDIA FUND",
        "EXAMPLE LTD-A/C DEMO",
    ]
    assert [row.shares for row in result.rows] == [
        Decimal(300),
        Decimal(200),
        Decimal(100),
        0,
    ]
    assert result.footing_ok is True
    assert result.top_pct(1) == Decimal(50)


def test_anchor_letter_candidates_carry_page_and_quote() -> None:
    from app.extract.anchor_letter import anchor_letter_candidates
    from app.vault.registry import DocType

    letter = read_anchor_letter_layout([PAGE_ONE, PAGE_TWO])
    found = {c.key: c for c in anchor_letter_candidates(letter, DocType.ANCHOR_LETTER, 3, "doc-1")}
    assert found["anchor.total_shares"].decimal_value == Decimal("1000")
    assert found["anchor.total_amount"].decimal_value == Decimal("100000.00")
    assert found["anchor.price"].decimal_value == Decimal("100.00")
    assert found["anchor.allotment_date"].value == "2031-03-02"
    assert found["anchor.num_investors"].decimal_value == Decimal("11")
    assert found["anchor.top5_pct"].decimal_value == Decimal("85")
    assert found["anchor.top10_pct"].decimal_value == Decimal("99.5")
    assert found["anchor.mf_pct"].decimal_value == Decimal("55.00")
    assert found["anchor.mf_scheme_count"].decimal_value == Decimal("4")
    assert found["anchor.mf_count"].decimal_value == Decimal("3")
    assert found["anchor.insurer_pct"].decimal_value == Decimal("10.00")
    assert found["anchor.top5_pct"].page_index == 1
    assert "calculated" in found["anchor.top5_pct"].quote
    assert all(c.document_id == "doc-1" and c.source_rank == 3 for c in found.values())


def test_no_concentration_candidates_when_rows_do_not_foot() -> None:
    from app.extract.anchor_letter import anchor_letter_candidates
    from app.vault.registry import DocType

    broken = PAGE_TWO.replace("11. ZETA 5 0.50%", "11. ZETA 9 0.50%")
    letter = read_anchor_letter_layout([PAGE_ONE, broken])
    keys = {c.key for c in anchor_letter_candidates(letter, DocType.ANCHOR_LETTER, 3, "d")}
    assert "anchor.top5_pct" not in keys
    assert "anchor.num_investors" not in keys
    assert "anchor.total_shares" in keys
