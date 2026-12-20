"""T5 gold-labelling API: open a field (page and box), save a versioned label with a status."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from pathlib import Path

import pytest
from app.extract.gold_labels import GoldLabel
from app.models.base import utc_now
from app.models.deals import Deal
from app.models.documents import Document
from app.models.fields import FieldCandidate
from app.models.review import AuditEvent
from app.review.audit_chain import verify_chain
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import select

MAKER = {"X-Acting-User": "u-maker"}
KEY = "fin.pat"


def _app(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> FastAPI:
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path / 'gold.db'}")
    from app.main import create_app

    return create_app(init_on_create=True)


def _seed(app: FastAPI, owner: str = "u-maker") -> str:
    with app.state.session_factory() as s:
        deal = Deal(name="SYNTHETIC", issuer="SYNTHETIC", board="MAINBOARD", created_by=owner)
        s.add(deal)
        s.flush()
        doc = Document(
            deal_id=deal.id, doc_type="RHP", sha256="c" * 64, filename="g.pdf", storage_path="g",
            size_bytes=1, page_count=9, authority_tier=1, source_owner="SYNTHETIC",
            confidentiality="PUBLIC", version_label="v1", doc_date=dt.date(2026, 1, 1),
            licence_note="synthetic", ocr_status="DONE",
        )  # fmt: skip
        s.add(doc)
        s.flush()
        s.add(
            FieldCandidate(
                deal_id=deal.id, field_key=KEY, period_key="2026-03-31",
                value_decimal=Decimal("10.5"), reader="RULE", source_document_id=doc.id,
                pdf_page_index=7, bbox=[10.0, 20.0, 30.0, 40.0], confidence=Decimal("0.9"),
                created_at=utc_now(),
            )
        )  # fmt: skip
        s.commit()
        return deal.id


def _url(deal: str, tail: str) -> str:
    return f"/api/v1/deals/{deal}/gold/fields/{KEY}{tail}"


@pytest.mark.contract
def test_open_returns_page_and_box_of_the_best_candidate(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    app = _app(monkeypatch, tmp_path)
    deal = _seed(app)
    r = TestClient(app).get(_url(deal, "?period_key=2026-03-31"), headers=MAKER)
    assert r.status_code == 200
    result = r.json()["result"]
    assert result["location"]["page"] == 7
    assert result["location"]["bbox"] == [10.0, 20.0, 30.0, 40.0]
    assert result["label"] is None


@pytest.mark.contract
def test_open_with_no_candidate_still_works_without_a_location(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    app = _app(monkeypatch, tmp_path)
    deal = _seed(app)
    r = TestClient(app).get(_url(deal, "?period_key=1999-03-31"), headers=MAKER)
    assert r.status_code == 200
    assert r.json()["result"]["location"] is None


@pytest.mark.contract
def test_save_versions_the_label_and_audits(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    app = _app(monkeypatch, tmp_path)
    deal = _seed(app)
    c = TestClient(app)
    body = {
        "period_key": "2026-03-31",
        "value": "10.50",
        "status": "LABELLED",
        "note": "",
    }
    one = c.post(_url(deal, "/label"), json=body, headers=MAKER)
    assert one.status_code == 200 and one.json()["result"]["version"] == 1
    two = c.post(_url(deal, "/label"), json={**body, "status": "UNSURE"}, headers=MAKER)
    assert two.json()["result"]["version"] == 2
    shown = c.get(_url(deal, "?period_key=2026-03-31"), headers=MAKER).json()["result"]["label"]
    assert (shown["version"], shown["status"]) == (2, "UNSURE")
    with app.state.session_factory() as s:
        assert len(s.scalars(select(GoldLabel)).all()) == 2
        events = s.scalars(select(AuditEvent).where(AuditEvent.deal_id == deal)).all()
        assert [e.action for e in events] == ["GOLD_LABEL_SAVE"] * 2
        assert verify_chain(s, deal)["valid"] is True


@pytest.mark.contract
def test_not_in_document_needs_no_value_but_a_label_does(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    app = _app(monkeypatch, tmp_path)
    deal = _seed(app)
    c = TestClient(app)
    ok = c.post(_url(deal, "/label"), json={"period_key": "STATIC", "value": "",
                "status": "NOT_IN_DOCUMENT", "note": "printed as [●]"}, headers=MAKER)  # fmt: skip
    assert ok.status_code == 200
    bad = c.post(_url(deal, "/label"), json={"period_key": "STATIC", "value": " ",
                 "status": "LABELLED", "note": ""}, headers=MAKER)  # fmt: skip
    assert bad.status_code == 422
    unknown = c.post(_url(deal, "/label"), json={"period_key": "STATIC", "value": "1",
                     "status": "VERIFIED", "note": ""}, headers=MAKER)  # fmt: skip
    assert unknown.status_code == 422


@pytest.mark.contract
def test_only_human_writer_roles_on_their_own_deal(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    app = _app(monkeypatch, tmp_path)
    deal = _seed(app)
    other = _seed(app, owner="u-dual")
    c = TestClient(app)
    body = {"period_key": "STATIC", "value": "1", "status": "LABELLED", "note": ""}
    assert (
        c.get(
            _url(deal, ""),
        ).status_code
        == 403
    )
    assert (
        c.post(_url(deal, "/label"), json=body, headers={"X-Acting-User": "u-ai"}).status_code
        == 403
    )
    assert c.get(_url(deal, ""), headers={"X-Acting-User": "u-ai"}).status_code == 403
    reviewer = {"X-Acting-User": "u-reviewer"}
    assert c.post(_url(deal, "/label"), json=body, headers=reviewer).status_code == 403
    assert c.post(_url(other, "/label"), json=body, headers=MAKER).status_code == 404
    assert c.get(_url(other, ""), headers=MAKER).status_code == 404
