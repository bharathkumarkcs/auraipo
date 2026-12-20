"""P3.2 pass 3: issuer, lead managers, offices, valuation and materiality text rules (no AI).

Snippets are short quotations from the Tonbo RHP page text (public document, test use only).
"""

# ruff: noqa: E501

from __future__ import annotations

import pytest
from app.extract.facts import extract_facts
from app.extract.facts_common import Fact


def by_key(pages: list[str]) -> dict[str, Fact]:
    return {f.key: f for f in extract_facts(pages)}


def value(pages: list[str], key: str) -> str | None:
    return by_key(pages)[key].value


COVER = (
    "100% Book Built Offer\nTONBO IMAGING INDIA LIMITED\nCORPORATE IDENTITY NUMBER: U26700KA2003PLC033043\n"
    "OUR PROMOTERS: ANKIT KUMAR, ARVIND KONDANGI LAKSHMIKUMAR AND CECILIA D’SOUZA\nDETAILS OF THE OFFER"
)
PAGE_1 = (
    "being BSE Limited (“BSE”) and National Stock Exchange of India Limited (“NSE”, and together with BSE, the “Stock Exchanges”). "
    "For the purposes of \nthe Offer, NSE is the Designated Stock Exchange. \n"
    "BOOK RUNNING LEAD MANAGERS \nNAME AND LOGO OF THE BOOK RUNNING LEAD MANAGERS CONTACT \nPERSON(S) TELEPHONE AND E-MAIL\n"
    "JM Financial Limited Prachee Dhuri\nTel: +91 22 6630 3030\nE-mail:\ntonbo.ipo@jmfl.com\n"
    "IIFL Capital Services Limited \n(formerly known as IIFL Securities Limited)\nGaurav Mittal/ \nPawan Kumar Jain Tel: +91 22 4646 4728\n"
    "REGISTRAR TO THE OFFER \nNAME OF THE REGISTRAR CONTACT PERSON TELEPHONE AND E-MAIL\n"
    "KFin Technologies Limited Williams R Tel: +91 40 6716 2222/ 1800 309 \n4001\nBID/OFFER PERIOD\n"
)
GENERAL = (
    "GENERAL INFORMATION\nRegistered Office\nNo.3 Chikkayellappa Tower-II\n1\nst C Main, Sarjapur Main Road\nBengaluru 560 034\nKarnataka, India\n"
    "For details relating to changes in the Registered Office of our Company, see page 290.\n"
    "Corporate Office \nNo. 235, 18th Main\n6th Block, Koramangala\nBengaluru 560 095\nKarnataka, India\n"
    "Corporate identity number and registration number\n"
    "Address of the RoC\nOur Company is registered with the RoC which is situated at the following address:\n"
    "Registrar of Companies, Karnataka at Bengaluru\n‘E’ Wing, 2nd Floor\n"
)


@pytest.mark.unit
def test_cover_identity_fields() -> None:
    assert value([COVER], "issuer.legal_name") == "TONBO IMAGING INDIA LIMITED"
    assert value([COVER], "issue.type") == "100% Book Built Offer"
    assert (
        value([COVER], "issuer.promoters")
        == "ANKIT KUMAR; ARVIND KONDANGI LAKSHMIKUMAR; CECILIA D’SOUZA"
    )


@pytest.mark.unit
def test_exchanges_lead_managers_and_registrar() -> None:
    got = {k: f.value for k, f in by_key([PAGE_1]).items()}

    assert (
        got["issuer.listing_exchanges"] == "BSE Limited; National Stock Exchange of India Limited"
    )
    assert got["issue.designated_stock_exchange"] == "NSE"
    assert got["issuer.brlm"] == "JM Financial Limited; IIFL Capital Services Limited"
    assert got["issuer.registrar"] == "KFin Technologies Limited"


