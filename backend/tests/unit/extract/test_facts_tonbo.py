"""P3.2 facts on the real Tonbo RHP: the rules return the draft-gold values (regression guard)."""

# ruff: noqa: E501

from __future__ import annotations

from pathlib import Path

import pytest
from app.extract.facts import extract_facts
from app.reading.pdf import PdfFile

PDF = (
    Path(__file__).resolve().parents[4] / "samples" / "tonbo_imaging" / "Tonbo_RHP_2026-10_BSE.pdf"
)
pytestmark = pytest.mark.skipif(not PDF.is_file(), reason="Tonbo RHP not present")


@pytest.mark.module
def test_rules_find_the_values_the_draft_gold_lists() -> None:
    with PdfFile(PDF) as pdf:
        got = {f.key: f.value for f in extract_facts(pdf.all_text())}

    assert got["issuer.cin"] == "U26700KA2003PLC033043"
    assert got["issue.document_date"] == "2026-10-10"
    assert got["issue.ofs_shares"] == "12174046"
    assert got["issue.bid_close_date"] == "2026-10-19"
    assert got["capital.paid_up_equity_value"] == "114564200.00"


@pytest.mark.module
def test_blank_fields_are_not_disclosed_and_printed_fields_are_read() -> None:
    with PdfFile(PDF) as pdf:
        facts = {f.key: f for f in extract_facts(pdf.all_text())}

    for key in (
        "issue.price_floor",
        "issue.price_cap",
        "issue.ofs_value",
        "issue.offer_expenses",
    ):
        assert facts[key].status == "NOT_DISCLOSED" and facts[key].value is None, key
    assert facts["issue.upi_mandate_end"].value == "17:00 on Bid/Offer Closing Date"
    assert facts["issue.pre_offer_shares"].value == "57282100"
    assert facts["issue.anchor_max_share_of_qib"].value == "60"
    assert facts["lockin.anchor_50pct_period"].value == "90 days"
    assert facts["lockin.anchor_other_50pct_period"].value == "30 days"
    assert facts["issue.employee_max_bid"].value == "0.50"
    assert len(facts) >= 28


@pytest.mark.module
def test_issuer_blocks_and_shareholding_rows_on_the_real_text() -> None:
    with PdfFile(PDF) as pdf:
        facts = {f.key: f for f in extract_facts(pdf.all_text())}

    assert facts["issuer.brlm"].value == "JM Financial Limited; IIFL Capital Services Limited"
    assert facts["issuer.registrar"].value == "KFin Technologies Limited"
    assert facts["issuer.roc"].value == "Registrar of Companies, Karnataka at Bengaluru"
    assert facts["holding.pre_offer_shares[Total (A+B+C+D)]"].value == "32422600"
    assert facts["offer.weighted_avg_cost[Ankit Kumar]"].value == "33.91"
    assert (
        facts["objects.proceeds_to_company"].value
        == "Our Company will not receive any proceeds from the Offer"
    )
