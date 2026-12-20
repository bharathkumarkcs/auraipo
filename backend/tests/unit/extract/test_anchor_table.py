"""Unit tests for Task A16: anchor book table reader, categories, and footing checks."""

from __future__ import annotations

import json
from decimal import Decimal

import pytest


@pytest.mark.unit
def test_clean_anchor_table_matches_contract_8_3_and_passes_footing() -> None:
    from app.extract.anchor_table import read_anchor_table

    pages = [
        "ANCHOR INVESTOR ALLOCATION\n"
        "Name of Anchor Investor | Category | Equity Shares | Price | Amount | Schemes\n"
        "Alpha Mutual Fund | MF | 10,000 | 200.00 | 2,000,000.00 | 3\n"
        "Beta Life Insurance Co. | | 5,000 | 200.00 | 1,000,000.00 | 1\n"
        "Gamma Alternative Investment Fund | | 2,500 | 200.00 | 500,000.00 | \n"
        "Delta FPI Fund | | 2,500 | 200.00 | 500,000.00 | 2\n"
        "Total | | 20,000 | | 4,000,000.00 |\n"
    ]
    res = read_anchor_table(pages)

    assert len(res.investors) == 4
    payload = json.loads(res.investors_json)
    assert payload == [
        {
            "name": "Alpha Mutual Fund",
            "category": "MF",
            "shares": "10000",
            "price": "200.00",
            "amount": "2000000.00",
            "scheme_count": "3",
        },
        {
            "name": "Beta Life Insurance Co.",
            "category": "INSURANCE",
            "shares": "5000",
            "price": "200.00",
            "amount": "1000000.00",
            "scheme_count": "1",
        },
        {
            "name": "Gamma Alternative Investment Fund",
            "category": "AIF",
            "shares": "2500",
            "price": "200.00",
            "amount": "500000.00",
            "scheme_count": "",
        },
        {
            "name": "Delta FPI Fund",
            "category": "FPI",
            "shares": "2500",
            "price": "200.00",
            "amount": "500000.00",
            "scheme_count": "2",
        },
    ]
    assert res.total_shares == Decimal("20000")
    assert res.total_amount == Decimal("4000000.00")
    assert res.conflicts == ()


@pytest.mark.unit
def test_two_page_anchor_table_with_note_and_total_rows() -> None:
    from app.extract.anchor_table import read_anchor_table

    pages = [
        "PART I - MUTUAL FUNDS\n"
        "Name of Anchor Investor | Equity Shares | Price | Amount | Schemes\n"
        "Sunriser MF Scheme A | 1,000 | 100.00 | 100,000.00 | 1\n"
        "Note: Above allocation is subject to finalisation of basis of allotment.\n",
        "PART II - BANK INVESTORS (CONTINUED)\n"
        "Name of Anchor Investor | Equity Shares | Price | Amount | Schemes\n"
        "Central Bank Investments | 2,000 | 100.00 | 200,000.00 | 1\n"
        "Total | 3,000 | | 300,000.00 |\n"
        "Note: Shares lock-in applies as per ICDR.\n",
    ]
    res = read_anchor_table(pages)

    assert [(i.name, i.category, i.page_index) for i in res.investors] == [
        ("Sunriser MF Scheme A", "MF", 0),
        ("Central Bank Investments", "BANK", 1),
    ]
    assert len(res.notes) == 2
    assert res.total_shares == Decimal("3000")
    assert res.total_amount == Decimal("300000.00")
    assert res.conflicts == ()


@pytest.mark.unit
def test_row_with_wrong_amount_raises_conflict_and_keeps_printed_value() -> None:
    from app.extract.anchor_table import read_anchor_table

    pages = [
        "Name of Anchor Investor | Category | Equity Shares | Price | Amount\n"
        "Alpha Mutual Fund | MF | 1,000 | 200.00 | 250,000.00\n"
        "Total | | 1,000 | | 250,000.00\n"
    ]
    res = read_anchor_table(pages)

    # Row value must never be overwritten / recomputed
    assert res.investors[0].amount == "250000.00"
    assert len(res.conflicts) == 1
    c = res.conflicts[0]
    assert c.kind == "FOOTING"
    assert c.field_key == "anchor.investors"
    assert c.value_a == Decimal("200000.00")
    assert c.value_b == Decimal("250000.00")


@pytest.mark.unit
def test_missing_category_and_untyped_famous_name_default_to_other() -> None:
    from app.extract.anchor_table import read_anchor_table

    pages = [
        "Name of Anchor Investor | Equity Shares | Price | Amount\n"
        "Goldman Sachs Global Alpha | 1,000 | 150.00 | 150,000.00\n"
        "Total | 1,000 | | 150,000.00\n"
    ]
    res = read_anchor_table(pages)

    assert res.investors[0].category == "OTHER"
    assert res.conflicts == ()


@pytest.mark.unit
def test_total_mismatch_raises_conflict_for_shares_and_amount() -> None:
    from app.extract.anchor_table import read_anchor_table

    pages = [
        "Name of Anchor Investor | Category | Equity Shares | Price | Amount\n"
        "Alpha MF | MF | 1,000 | 100.00 | 100,000.00\n"
        "Beta AIF | AIF | 2,000 | 100.00 | 200,000.00\n"
        "Total | | 4,000 | | 350,000.00\n"
    ]
    res = read_anchor_table(pages)

    by_key = {c.field_key: c for c in res.conflicts}
    assert set(by_key) == {"anchor.total_shares", "anchor.total_amount"}
    assert by_key["anchor.total_shares"].value_a == Decimal("3000")
    assert by_key["anchor.total_shares"].value_b == Decimal("4000")
    assert by_key["anchor.total_amount"].value_a == Decimal("300000.00")
    assert by_key["anchor.total_amount"].value_b == Decimal("350000.00")
    # Stated totals remain untouched
    assert res.total_shares == Decimal("4000")
    assert res.total_amount == Decimal("350000.00")
