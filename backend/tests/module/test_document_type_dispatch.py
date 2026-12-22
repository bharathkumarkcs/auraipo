"""Task 1.1: the extraction job dispatches on the vault document type (SYNTHETIC files only).

Every test goes through the HTTP routes: upload a small synthetic PDF with a stated type, start
extraction, then read the status, the candidates and the conflicts.
"""

from __future__ import annotations

import io
import json
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
from app.reading.pipeline import PipelineResult
from fastapi import FastAPI
from fastapi.testclient import TestClient
from reportlab.pdfgen import canvas
from tests.module.p2_helpers import create_deal, headers, upload

pytestmark = pytest.mark.module

ANCHOR_PAGE = [
    "ANCHOR INVESTOR ALLOCATION",
    "Anchor Price: Rs. 200.00 per Equity Share",
    "Total Equity Shares Allocated to Anchor Investors: 20,000",
    "Total Anchor Investor Allocation Amount: Rs. 4,000,000.00",
    "Name of Anchor Investor | Category | Equity Shares | Price | Amount | Schemes",
    "Alpha Mutual Fund | MF | 10,000 | 200.00 | 2,000,000.00 | 3",
    "Beta Life Insurance Co. | | 10,000 | 200.00 | 2,000,000.00 | 1",
    "Total | | 20,000 | | 4,000,000.00 |",
]


def _pdf(*pages: list[str]) -> bytes:
    buffer = io.BytesIO()
    pdf = canvas.Canvas(buffer)
    for lines in pages:
        y = 780
        for line in lines:
            pdf.drawString(40, y, line)
            y -= 16
        pdf.showPage()
    pdf.save()
    return buffer.getvalue()


def _extract(client: TestClient, deal_id: str, data: bytes, doc_type: str, name: str) -> str:
    response = upload(client, deal_id, data, filename=name, doc_type=doc_type)
    assert response.status_code == 201, response.text
    doc_id = str(response.json()["result"]["doc_id"])
    started = client.post(f"/api/v1/documents/{doc_id}/extract", headers=headers("u-maker"))
    assert started.status_code == 202, started.text
    return doc_id


def _summary(client: TestClient, doc_id: str) -> dict:  # type: ignore[type-arg]
    body = client.get(f"/api/v1/documents/{doc_id}/extraction", headers=headers("u-maker")).json()
    assert body["result"]["status"] == "DONE", body
    return dict(body["result"]["summary"])


def _candidates(client: TestClient, deal_id: str, prefix: str = "") -> list[dict]:  # type: ignore[type-arg]
    response = client.get(
        f"/api/v1/deals/{deal_id}/candidates",
        params={"field_prefix": prefix} if prefix else {},
        headers=headers("u-maker"),
    )
    return list(response.json()["result"]["items"])


def test_anchor_letter_upload_gives_the_contract_investor_list(
    client: TestClient,
) -> None:
    deal_id = create_deal(client)
    doc_id = _extract(client, deal_id, _pdf(ANCHOR_PAGE), "ANCHOR_LETTER", "anchor.pdf")
    summary = _summary(client, doc_id)
    assert summary["status"] == "COMPLETED" and summary["doc_type"] == "ANCHOR_LETTER"
    items = {c["field_key"]: c for c in _candidates(client, deal_id, "anchor.")}
    investors = json.loads(items["anchor.investors"]["value_text"])
    assert investors[0] == {
        "name": "Alpha Mutual Fund",
        "category": "MF",
        "shares": "10000",
        "price": "200.00",
        "amount": "2000000.00",
        "scheme_count": "3",
    }
    assert items["anchor.total_shares"]["value_decimal"] == "20000"
    assert items["anchor.total_shares"]["reader"] == "RULE"
    assert items["anchor.total_shares"]["page_index0"] == 0
    assert "20,000" in items["anchor.total_shares"]["excerpt"]
    assert items["anchor.total_shares"]["source_document_id"] == doc_id


def test_a_missing_expected_field_is_reported_not_stored_as_a_value(
    client: TestClient,
) -> None:
    deal_id = create_deal(client)
    doc_id = _extract(client, deal_id, _pdf(ANCHOR_PAGE), "ANCHOR_LETTER", "anchor.pdf")
    summary = _summary(client, doc_id)
    assert "anchor.lockin_30_shares" in summary["not_found"]
    keys = {c["field_key"] for c in _candidates(client, deal_id, "anchor.")}
    assert "anchor.lockin_30_shares" not in keys


def test_a_footing_failure_in_the_anchor_table_becomes_a_conflict(
    client: TestClient,
) -> None:
    bad = [*ANCHOR_PAGE[:-1], "Total | | 25,000 | | 4,000,000.00 |"]
    deal_id = create_deal(client)
    _extract(client, deal_id, _pdf(bad), "ANCHOR_LETTER", "anchor_bad.pdf")
    conflicts = client.get(f"/api/v1/deals/{deal_id}/conflicts", headers=headers("u-maker"))
    items = conflicts.json()["result"]["items"]
    assert [(c["field_key"], c["kind"], c["status"]) for c in items] == [
        ("anchor.total_shares", "FOOTING", "OPEN")
    ]


