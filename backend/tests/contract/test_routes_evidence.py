"""T2 Evidence Map API: field tree, candidates, accept, correct, not-available (synthetic data)."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from pathlib import Path

import pytest
from app.models.base import new_uuid, utc_now
from app.models.deals import Deal
from app.models.documents import Document
from app.models.fields import AcceptedValue, FieldCandidate
from app.models.review import AuditEvent
from app.review.audit_chain import verify_chain
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import select

MAKER = {"X-Acting-User": "u-maker"}
CHECKER = {"X-Acting-User": "u-checker"}
AI = {"X-Acting-User": "u-ai"}
KEY = "fin.revenue_from_operations"


def _app(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> FastAPI:
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path / 'evidence.db'}")
    from app.main import create_app

    return create_app(init_on_create=True)


def _seed(
    app: FastAPI, *, owner: str = "u-maker", confidentiality: str = "PUBLIC"
) -> dict[str, str]:
    with app.state.session_factory() as s:
        deal = Deal(
            name="SYNTHETIC deal",
            issuer="SYNTHETIC Ltd",
            board="MAINBOARD",
            state="CREATED",
            created_by=owner,
        )
        s.add(deal)
        s.flush()
        doc = Document(
            deal_id=deal.id, doc_type="RHP", sha256="b" * 64, filename="s.pdf",
            storage_path="s.pdf", size_bytes=10, page_count=3, authority_tier=1,
            source_owner="SYNTHETIC", confidentiality=confidentiality, version_label="v1",
            doc_date=dt.date(2026, 1, 1), licence_note="synthetic", ocr_status="DONE",
        )  # fmt: skip
        s.add(doc)
        s.flush()
        ids: dict[str, str] = {"deal": deal.id, "doc": doc.id}
        for tag, reader, value in (("a", "A", "100.50"), ("b", "B", "100.00")):
            cand = FieldCandidate(
                deal_id=deal.id, field_key=KEY, period_key="FY25", value_decimal=Decimal(value),
                unit_canonical="INR_CRORE", reader=reader, source_document_id=doc.id,
                pdf_page_index=2, bbox=[1, 2, 3, 4], confidence=Decimal("0.9"),
                validation_status="PENDING", created_at=utc_now(),
            )  # fmt: skip
            s.add(cand)
            s.flush()
            ids[tag] = cand.id
        s.commit()
    return ids


def _url(deal: str, tail: str = "") -> str:
    return f"/api/v1/deals/{deal}/evidence{tail}"


@pytest.mark.contract
def test_no_user_unknown_user_and_ai_write_are_refused(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    app = _app(monkeypatch, tmp_path)
    ids = _seed(app)
    c = TestClient(app)
    assert c.get(_url(ids["deal"], "/fields")).status_code == 403
    assert (
        c.get(_url(ids["deal"], "/fields"), headers={"X-Acting-User": "nobody"}).status_code == 403
    )
    body = {"candidate_id": ids["a"], "period_key": "FY25"}
    r = c.post(_url(ids["deal"], f"/fields/{KEY}/accept"), json=body, headers=AI)
    assert r.status_code == 403
    assert r.json()["exceptions"][0]["code"] == "AI_ACTOR_FORBIDDEN"


@pytest.mark.contract
def test_read_only_role_reads_but_cannot_write(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    app = _app(monkeypatch, tmp_path)
    ids = _seed(app)
    c = TestClient(app)
    reviewer = {"X-Acting-User": "u-reviewer"}
    read = c.get(_url(ids["deal"], f"/fields/{KEY}/candidates"), headers=reviewer)
    assert read.status_code == 200
    assert len(read.json()["result"]["candidates"]) == 2
    write = c.post(
        _url(ids["deal"], f"/fields/{KEY}/accept"),
        json={"candidate_id": ids["a"], "period_key": "FY25"}, headers=reviewer,
    )  # fmt: skip
    assert write.status_code == 403
    assert write.json()["exceptions"][0]["code"] == "ROLE_FORBIDDEN"


@pytest.mark.contract
def test_field_tree_groups_fields_and_shows_state(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    app = _app(monkeypatch, tmp_path)
    ids = _seed(app)
    r = TestClient(app).get(_url(ids["deal"], "/fields"), headers=MAKER)
    assert r.status_code == 200
    groups = {g["group"]: g for g in r.json()["result"]["groups"]}
    field = groups["fin"]["fields"][0]
    assert (field["field_key"], field["period_key"]) == (KEY, "FY25")
    assert field["candidate_count"] == 2
    assert field["state"] == "OPEN"


@pytest.mark.contract
def test_accept_versions_and_audits(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    app = _app(monkeypatch, tmp_path)
    ids = _seed(app)
    c = TestClient(app)
    url = _url(ids["deal"], f"/fields/{KEY}/accept")
    first = c.post(url, json={"candidate_id": ids["a"], "period_key": "FY25"}, headers=MAKER)
    assert first.status_code == 200
    assert first.json()["result"]["version"] == 1
    second = c.post(url, json={"candidate_id": ids["b"], "period_key": "FY25"}, headers=MAKER)
    assert second.json()["result"]["version"] == 2
    with app.state.session_factory() as s:
        rows = s.scalars(select(AcceptedValue).order_by(AcceptedValue.version)).all()
        assert [r.version for r in rows] == [1, 2]
        assert rows[1].supersedes_id == rows[0].id
        events = s.scalars(select(AuditEvent).where(AuditEvent.deal_id == ids["deal"])).all()
        assert [e.action for e in events] == ["EVIDENCE_ACCEPT", "EVIDENCE_ACCEPT"]
        assert verify_chain(s, ids["deal"])["valid"] is True
    tree = c.get(_url(ids["deal"], "/fields"), headers=MAKER).json()["result"]["groups"]
    assert tree[0]["fields"][0]["state"] == "ACCEPTED"


@pytest.mark.contract
def test_accept_rejects_candidate_of_another_field_or_deal(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    app = _app(monkeypatch, tmp_path)
    ids = _seed(app)
    other = _seed(app)
    r = TestClient(app).post(
        _url(ids["deal"], f"/fields/{KEY}/accept"),
        json={"candidate_id": other["a"], "period_key": "FY25"}, headers=MAKER,
    )  # fmt: skip
    assert r.status_code == 422
    assert r.json()["exceptions"][0]["code"] == "VALIDATION_ERROR"


@pytest.mark.contract
def test_correct_creates_human_candidate_with_reason(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    app = _app(monkeypatch, tmp_path)
    ids = _seed(app)
    c = TestClient(app)
    url = _url(ids["deal"], f"/fields/{KEY}/correct")
    body = {"value": "101.25", "unit": "INR_CRORE", "period_key": "FY25",
            "reason": "Checked against the printed page"}  # fmt: skip
    r = c.post(url, json=body, headers=CHECKER)
    assert r.status_code == 200
    with app.state.session_factory() as s:
        human = s.scalars(select(FieldCandidate).where(FieldCandidate.reader == "HUMAN")).one()
        assert human.value_decimal == Decimal("101.25")
        accepted = s.scalars(select(AcceptedValue)).one()
        assert accepted.candidate_id == human.id
        assert accepted.reason == "Checked against the printed page"
    bad = c.post(url, json={**body, "value": "1e5"}, headers=CHECKER)
    assert bad.status_code == 422
    missing = c.post(url, json={**body, "reason": "  "}, headers=CHECKER)
    assert missing.status_code == 422


@pytest.mark.contract
def test_not_available_needs_a_reason(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    app = _app(monkeypatch, tmp_path)
    ids = _seed(app)
    c = TestClient(app)
    url = _url(ids["deal"], f"/fields/{KEY}/not-available")
    no_reason = c.post(url, json={"period_key": "FY25", "reason": ""}, headers=MAKER)
    assert no_reason.status_code == 422
    ok = c.post(url, json={"period_key": "FY25", "reason": "Not printed in the document"},
                headers=MAKER)  # fmt: skip
    assert ok.status_code == 200
    with app.state.session_factory() as s:
        row = s.scalars(select(AcceptedValue)).one()
        assert row.candidate_id is None
        assert row.reason == "Not printed in the document"
    tree = c.get(_url(ids["deal"], "/fields"), headers=MAKER).json()["result"]["groups"]
    assert tree[0]["fields"][0]["state"] == "NOT_AVAILABLE"


@pytest.mark.contract
def test_wrong_deal_is_not_found_and_leaks_nothing(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    app = _app(monkeypatch, tmp_path)
    ids = _seed(app, owner="u-dual")
    c = TestClient(app)
    for r in (
        c.get(_url(ids["deal"], "/fields"), headers=MAKER),
        c.get(_url(ids["deal"], f"/fields/{KEY}/candidates"), headers=MAKER),
        c.post(_url(ids["deal"], f"/fields/{KEY}/not-available"),
               json={"period_key": "FY25", "reason": "Not printed in the document"}, headers=MAKER),
    ):  # fmt: skip
        assert r.status_code == 404
        assert r.json()["exceptions"][0]["code"] == "NOT_FOUND"
    assert c.get(_url(new_uuid(), "/fields"), headers=MAKER).status_code == 404


@pytest.mark.contract
def test_confidential_source_is_hidden_from_a_maker(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    app = _app(monkeypatch, tmp_path)
    ids = _seed(app, confidentiality="CONFIDENTIAL")
    c = TestClient(app)
    maker = c.get(_url(ids["deal"], f"/fields/{KEY}/candidates"), headers=MAKER).json()["result"]
    assert maker["candidates"] == [] and maker["hidden_by_confidentiality"] == 2
    checker = c.get(_url(ids["deal"], f"/fields/{KEY}/candidates"), headers=CHECKER).json()[
        "result"
    ]
    assert len(checker["candidates"]) == 2
    blocked = c.post(
        _url(ids["deal"], f"/fields/{KEY}/accept"),
        json={"candidate_id": ids["a"], "period_key": "FY25"}, headers=MAKER,
    )  # fmt: skip
    assert blocked.status_code == 403


@pytest.mark.contract
def test_audit_event_is_not_written_when_a_request_is_refused(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    app = _app(monkeypatch, tmp_path)
    ids = _seed(app)
    c = TestClient(app)
    c.post(_url(ids["deal"], f"/fields/{KEY}/not-available"),
           json={"period_key": "FY25", "reason": ""}, headers=MAKER)  # fmt: skip
    with app.state.session_factory() as s:
        assert s.scalars(select(AuditEvent)).all() == []


@pytest.mark.contract
def test_table_evidence_returns_page_box_and_cell_or_not_found(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    from app.models.documents import Block, Cell, Page, Table

    app = _app(monkeypatch, tmp_path)
    ids = _seed(app)
    with app.state.session_factory() as s:
        page = Page(
            document_id=ids["doc"],
            pdf_page_index=2,
            width=Decimal("612"),
            height=Decimal("792"),
            text_layer_quality=Decimal("1"),
        )
        s.add(page)
        s.flush()
        block = Block(
            page_id=page.id,
            kind="TABLE",
            bbox=[40, 100, 560, 420],
            text="Restated Revenue",
            reading_order=0,
        )
        s.add(block)
        s.flush()
        table = Table(page_id=page.id, block_id=block.id, title="Restated P&L", reader="A")
        s.add(table)
        s.flush()
        cell = Cell(
            table_id=table.id,
            row=2,
            col=1,
            row_label="Revenue from operations",
            col_label="FY25",
            text="100.50",
            bbox=[350, 140, 420, 152],
        )
        s.add(cell)
        s.flush()
        cand_tbl = FieldCandidate(
            deal_id=ids["deal"],
            field_key=KEY,
            period_key="FY25",
            value_decimal=Decimal("100.50"),
            unit_canonical="INR_CRORE",
            reader="RULE",
            source_document_id=ids["doc"],
            pdf_page_index=2,
            table_id=table.id,
            cell_id=cell.id,
            bbox=[350, 140, 420, 152],
            confidence=Decimal("0.95"),
            validation_status="PENDING",
            created_at=utc_now(),
        )
        s.add(cand_tbl)
        s.flush()
        tbl_cand_id = cand_tbl.id
        s.commit()

    c = TestClient(app)
    ok = c.get(_url(ids["deal"], f"/candidates/{tbl_cand_id}/table-evidence"), headers=MAKER)
    assert ok.status_code == 200
    result = ok.json()["result"]
    assert result["page"] == 2
    assert result["table_box"] == [40, 100, 560, 420]
    assert result["cell"]["row"] == 2
    assert result["cell"]["col"] == 1
    assert result["cell"]["bbox"] == [350, 140, 420, 152]

    # Candidate without a table returns clear NOT_FOUND
    missing = c.get(_url(ids["deal"], f"/candidates/{ids['b']}/table-evidence"), headers=MAKER)
    assert missing.status_code == 404
    assert missing.json()["exceptions"][0]["code"] == "NOT_FOUND"


@pytest.mark.contract
def test_a_correction_keeps_the_file_and_page_of_the_reading_it_replaces(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    app = _app(monkeypatch, tmp_path)
    ids = _seed(app)
    c = TestClient(app)
    body = {"value": "101.25", "unit": "INR_CRORE", "period_key": "FY25",
            "reason": "The audited table prints 101.25", "from_candidate_id": ids["a"]}  # fmt: skip
    r = c.post(_url(ids["deal"], f"/fields/{KEY}/correct"), json=body, headers=CHECKER)
    assert r.status_code == 200, r.text
    with app.state.session_factory() as s:
        human = s.scalars(select(FieldCandidate).where(FieldCandidate.reader == "HUMAN")).one()
        assert human.source_document_id == ids["doc"]
        assert human.pdf_page_index == 2
        assert human.value_decimal == Decimal("101.25")
        assert human.unit_canonical == "INR_CRORE"


@pytest.mark.contract
def test_a_correction_cannot_borrow_a_reading_of_another_fact(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    app = _app(monkeypatch, tmp_path)
    ids = _seed(app)
    c = TestClient(app)
    body = {"value": "5", "unit": "INR_CRORE", "period_key": "FY25",
            "reason": "Typed for a different fact", "from_candidate_id": ids["a"]}  # fmt: skip
    r = c.post(_url(ids["deal"], "/fields/fin.pat/correct"), json=body, headers=CHECKER)
    assert r.status_code in (404, 422)


@pytest.mark.contract
def test_a_value_typed_without_a_document_is_never_labelled_synthetic(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    from app.workflow.deal_access import load_accepted_facts

    app = _app(monkeypatch, tmp_path)
    ids = _seed(app)
    c = TestClient(app)
    body = {"value": "101.25", "unit": "INR_CRORE", "period_key": "FY25",
            "reason": "Taken from the company's press release"}  # fmt: skip
    resp = c.post(_url(ids["deal"], f"/fields/{KEY}/correct"), json=body, headers=CHECKER)
    assert resp.status_code == 200
    with app.state.session_factory() as s:
        facts = load_accepted_facts(s, ids["deal"])
    assert [f.file_name for f in facts] == ["Entered by reviewer"]