@pytest.mark.unit
def test_offices_and_roc_join_lines_and_repair_ordinal_split() -> None:
    got = {k: f.value for k, f in by_key([GENERAL]).items()}

    assert (
        got["issuer.registered_office"]
        == "No.3 Chikkayellappa Tower-II, 1st C Main, Sarjapur Main Road, Bengaluru 560 034, Karnataka, India"
    )
    assert (
        got["issuer.corporate_office"]
        == "No. 235, 18th Main, 6th Block, Koramangala, Bengaluru 560 095, Karnataka, India"
    )
    assert got["issuer.roc"] == "Registrar of Companies, Karnataka at Bengaluru"


@pytest.mark.unit
def test_compliance_officer_and_statutory_auditor() -> None:
    officer = "Company Secretary and Compliance Officer\nAnkita Agarwalla \nNo.3 Chikkayellappa Tower-II\n"
    auditor = (
        "Statutory Auditor The statutory auditors of our Company, namely, Kalyanasundaram & Associates, Chartered \n"
        "Accountants\nSubsidiaries The subsidiaries of our Company, being Tonbo LLC\n"
    )

    assert value([officer], "issuer.compliance_officer") == "Ankita Agarwalla"
    assert (
        value([auditor], "issuer.statutory_auditor")
        == "Kalyanasundaram & Associates, Chartered Accountants"
    )


@pytest.mark.unit
def test_weighted_average_eps_and_ronw() -> None:
    page = (
        "Financial Year/ period ended Basic EPS#(₹) Diluted EPS#(₹) Weight#\nMarch 31, 2026 9.19 8.88 3\n"
        "Weighted Average 19.49 10.95\n#As certified by Kalyanasundaram\n"
        "(d) Return on Net Worth (“RoNW”) \nFinancial Year/ period ended RoNW (%)# Weight#\nMarch 31, 2026 9.75 3\n"
        "Weighted Average 20.40\n#As certified by\n"
    )

    got = {k: f.value for k, f in by_key([page]).items()}

    assert got["valuation.eps_basic_weighted_avg"] == "19.49"
    assert got["valuation.eps_diluted_weighted_avg"] == "10.95"
    assert got["valuation.ronw_weighted_avg"] == "20.40"


@pytest.mark.unit
def test_litigation_materiality_thresholds() -> None:
    page = (
        "exceeds (a) 2% of the turnover for Fiscal 2026 as per the Restated Consolidated \nFinancial Statements, i.e. ₹72.53 million; "
        "(b) 2% of the net worth as at March 31, 2026 as per the Restated Consolidated \nFinancial Statements, i.e. ₹110.63 million; "
        "or (c) 5% of the average of the \nabsolute value of the profit/loss after tax of our Company as per the Restated Consolidated \n"
        "Financial Statements for the last three Fiscals, i.e. ₹32.03 million, whichever is lower"
    )

    got = {k: f.value for k, f in by_key([page]).items()}

    assert got["legal.materiality_turnover_2pct"] == "72.53"
    assert got["legal.materiality_networth_2pct"] == "110.63"
    assert got["legal.materiality_pat_5pct_avg"] == "32.03"


@pytest.mark.unit
def test_proceeds_sentence_is_kept_as_printed_text() -> None:
    page = "Our Company will not receive any proceeds from the Offer (the “Offer Proceeds”) and the Offer Proceeds will"

    assert (
        value([page], "objects.proceeds_to_company")
        == "Our Company will not receive any proceeds from the Offer"
    )


@pytest.mark.unit
def test_nothing_is_filled_when_the_text_is_absent() -> None:
    got = by_key(["Some unrelated page text"])

    for key in (
        "issuer.brlm",
        "issuer.registrar",
        "issuer.registered_office",
        "issuer.statutory_auditor",
    ):
        assert key not in got


@pytest.mark.unit
def test_listing_exchanges_survive_a_line_break_before_the_bracket() -> None:
    page = "being BSE Limited \n(“BSE”) and National Stock Exchange of India Limited \n(“NSE”, and together with BSE, the “Stock Exchanges”)."

    assert (
        value([page], "issuer.listing_exchanges")
        == "BSE Limited; National Stock Exchange of India Limited"
    )