def test_a_snapshot_without_an_access_time_carries_the_timestamp_flag(
    client: TestClient,
) -> None:
    page = ["PUBLIC SNAPSHOT", "Source: Synthetic Portal", "Lot Size: 100"]
    deal_id = create_deal(client)
    doc_id = _extract(client, deal_id, _pdf(page), "PUBLIC_SNAPSHOT", "snapshot.pdf")
    summary = _summary(client, doc_id)
    assert summary["flags"] == ["TIMESTAMP_MISSING"]
    lot = _candidates(client, deal_id, "issue.lot_size")
    assert [c["value_decimal"] for c in lot] == ["100"]


def test_a_snapshot_with_an_access_time_has_no_flag(client: TestClient) -> None:
    page = ["PUBLIC SNAPSHOT", "Captured At: 10:30 on the run sheet", "Lot Size: 100"]
    deal_id = create_deal(client)
    doc_id = _extract(client, deal_id, _pdf(page), "PUBLIC_SNAPSHOT", "snapshot.pdf")
    assert _summary(client, doc_id)["flags"] == []


def test_two_documents_with_different_price_bands_give_two_candidates_and_a_conflict(
    client: TestClient,
) -> None:
    deal_id = create_deal(client)
    _extract(
        client,
        deal_id,
        _pdf(["EXCHANGE ISSUE INFORMATION", "Floor Price: Rs. 100", "Cap Price: Rs. 105"]),
        "EXCHANGE_ISSUE_INFO",
        "exchange.pdf",
    )
    _extract(
        client,
        deal_id,
        _pdf(["PRICE BAND ADVERTISEMENT", "Floor Price: Rs. 100", "Cap Price: Rs. 110"]),
        "PRICE_BAND_AD",
        "ad.pdf",
    )
    caps = _candidates(client, deal_id, "issue.price_band_cap")
    assert sorted(c["value_decimal"] for c in caps) == ["105", "110"]
    assert len({c["source_document_id"] for c in caps}) == 2
    items = client.get(f"/api/v1/deals/{deal_id}/conflicts", headers=headers("u-maker")).json()[
        "result"
    ]["items"]
    assert [(c["field_key"], c["kind"], len(c["candidate_ids"])) for c in items] == [
        ("issue.price_band_cap", "VALUE", 2)
    ]
    assert {c["field_key"] for c in items} != {"issue.price_band_floor"}  # the floors agree


def test_equal_price_bands_raise_no_conflict(client: TestClient) -> None:
    deal_id = create_deal(client)
    band = ["Floor Price: Rs. 100", "Cap Price: Rs. 105"]
    _extract(
        client,
        deal_id,
        _pdf(["EXCHANGE ISSUE INFORMATION", *band]),
        "EXCHANGE_ISSUE_INFO",
        "a.pdf",
    )
    _extract(
        client,
        deal_id,
        _pdf(["PRICE BAND ADVERTISEMENT", *band]),
        "PRICE_BAND_AD",
        "b.pdf",
    )
    conflicts = client.get(f"/api/v1/deals/{deal_id}/conflicts", headers=headers("u-maker"))
    assert conflicts.json()["result"]["items"] == []


def test_a_type_with_no_reader_ends_with_a_clear_status(client: TestClient) -> None:
    deal_id = create_deal(client)
    doc_id = _extract(client, deal_id, _pdf(["Plain note"]), "OTHER", "note.pdf")
    summary = _summary(client, doc_id)
    assert summary["status"] == "UNSUPPORTED_DOCUMENT_TYPE"
    assert summary["doc_type"] == "OTHER" and summary["candidates"] == 0
    assert _candidates(client, deal_id) == []


def test_offer_documents_keep_the_offer_pipeline(app: FastAPI, client: TestClient) -> None:
    from app.reading import job as job_module

    calls: list[str] = []
    original = job_module.run_pipeline  # type: ignore[attr-defined]

    def spy(path: Path, **options: Any) -> PipelineResult:
        calls.append(path.name)
        return original(path, **options)

    job_module.run_pipeline = spy  # type: ignore[attr-defined,assignment]
    try:
        deal_id = create_deal(client)
        doc_id = _extract(client, deal_id, _pdf(["RED HERRING PROSPECTUS"]), "RHP", "rhp.pdf")
        assert _summary(client, doc_id)["status"] == "COMPLETED"
    finally:
        job_module.run_pipeline = original  # type: ignore[attr-defined]
    assert len(calls) == 1


def test_the_status_response_lists_missing_mandatory_fields(client: TestClient) -> None:
    deal_id = create_deal(client)
    doc_id = _extract(client, deal_id, _pdf(ANCHOR_PAGE), "ANCHOR_LETTER", "anchor.pdf")
    body = client.get(f"/api/v1/documents/{doc_id}/extraction", headers=headers("u-maker")).json()
    warnings = body["result"]["mandatory_warnings"]
    assert warnings, "a deal with only an anchor letter lacks critical offer fields"
    assert {"field_key", "bank_field", "severity", "message"} <= set(warnings[0])
    assert all(w["severity"] == "CRITICAL" for w in warnings)
    present = {c["field_key"] for c in _candidates(client, deal_id)}
    assert not present & {w["field_key"] for w in warnings}


