"""T4 four-output check for the Tonbo slice (lineage, [●] handling, non-recommendation)."""

from __future__ import annotations

import json
import re
from collections.abc import Iterator
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest
from app.api.routes_calculations import router as calc_router
from app.api.routes_outputs import router as outputs_router
from app.db import get_db
from app.errors import AppError
from app.models import Base
from app.models.calc import MetricInput, MetricRun
from app.models.deals import Deal
from app.models.documents import Document
from app.models.fields import AcceptedValue, FieldCandidate
from app.models.outputs import OutputBuild
from app.models.review import User
from app.outputs.ic_note import CALCULATED_ROWS
from app.outputs.numeric_guard import _NUMBER
from docx import Document as WordDocument
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.testclient import TestClient
from openpyxl import load_workbook
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

_FORBIDDEN_WORDS = (
    "recommend",
    "recommended",
    "recommendation",
    "should invest",
    "must invest",
    "buy",
    "subscribe",
)


@pytest.fixture
def tonbo_client(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> Iterator[tuple[TestClient, object]]:
    monkeypatch.setenv("ARTIFACT_DIR", str(tmp_path / "tonbo_artifacts"))
    engine = create_engine(
        f"sqlite:///{tmp_path / 'tonbo_slice.sqlite'}",
        connect_args={"check_same_thread": False},
    )
    Base.metadata.create_all(engine)

    p2_extract = Path(__file__).resolve().parents[4] / "reports" / "bench" / "extract.json"
    if p2_extract.exists():
        extract_data = json.loads(p2_extract.read_text(encoding="utf-8"))
        assert "fin.pat" in extract_data["by_field"]
        assert "fin.revenue_from_operations" in extract_data["by_field"]

    # SYNTHETIC values paired with the exact extract.json / extract_facts.json field keys
    with Session(engine) as db:
        db.add_all(
            [
                User(id="u-maker", display_name="Maker", role_set=["MAKER"], active=True),
                User(
                    id="u-auditor",
                    display_name="Auditor",
                    role_set=["AUDITOR"],
                    active=True,
                ),
                Deal(
                    id="deal-tonbo",
                    name="Tonbo Imaging (SYNTHETIC Slice)",
                    issuer="Tonbo Imaging India Limited",
                    board="MAINBOARD",
                    created_by="u-maker",
                ),
                Document(
                    id="doc-tonbo-rhp",
                    deal_id="deal-tonbo",
                    filename="tonbo_rhp_slice.pdf",
                    doc_type="RHP",
                    confidentiality="PUBLIC",
                    sha256="1" * 64,
                    size_bytes=4096,
                    storage_path="tonbo_rhp_slice.pdf",
                ),
            ]
        )
        db.flush()

        numeric_facts: tuple[tuple[str, str, str, int], ...] = (
            ("fin.pbt", "2026-03-31", "680000000", 93),
            ("fin.finance_costs", "2026-03-31", "45000000", 93),
            ("fin.depreciation_amortisation", "2026-03-31", "35000000", 93),
            ("fin.other_income", "2026-03-31", "20000000", 93),
            ("fin.pat", "2026-03-31", "508800000", 93),
            ("fin.revenue_from_operations", "2026-03-31", "3626480000", 93),
            ("bs.total_equity", "2026-03-31", "2500000000", 91),
            ("bs.long_term_borrowings", "2026-03-31", "300000000", 91),
            ("issue.post_offer_shares", "STATIC", "57282100", 88),
            ("issue.price_cap", "STATIC", "700", 143),
        )
        for idx, (fkey, period, val, page) in enumerate(numeric_facts, 1):
            cid = f"cand-{idx}"
            db.add(
                FieldCandidate(
                    id=cid,
                    deal_id="deal-tonbo",
                    source_document_id="doc-tonbo-rhp",
                    field_key=fkey,
                    period_key=period,
                    value_decimal=Decimal(val),
                    unit_canonical=(
                        "SHARES"
                        if "shares" in fkey
                        else "INR_PER_SHARE" if fkey == "issue.price_cap" else "INR"
                    ),
                    period_start=date(2025, 4, 1) if period != "STATIC" else None,
                    period_end=date(2026, 3, 31) if period != "STATIC" else None,
                    pdf_page_index=page,
                    printed_page_label=str(page),
                    reader="A",
                    validation_status="ACCEPTED",
                )
            )
            db.flush()
            db.add(
                AcceptedValue(
                    id=f"acc-{idx}",
                    deal_id="deal-tonbo",
                    field_key=fkey,
                    period_key=period,
                    candidate_id=cid,
                    accepted_by="u-maker",
                    version=1,
                )
            )

        # [●] not-disclosed entries from Tonbo RHP / extract_facts.json
        not_disclosed = (
            ("issue.price_floor", "[●]", 143),
            ("issue.ofs_value", "₹[●] million", 88),
            ("issue.offer_expenses", "[●]", 138),
        )
        for idx, (fkey, raw_text, page) in enumerate(not_disclosed, 100):
            cid = f"cand-nd-{idx}"
            db.add(
                FieldCandidate(
                    id=cid,
                    deal_id="deal-tonbo",
                    source_document_id="doc-tonbo-rhp",
                    field_key=fkey,
                    period_key="STATIC",
                    value_text=raw_text,
                    pdf_page_index=page,
                    printed_page_label=str(page),
                    reader="A",
                    validation_status="ACCEPTED",
                )
            )
            db.flush()
            db.add(
                AcceptedValue(
                    id=f"acc-nd-{idx}",
                    deal_id="deal-tonbo",
                    field_key=fkey,
                    period_key="STATIC",
                    candidate_id=cid,
                    accepted_by="u-maker",
                    version=1,
                )
            )
        db.commit()

    app = FastAPI()
    app.include_router(calc_router)
    app.include_router(outputs_router)

    def session_override() -> Iterator[Session]:
        with Session(engine) as db:
            yield db

    @app.exception_handler(AppError)
    def app_error(_request: Request, exc: AppError) -> JSONResponse:
        return JSONResponse(
            status_code=exc.http_status,
            content={
                "status": "ERROR",
                "exceptions": [{"code": exc.code, "ref": exc.ref}],
            },
        )

    app.dependency_overrides[get_db] = session_override
    with TestClient(app) as client:
        yield client, engine
    engine.dispose()


def test_tonbo_slice_four_outputs_lineage_not_disclosed_and_non_recommendation(
    tonbo_client: tuple[TestClient, object],
) -> None:
    client, engine = tonbo_client
    headers = {"X-Acting-User": "u-maker"}

    r_calc = client.post(
        "/api/v1/deals/deal-tonbo/calculations/run",
        headers=headers,
        json={"price_basis": "cap", "formulas": ["FM-02", "FM-04", "FM-10", "FM-16"]},
    )
    assert r_calc.status_code == 200
    calc_by_fm = {row["formula_id"]: row for row in r_calc.json()["result"]["results"]}
    assert calc_by_fm["FM-16"]["value"] == "40097470000"
    assert calc_by_fm["FM-02"]["value"] == "740000000"

    r_out = client.post("/api/v1/deals/deal-tonbo/outputs/all", headers=headers)
    assert r_out.status_code == 200
    out_res = r_out.json()["result"]
    assert out_res["cross_check_status"] == "PASS"
    builds = out_res["builds"]
    assert set(builds.keys()) == {
        "excel",
        "note_docx",
        "note_pdf",
        "exceptions",
        "audit",
        "audit_xlsx",
        "audit_csv",
        "schema_records",
    }

    with Session(engine) as db:  # type: ignore[arg-type]
        excel_row = db.get(OutputBuild, builds["excel"]["output_id"])
        docx_row = db.get(OutputBuild, builds["note_docx"]["output_id"])
        audit_row = db.get(OutputBuild, builds["audit"]["output_id"])
        assert excel_row is not None and docx_row is not None and audit_row is not None

        # 1. Excel: every input cell has a source citation comment; formulas live and traced
        wb = load_workbook(excel_row.path, data_only=False)
        sources_ws = wb["Sources"]
        for r_idx in range(2, sources_ws.max_row + 1):
            val_cell = sources_ws.cell(r_idx, 2)
            assert val_cell.comment is not None
            assert "tonbo_rhp_slice.pdf" in val_cell.comment.text
            assert "PDF page:" in val_cell.comment.text
        assert str(wb["Valuation"]["B2"].value).startswith("=")
        assert str(wb["Financials"]["B2"].value).startswith("=")

        # Accepted DB values + metric runs give complete lineage set for numeric verification
        accepted_vals = {
            c.value_decimal
            for c in db.scalars(
                select(FieldCandidate).where(FieldCandidate.deal_id == "deal-tonbo")
            ).all()
            if c.value_decimal is not None
        }
        calc_vals = {
            m.result_decimal
            for m in db.scalars(select(MetricRun).where(MetricRun.deal_id == "deal-tonbo")).all()
            if m.result_decimal is not None
        }
        metric_inputs = db.scalars(select(MetricInput)).all()
        assert all(
            mi.accepted_value_id is not None or mi.prior_metric_run_id is not None
            for mi in metric_inputs
        )
        known_numbers = accepted_vals | calc_vals
        known_pages = {
            Decimal(c.pdf_page_index)
            for c in db.scalars(
                select(FieldCandidate).where(FieldCandidate.deal_id == "deal-tonbo")
            ).all()
            if c.pdf_page_index is not None
        } | {Decimal(0)}

        # 2. IC Note (.docx): trace every number, verify [●] -> Not disclosed, no recommendation
        doc = WordDocument(docx_row.path)
        paragraphs = [p.text for p in doc.paragraphs if p.text.strip()]
        table_rows = [
            [cell.text for cell in row.cells] for table in doc.tables for row in table.rows
        ]
        all_lines = paragraphs + [" | ".join(row) for row in table_rows]
        joined = "\n".join(all_lines)

        # [●] values show as Not disclosed, raw ● absent
        assert "Not disclosed" in joined
        assert "●" not in joined

        # No line of the note contains an investment-recommendation word (the blank decision
        # field labels, filled only by a person, are the one exception)
        for line in all_lines:
            if line == "Recommendation Fields" or line.endswith(" | "):
                continue
            for word in _FORBIDDEN_WORDS:
                assert not re.search(
                    rf"\b{re.escape(word)}\b", line, re.IGNORECASE
                ), f"Forbidden investment word '{word}' found in: {line}"

        # Decision fields (recommendation, sign-offs) remain blank for a person
        decision = [row for row in table_rows if row[0] in {"Recommendation", "Approved by"}]
        assert decision and all(row[1] == "" for row in decision)

        # Every number in a table row is an accepted value (in rupees or crore, at the shown
        # precision), a page number, or sits in a row the note labels as calculated
        def backed(num: Decimal) -> bool:
            places = Decimal(1).scaleb(num.as_tuple().exponent)
            return (
                any(
                    abs(value.quantize(places) - num) <= places
                    for known in known_numbers
                    for value in (known, known / Decimal(10_000_000))
                )
                or num in known_pages
            )

        for row in table_rows:
            if not row or row[0].startswith(CALCULATED_ROWS) or row[0] in {"Date"}:
                continue
            for cell in row[1:]:
                for match in _NUMBER.finditer(re.sub(r"FY\d+|\d+M FY\d+|FM-\d+", "", cell)):
                    num = Decimal(match.group().replace(",", "").rstrip("%"))
                    assert backed(num), f"Unbacked number {num} in note row: {row}"

        # 3. Audit pack JSON contains state hash and records
        audit_payload = json.loads(Path(audit_row.path).read_text(encoding="utf-8"))
        assert audit_payload["built_from_state_hash"] == out_res["built_from_state_hash"]
        assert len(audit_payload["records"]) > 0
