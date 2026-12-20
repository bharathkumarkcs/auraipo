"""Unit tests for Task A24: page citation verification and multi-page tables."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

import pytest
from app.extract.financials import extract_financials
from app.reading.types import Box, Column, PeriodKind, Row, Table
from app.reading.units import UnitInfo


@pytest.mark.unit
def test_correct_citation_passes_ignoring_case_and_spacing() -> None:
    from app.extract.citation_pages import (
        CITATION_UNVERIFIED,
        verify_prediction_citations,
    )

    preds = {
        "ROW-1": {
            "value": "362.65",
            "unit": "INR million",
            "period": "2026-03-31",
            "basis": "Restated Consolidated",
            "page": "2",
            "cell": "t0:r0:c0",
            "status": "ACCEPTED",
            "quote": "REVENUE   from  operations   362.65",
        }
    }
    pages = {2: "Restated Statement of Profit and Loss\nRevenue from operations 362.65\n"}
    out = verify_prediction_citations(preds, pages)

    assert out["ROW-1"]["status"] == "ACCEPTED"
    assert CITATION_UNVERIFIED not in out["ROW-1"].get("flags", [])


@pytest.mark.unit
def test_quote_on_different_page_downgraded_to_proposed_with_flag() -> None:
    from app.extract.citation_pages import (
        CITATION_UNVERIFIED,
        verify_prediction_citations,
    )

    preds = {
        "ROW-2": {
            "value": "99.50",
            "unit": "INR million",
            "period": "2026-03-31",
            "basis": "Restated Consolidated",
            "page": "1",
            "cell": "",
            "status": "ACCEPTED",
            "quote": "Profit after tax 99.50",
        }
    }
    pages = {1: "Cover page", 5: "Profit after tax 99.50"}
    out = verify_prediction_citations(preds, pages)

    assert out["ROW-2"]["status"] == "PROPOSED"
    assert CITATION_UNVERIFIED in out["ROW-2"]["flags"]


@pytest.mark.unit
def test_off_by_one_page_citation_downgraded_and_never_auto_accepted() -> None:
    from app.extract.citation_pages import (
        CITATION_UNVERIFIED,
        verify_prediction_citations,
    )

    preds = {
        "ROW-3": {
            "value": "500.00",
            "unit": "INR million",
            "period": "2026-03-31",
            "basis": "Restated Consolidated",
            "page": "9",
            "cell": "",
            "status": "FOUND",
            "quote": "Total Equity 500.00",
        }
    }
    pages = {9: "Assets total 500.00", 10: "Total Equity 500.00"}
    out = verify_prediction_citations(preds, pages)

    assert out["ROW-3"]["status"] == "PROPOSED"
    assert CITATION_UNVERIFIED in out["ROW-3"]["flags"]


@pytest.mark.unit
def test_two_page_table_keeps_per_row_page_index_and_verifies_each_page() -> None:
    from app.extract.citation_pages import (
        CITATION_UNVERIFIED,
        verify_prediction_citations,
    )
    from app.extract.prediction_export import build_financial_predictions

    box = Box(x0=10.0, top=100.0, x1=200.0, bottom=112.0)
    spanning_table = Table(
        pages=(10, 11),
        columns=(
            Column(
                index=0,
                edge=150.0,
                header="March 31, 2026",
                period_end=date(2026, 3, 31),
                kind=PeriodKind.FULL_YEAR,
            ),
        ),
        rows=(
            Row(
                label="Revenue from operations",
                values=(Decimal("300.00"),),
                raw=("300.00",),
                pdf_page_index=10,
                top=100.0,
                bottom=112.0,
                box=box,
                confidence=Decimal("0.99"),
            ),
            Row(
                label="Profit after tax",
                values=(Decimal("45.00"),),
                raw=("45.00",),
                pdf_page_index=11,
                top=140.0,
                bottom=152.0,
                box=box,
                confidence=Decimal("0.99"),
            ),
        ),
        unit=UnitInfo(scale=Decimal(1000000), source="caption"),
        scope="restated_consolidated",
        caption=(
            "Restated Consolidated Statement of Profit and Loss",
            "(in ₹ million)",
        ),
    )
    res = extract_financials([spanning_table])
    by_key = {c.key: c for c in res.candidates}
    assert by_key["fin.revenue_from_operations"].page_index == 10
    assert by_key["fin.pat"].page_index == 11

    gold = [
        {
            "id": "SYN-10",
            "key": "fin.revenue_from_operations",
            "period": "2026-03-31",
            "pdf_page_index0": "10",
        },
        {
            "id": "SYN-11",
            "key": "fin.pat",
            "period": "2026-03-31",
            "pdf_page_index0": "11",
        },
    ]
    pages = {
        10: "Restated Consolidated Statement of Profit and Loss\nRevenue from operations 300.00\n",
        11: "Statement of Profit and Loss (continued)\nProfit after tax 45.00\n",
    }
    exported = build_financial_predictions(gold, res.candidates, page_texts=pages)
    verified = verify_prediction_citations(exported, pages)

    assert verified["SYN-10"]["page"] == "10" and verified["SYN-10"]["status"] == "FOUND"
    assert verified["SYN-11"]["page"] == "11" and verified["SYN-11"]["status"] == "FOUND"
    assert CITATION_UNVERIFIED not in verified["SYN-10"].get("flags", [])
    assert CITATION_UNVERIFIED not in verified["SYN-11"].get("flags", [])
