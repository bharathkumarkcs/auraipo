"""POST /evidence/accept-agreed: agreed facts, open conflicts, and earlier conflict choices.

All values are SYNTHETIC.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from pathlib import Path

import pytest
from app.models.base import utc_now
from app.models.conflicts import Conflict, ConflictDecision, ConflictMember
from app.models.deals import Deal
from app.models.documents import Document
from app.models.fields import AcceptedValue, FieldCandidate
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import select

MAKER = {"X-Acting-User": "u-maker"}


def _app(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> FastAPI:
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path / 'agreed.db'}")
    monkeypatch.setenv("ALLOW_ACTING_USER_HEADER", "true")
    from app.main import create_app

    return create_app(init_on_create=True)


def _cand(
    deal_id: str, doc_id: str, key: str, period: str, value: str, reader: str = "A"
):  # noqa: ANN202
    return FieldCandidate(
        deal_id=deal_id, field_key=key, period_key=period, value_decimal=Decimal(value),
        unit_canonical="INR", scope="restated_consolidated", reader=reader,
        source_document_id=doc_id, pdf_page_index=2, printed_page_label="2",
        confidence=Decimal("0.9"), validation_status="PENDING", created_at=utc_now(),
    )  # fmt: skip


def _seed(app: FastAPI) -> dict[str, str]:
    with app.state.session_factory() as s:
        deal = Deal(name="SYNTHETIC deal", issuer="SYNTHETIC Ltd", board="MAINBOARD",
                    state="CREATED", created_by="u-maker")  # fmt: skip
        s.add(deal)
        s.flush()
        doc = Document(
            deal_id=deal.id, doc_type="RHP", sha256="d" * 64, filename="s.pdf",
            storage_path="s.pdf", size_bytes=10, page_count=4, authority_tier=1,
            source_owner="SYNTHETIC", confidentiality="PUBLIC", version_label="v1",
            doc_date=dt.date(2026, 1, 1), licence_note="synthetic", ocr_status="DONE",
        )  # fmt: skip
        s.add(doc)
        s.flush()
        agreed = _cand(deal.id, doc.id, "fin.revenue", "FULL_YEAR:2026-03-31", "100")
        open_a = _cand(deal.id, doc.id, "fin.pbt", "FULL_YEAR:2026-03-31", "10")
        open_b = _cand(deal.id, doc.id, "fin.pbt", "FULL_YEAR:2026-03-31", "12", "RULE")
        done_a = _cand(deal.id, doc.id, "fin.pat", "FULL_YEAR:2026-03-31", "8")
        done_b = _cand(deal.id, doc.id, "fin.pat", "FULL_YEAR:2026-03-31", "9", "RULE")
        s.add_all([agreed, open_a, open_b, done_a, done_b])
        s.flush()
        open_c = Conflict(deal_id=deal.id, field_key="fin.pbt", kind="VALUE", status="OPEN")
        done_c = Conflict(deal_id=deal.id, field_key="fin.pat", kind="VALUE", status="RESOLVED")
        s.add_all([open_c, done_c])
        s.flush()
        s.add_all([
            ConflictMember(conflict_id=open_c.id, candidate_id=open_a.id, ladder_rank=1),
            ConflictMember(conflict_id=open_c.id, candidate_id=open_b.id, ladder_rank=2),
            ConflictMember(conflict_id=done_c.id, candidate_id=done_a.id, ladder_rank=1),
            ConflictMember(conflict_id=done_c.id, candidate_id=done_b.id, ladder_rank=2),
            ConflictDecision(conflict_id=done_c.id, chosen_candidate_id=done_a.id,
                             reason="SYNTHETIC: the offer document governs", decided_by="u-maker"),
        ])  # fmt: skip
        s.commit()
        return {"deal": deal.id, "agreed": agreed.id, "chosen": done_a.id}


@pytest.mark.contract
def test_accept_agreed_takes_agreed_and_earlier_choices_but_not_open_conflicts(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    app = _app(monkeypatch, tmp_path)
    ids = _seed(app)
    client = TestClient(app)

    first = client.post(f"/api/v1/deals/{ids['deal']}/evidence/accept-agreed", headers=MAKER)
    assert first.status_code == 200, first.text
    assert first.json()["result"]["accepted"] == 2

    with app.state.session_factory() as s:
        accepted = {a.field_key: a.candidate_id for a in s.scalars(select(AcceptedValue))}
    assert accepted == {"fin.revenue": ids["agreed"], "fin.pat": ids["chosen"]}  # pbt left open

    again = client.post(f"/api/v1/deals/{ids['deal']}/evidence/accept-agreed", headers=MAKER)
    assert again.json()["result"]["accepted"] == 0
