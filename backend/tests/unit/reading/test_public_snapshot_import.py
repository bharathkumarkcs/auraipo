"""Unit tests for Task A17: public snapshot import (PDF, HTML, XLSX) and conflict tracking."""

from __future__ import annotations

import json
from decimal import Decimal
from pathlib import Path

import openpyxl
import pytest
from reportlab.pdfgen import canvas


def _make_pdf(path: Path, lines: list[str]) -> Path:
    c = canvas.Canvas(str(path))
    y = 750
    for line in lines:
        c.drawString(50, y, line)
        y -= 20
    c.save()
    return path


@pytest.mark.unit
def test_import_pdf_snapshot_extracts_metadata_dates_lot_and_subscription(
    tmp_path: Path,
) -> None:
    from app.reading.public_snapshot import import_public_snapshot
    from app.vault.registry import DocType

    pdf_path = _make_pdf(
        tmp_path / "snapshot.pdf",
        [
            "Source: Exchange Portal",
            "Source URL: https://example-portal.invalid/ipo/sample",
            "Captured At: October 15, 2026 14:30 IST",
            "Lot Size: 75 Shares",
            "Issue Open Date: October 14, 2026",
            "Issue Close Date: October 16, 2026",
            "Subscription QIB: 12.50x",
            "Subscription NII: 8.25x",
            "Subscription Retail: 4.10x",
            "Subscription Total: 8.95x",
        ],
    )
    res = import_public_snapshot(pdf_path, document_id="snap-pdf")

    assert res.doc_type is DocType.PUBLIC_SNAPSHOT
    assert res.source_rank == 5
    assert res.metadata.source_name == "Exchange Portal"
    assert res.metadata.source_url == "https://example-portal.invalid/ipo/sample"
    assert res.metadata.captured_at == "October 15, 2026 14:30 IST"

    by_key = {c.key: c for c in res.candidates}
    assert by_key["issue.lot_size"].value == "75"
    assert by_key["issue.open_date"].value == "2026-10-14"
    assert by_key["issue.close_date"].value == "2026-10-16"
    sub = json.loads(by_key["mkt.subscription_snapshot"].value or "{}")
    assert sub == {"qib": "12.50", "nii": "8.25", "retail": "4.10", "total": "8.95"}
    assert "TIMESTAMP_MISSING" not in by_key["issue.lot_size"].flags


@pytest.mark.unit
def test_import_html_snapshot_missing_timestamp_flags_and_adds_gmp_caveat(
    tmp_path: Path,
) -> None:
    from app.reading.public_snapshot import GMP_CAVEAT, import_public_snapshot

    html_path = tmp_path / "portal.html"
    html_path.write_text(
        "<html><body>"
        "<p>Source: Public Tracker</p>"
        "<p>URL: https://tracker.invalid/gmp</p>"
        "<table>"
        "<tr><td>Lot Size</td><td>60 Shares</td></tr>"
        "<tr><td>Grey Market Premium (GMP)</td><td>45.00</td></tr>"
        "<tr><td>Retail Subscription</td><td>3.20x</td></tr>"
        "</table>"
        "</body></html>",
        encoding="utf-8",
    )
    res = import_public_snapshot(html_path, document_id="snap-html")

    assert res.metadata.captured_at == ""
    by_key = {c.key: c for c in res.candidates}
    assert by_key["issue.lot_size"].value == "60"
    assert "TIMESTAMP_MISSING" in by_key["issue.lot_size"].flags
    assert by_key["mkt.gmp_value"].value == "45.00"
    assert by_key["mkt.gmp_value"].caveat == GMP_CAVEAT
    assert GMP_CAVEAT == "unofficial, volatile, not for reliance"
    assert "TIMESTAMP_MISSING" in by_key["mkt.gmp_value"].flags


@pytest.mark.unit
def test_import_xlsx_snapshot_and_conflict_with_offer_document(tmp_path: Path) -> None:
    from app.conflicts.detector import Candidate as ConflictCandidate
    from app.conflicts.detector import detect_conflict
    from app.reading.public_snapshot import import_public_snapshot

    xlsx_path = tmp_path / "portal.xlsx"
    wb = openpyxl.Workbook()
    ws = wb.active
    assert ws is not None
    ws.append(["Source", "Market Snapshot Sheet"])
    ws.append(["Captured At", "2026-10-16 17:00 IST"])
    ws.append(["Lot Size", "80"])
    ws.append(["Issue Open Date", "2026-10-14"])
    ws.append(["Issue Close Date", "2026-10-17"])
    ws.append(["Subscription QIB", "18.00x"])
    wb.save(xlsx_path)

    res = import_public_snapshot(xlsx_path, document_id="snap-xlsx")
    lot_cand = next(c for c in res.candidates if c.key == "issue.lot_size")
    assert lot_cand.value == "80"
    assert res.metadata.captured_at == "2026-10-16 17:00 IST"

    offer_cand = ConflictCandidate(
        candidate_id="rhp-lot",
        field_key="issue.lot_size",
        document_id="doc-rhp",
        authority_tier=1,
        value=Decimal("75"),
        pdf_page_index=0,
    )
    snap_conflict_cand = lot_cand.to_conflict_candidate("snap-lot")
    assert snap_conflict_cand is not None
    conflict = detect_conflict([offer_cand, snap_conflict_cand])
    assert conflict is not None and conflict.kind == "VALUE"
    assert {c.value for c in conflict.candidates} == {Decimal("75"), Decimal("80")}