STANDARD_ANCHOR_PAGE = [
    "The Board at its meeting held on March 2, 2031, has finalized the allocation of 1,000",
    "Equity Shares in aggregate, to Anchor Investors at the Anchor Investor Allocation Price of",
    "Rs 100.00/- per Equity Share in the following manner:",
    "1. SYNTHETIC GROWTH FUND 600 60.00% 100.00 60,000.00",
    "2. EXAMPLE TRUSTEE CO",
    "LTD A/C SAMPLE FUND 400 40.00% 100.00 40,000.00",
    "TOTAL 1,000 100.00% 1,00,000.00",
]


def test_a_standard_anchor_letter_gives_rows_totals_and_concentration(
    client: TestClient,
) -> None:
    deal_id = create_deal(client)
    _extract(client, deal_id, _pdf(STANDARD_ANCHOR_PAGE), "ANCHOR_LETTER", "standard.pdf")
    items = {c["field_key"]: c for c in _candidates(client, deal_id, "anchor.")}
    investors = json.loads(items["anchor.investors"]["value_text"])
    assert [(i["name"], i["shares"]) for i in investors] == [
        ("SYNTHETIC GROWTH FUND", "600"),
        ("EXAMPLE TRUSTEE CO LTD A/C SAMPLE FUND", "400"),
    ]
    assert items["anchor.total_shares"]["value_decimal"] == "1000"
    assert items["anchor.price"]["value_decimal"] == "100.00"
    assert items["anchor.top5_pct"]["value_decimal"] == "100"
    assert items["anchor.num_investors"]["value_decimal"] == "2"


def test_a_planted_price_change_in_a_published_layout_raises_a_conflict(
    client: TestClient,
) -> None:
    deal_id = create_deal(client)
    _extract(
        client,
        deal_id,
        _pdf(["Issue Information", "Price Range Rs. 120 to Rs. 126 per Equity Share"]),
        "EXCHANGE_ISSUE_INFO",
        "exchange.pdf",
    )
    _extract(
        client,
        deal_id,
        _pdf(["Security Parameters", "Price Range Rs. 120 to Rs. 128 per Equity Share"]),
        "POST_ANCHOR_PARAMETERS",
        "parameters.pdf",
    )
    items = client.get(f"/api/v1/deals/{deal_id}/conflicts", headers=headers("u-maker")).json()[
        "result"
    ]["items"]
    assert [(c["field_key"], c["kind"]) for c in items] == [("issue.price_band_cap", "VALUE")]


def test_an_offer_document_value_that_differs_from_an_exchange_page_raises_a_conflict(
    client: TestClient,
) -> None:
    import os

    from app.models.fields import FieldCandidate
    from app.reading.pipeline import EXTRACTOR_VERSION
    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session

    deal_id = create_deal(client)
    rhp = upload(
        client,
        deal_id,
        _pdf(["RED HERRING PROSPECTUS"]),
        filename="rhp.pdf",
        doc_type="RHP",
    )
    rhp_id = str(rhp.json()["result"]["doc_id"])
    with Session(create_engine(os.environ["DATABASE_URL"])) as db:
        db.add(
            FieldCandidate(
                deal_id=deal_id, field_key="issue.ofs_shares", value_decimal=Decimal("2000000"),
                unit_canonical="SHARES", period_key="STATIC", source_document_id=rhp_id,
                pdf_page_index=5, reader="A", extractor_version=EXTRACTOR_VERSION,
                validation_status="PENDING",
            )
        )  # fmt: skip
        db.commit()
    _extract(
        client,
        deal_id,
        _pdf(["Issue Information", "Initial Public Offer comprising of Offer for Sale of up to",
              "2,100,000 Equity Shares"]),
        "EXCHANGE_ISSUE_INFO",
        "exchange.pdf",
    )  # fmt: skip
    items = client.get(f"/api/v1/deals/{deal_id}/conflicts", headers=headers("u-maker")).json()[
        "result"
    ]["items"]
    assert [(c["field_key"], c["kind"]) for c in items] == [("issue.ofs_shares", "VALUE")]


def test_missing_fields_wait_until_every_document_is_read(app: FastAPI, client: TestClient) -> None:
    """The check covers the whole deal, so it stays empty while another file is still reading."""
    deal_id = create_deal(client)
    doc_id = _extract(client, deal_id, _pdf(ANCHOR_PAGE), "ANCHOR_LETTER", "anchor.pdf")
    app.state.extract_autorun = False  # the RHP stays queued, as on a busy server
    try:
        _extract(client, deal_id, _pdf(["RED HERRING PROSPECTUS"]), "RHP", "rhp.pdf")
        body = client.get(
            f"/api/v1/documents/{doc_id}/extraction", headers=headers("u-maker")
        ).json()
    finally:
        app.state.extract_autorun = True
    assert body["result"]["status"] == "DONE"
    assert body["result"]["mandatory_warnings"] == []
