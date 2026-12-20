"""Contract tests for GET /api/v1/fields/{key}/lineage."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from pathlib import Path

import pytest
from app.models.base import utc_now
from app.models.deals import Deal
from app.models.documents import Document
from app.models.fields import FieldCandidate
from fastapi import FastAPI
from fastapi.testclient import TestClient

MAKER = {"X-Acting-User": "u-maker"}
CHECKER = {"X-Acting-User": "u-checker"}
REVIEWER = {"X-Acting-User": "u-reviewer"}
AI = {"X-Acting-User": "u-ai"}


def _app(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> FastAPI:
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path / 'lineage.db'}")
    monkeypatch.setenv("ALLOW_ACTING_USER_HEADER", "true")
    from app.main import create_app

    return create_app(init_on_create=True)


def _seed(app: FastAPI, *, owner: str = "u-maker") -> dict[str, str]:
    with app.state.session_factory() as s:
        deal = Deal(
            name="SYNTHETIC lineage deal",
            issuer="SYNTHETIC Ltd",
            board="MAINBOARD",
            state="CREATED",
            created_by=owner,
        )
        s.add(deal)
        s.flush()
        doc = Document(
            deal_id=deal.id,
            doc_type="RHP",
            sha256="c" * 64,
            filename="s.pdf",
            storage_path="s.pdf",
            size_bytes=10,
            page_count=4,
            authority_tier=1,
            source_owner="SYNTHETIC",
            confidentiality="PUBLIC",
            version_label="v1",
            doc_date=dt.date(2026, 1, 1),
            licence_note="synthetic",
            ocr_status="DONE",
        )
        s.add(doc)
        s.flush()
        cand = FieldCandidate(
            deal_id=deal.id,
            field_key="revenue",
            period_key="FY25",
            value_decimal=Decimal("500"),
            unit_canonical="INR",
            reader="RULE",
            source_document_id=doc.id,
            pdf_page_index=1,
            printed_page_label="1",
            bbox=[1, 2, 3, 4],
            confidence=Decimal("0.95"),
            validation_status="PENDING",
            created_at=utc_now(),
        )
        s.add(cand)
        s.commit()
        return {"deal_id": deal.id, "doc_id": doc.id, "cand_id": cand.id}


@pytest.mark.contract
def test_field_lineage_returns_ordered_versions_with_citations(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    app = _app(monkeypatch, tmp_path)
    ids = _seed(app)
    client = TestClient(app)

    accept = client.post(
        f"/api/v1/deals/{ids['deal_id']}/evidence/fields/revenue/accept",
        json={"candidate_id": ids["cand_id"], "period_key": "FY25"},
        headers=MAKER,
    )
    assert accept.status_code == 200, accept.text

    correct = client.post(
        f"/api/v1/deals/{ids['deal_id']}/evidence/fields/revenue/correct",
        json={
            "value": "480",
            "unit": "INR",
            "period_key": "FY25",
            "reason": "SYNTHETIC: restated revenue from audited table",
        },
        headers=MAKER,
    )
    assert correct.status_code == 200, correct.text

    for headers in (MAKER, REVIEWER):
        resp = client.get(
            "/api/v1/fields/revenue/lineage",
            params={"deal": ids["deal_id"]},
            headers=headers,
        )
        assert resp.status_code == 200, resp.text
        body = resp.json()
        assert set(body) == {"status", "result", "evidence", "exceptions", "meta"}
        res = body["result"]
        assert res["deal_id"] == ids["deal_id"]
        assert res["field_key"] == "revenue"
        versions = res["versions"]
        assert [v["version"] for v in versions] == [1, 2]
        assert [v["value"] for v in versions] == ["500", "480"]
        assert versions[0]["supersedes_id"] is None
        assert versions[1]["supersedes_id"] == versions[0]["accepted_value_id"]
        assert versions[0]["source_document_id"] == ids["doc_id"]
        assert versions[0]["pdf_page_index"] == 1
        assert versions[1]["accepted_by"] == "u-maker"
        assert "restated revenue" in (versions[1]["reason"] or "")


@pytest.mark.contract
def test_field_lineage_refuses_ai_role_wrong_owner_and_missing_deal(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    app = _app(monkeypatch, tmp_path)
    ids = _seed(app, owner="u-checker")
    client = TestClient(app)

    ai_resp = client.get(
        "/api/v1/fields/revenue/lineage",
        params={"deal": ids["deal_id"]},
        headers=AI,
    )
    assert ai_resp.status_code == 403

    other_resp = client.get(
        "/api/v1/fields/revenue/lineage",
        params={"deal": ids["deal_id"]},
        headers=MAKER,
    )
    assert other_resp.status_code == 404

    missing_resp = client.get(
        "/api/v1/fields/revenue/lineage",
        params={"deal": "does-not-exist"},
        headers=MAKER,
    )
    assert missing_resp.status_code == 404


@pytest.mark.contract
def test_field_lineage_validates_query_and_key(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    app = _app(monkeypatch, tmp_path)
    ids = _seed(app)
    client = TestClient(app)

    no_deal = client.get("/api/v1/fields/revenue/lineage", headers=MAKER)
    assert no_deal.status_code == 422

    bad_key = client.get(
        "/api/v1/fields/bad key!/lineage",
        params={"deal": ids["deal_id"]},
        headers=MAKER,
    )
    assert bad_key.status_code == 422
