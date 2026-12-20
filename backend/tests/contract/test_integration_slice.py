"""Integration slice tests for mounted page_routes and routes_conflicts."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from pathlib import Path

import pytest
from app.models.base import new_uuid, utc_now
from app.models.conflicts import Conflict, ConflictMember
from app.models.deals import Deal
from app.models.documents import Document
from app.models.fields import FieldCandidate
from app.reading.page_routes import get_page_source
from app.reading.types import Box, Row
from fastapi.testclient import TestClient


class _FakePageSource:
    page_count = 2

    def page_png(self, doc_id: str, page_index: int, dpi: int) -> bytes:
        return b"\x89PNG\r\n\x1a\nfake-png"

    def page_size(self, doc_id: str, page_index: int) -> tuple[float, float]:
        return (500.0, 1000.0)

    def rows(self, doc_id: str, page_index: int) -> list[Row]:
        return [
            Row(
                label="Revenue from operations",
                values=(Decimal("3626.48"),),
                raw=("3,626.48",),
                pdf_page_index=page_index,
                top=200.0,
                bottom=250.0,
                box=Box(x0=100.0, top=200.0, x1=400.0, bottom=250.0),
                confidence=Decimal("0.98"),
            )
        ]


def _seed_conflict(app) -> tuple[str, str, str]:  # type: ignore[no-untyped-def]
    sf = app.state.session_factory
    with sf() as session:
        deal = Deal(
            id=new_uuid(),
            name="Integration Slice Deal",
            issuer="Slice Issuer Ltd",
            board="MAINBOARD",
            state="REVIEW_REQUIRED",
            created_by="u-maker",
            created_at=utc_now(),
        )
        session.add(deal)
        session.flush()

        doc = Document(
            id=new_uuid(),
            deal_id=deal.id,
            doc_type="RHP",
            sha256="a" * 64,
            filename="slice.pdf",
            storage_path="slice.pdf",
            size_bytes=1024,
            page_count=2,
            authority_tier=1,
            source_owner="SEBI",
            confidentiality="PUBLIC",
            version_label="v1",
            doc_date=dt.date(2026, 10, 15),
            licence_note="Public filing",
            ocr_status="DONE",
            created_at=utc_now(),
        )
        session.add(doc)
        session.flush()

        c1 = FieldCandidate(
            id=new_uuid(),
            deal_id=deal.id,
            source_document_id=doc.id,
            field_key="financials.pat",
            period_key="FY25",
            value_decimal=Decimal("420150000"),
            unit_canonical="INR",
            reader="A",
            confidence=Decimal("0.95"),
            validation_status="CONFLICT",
            created_at=utc_now(),
        )
        c2 = FieldCandidate(
            id=new_uuid(),
            deal_id=deal.id,
            source_document_id=doc.id,
            field_key="financials.pat",
            period_key="FY25",
            value_decimal=Decimal("418900000"),
            unit_canonical="INR",
            reader="B",
            confidence=Decimal("0.89"),
            validation_status="CONFLICT",
            created_at=utc_now(),
        )
        session.add_all([c1, c2])
        session.flush()

        conflict = Conflict(
            id=new_uuid(),
            deal_id=deal.id,
            field_key="financials.pat",
            kind="VALUE",
            status="OPEN",
            detected_at=utc_now(),
            created_at=utc_now(),
        )
        session.add(conflict)
        session.flush()

        session.add_all(
            [
                ConflictMember(
                    conflict_id=conflict.id,
                    candidate_id=c1.id,
                    ladder_rank=1,
                    note="RHP p.333",
                    created_at=utc_now(),
                ),
                ConflictMember(
                    conflict_id=conflict.id,
                    candidate_id=c2.id,
                    ladder_rank=2,
                    note="Summary p.48",
                    created_at=utc_now(),
                ),
            ]
        )
        session.commit()
        return conflict.id, c1.id, c2.id


def _seed_document(app) -> str:  # type: ignore[no-untyped-def]
    with app.state.session_factory() as session:
        deal = Deal(
            id=new_uuid(), name="Pages Deal", issuer="Pages Issuer Ltd", board="MAINBOARD",
            state="CREATED", created_by="u-maker", created_at=utc_now(),
        )  # fmt: skip
        session.add(deal)
        session.flush()
        doc = Document(
            id=new_uuid(), deal_id=deal.id, doc_type="RHP", sha256="b" * 64, filename="p.pdf",
            storage_path="p.pdf", size_bytes=10, page_count=2, authority_tier=1,
            source_owner="SEBI", confidentiality="PUBLIC", version_label="v1",
            licence_note="Public filing", ocr_status="DONE", created_at=utc_now(),
        )  # fmt: skip
        session.add(doc)
        session.commit()
        return doc.id


@pytest.mark.contract
def test_mounted_page_routes_enforce_users_table_roles(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Mounted page_routes enforces DbUserDirectory across no-user, AI, read, and write."""
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path / 'pages_slice.db'}")
    from app.main import create_app

    app = create_app(init_on_create=True)
    client = TestClient(app)
    doc_id = _seed_document(app)

    # 1) No user -> 403
    r_none = client.get("/api/v1/documents/doc-1/pages/0/boxes")
    assert r_none.status_code == 403

    # 2) Unknown user -> 403
    r_unknown = client.get(
        "/api/v1/documents/doc-1/pages/0/image",
        headers={"X-Acting-User": "u-does-not-exist"},
    )
    assert r_unknown.status_code == 403

    # 3) AI actor -> 403 AI_ACTOR_FORBIDDEN
    r_ai = client.get(
        "/api/v1/documents/doc-1/pages/0/boxes",
        headers={"X-Acting-User": "u-ai"},
    )
    assert r_ai.status_code == 403
    assert r_ai.json()["exceptions"][0]["code"] == "AI_ACTOR_FORBIDDEN"

    # 4) Read-only role passes auth but the document does not exist -> 404 (deal check)
    r_unknown_doc = client.get(
        "/api/v1/documents/doc-1/pages/0/boxes",
        headers={"X-Acting-User": "u-reviewer"},
    )
    assert r_unknown_doc.status_code == 404

    # 5) With PageSource wired, read-only and write roles both succeed
    app.dependency_overrides[get_page_source] = lambda: _FakePageSource()

    r_read_boxes = client.get(
        f"/api/v1/documents/{doc_id}/pages/0/boxes",
        headers={"X-Acting-User": "u-auditor"},
    )
    assert r_read_boxes.status_code == 200
    boxes = r_read_boxes.json()
    assert boxes["page_index"] == 0
    assert boxes["items"][0]["label"] == "Revenue from operations"
    assert boxes["items"][0]["box"]["x0"] == "0.200000"

    r_write_img = client.get(
        f"/api/v1/documents/{doc_id}/pages/0/image?dpi=150",
        headers={"X-Acting-User": "u-maker"},
    )
    assert r_write_img.status_code == 200
    assert r_write_img.headers["content-type"] == "image/png"


@pytest.mark.contract
def test_mounted_conflict_route_enforces_roles_and_persists_decision(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Mounted routes_conflicts denies no-user, AI, and read-only; allows MAKER/CHECKER."""
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path / 'conflicts_slice.db'}")
    from app.main import create_app

    app = create_app(init_on_create=True)
    conflict_id, cand_1, cand_2 = _seed_conflict(app)
    client = TestClient(app)

    payload = {
        "chosen_candidate_id": cand_1,
        "reason": "RHP restated consolidated figure supersedes summary table.",
    }

    # 1) No user -> 403
    r_none = client.post(f"/api/v1/conflicts/{conflict_id}/decision", json=payload)
    assert r_none.status_code == 403

    # 2) AI actor -> 403
    r_ai = client.post(
        f"/api/v1/conflicts/{conflict_id}/decision",
        headers={"X-Acting-User": "u-ai"},
        json=payload,
    )
    assert r_ai.status_code == 403

    # 3) Read-only roles (REVIEWER, AUDITOR) -> 403 ROLE_FORBIDDEN
    for readonly_user in ("u-reviewer", "u-auditor"):
        r_ro = client.post(
            f"/api/v1/conflicts/{conflict_id}/decision",
            headers={"X-Acting-User": readonly_user},
            json=payload,
        )
        assert r_ro.status_code == 403
        assert r_ro.json()["exceptions"][0]["code"] == "ROLE_FORBIDDEN"

    # 4) Write role (MAKER) -> 200 OK, retains both candidate IDs
    r_ok = client.post(
        f"/api/v1/conflicts/{conflict_id}/decision",
        headers={"X-Acting-User": "u-maker"},
        json=payload,
    )
    assert r_ok.status_code == 200
    res = r_ok.json()["result"]
    assert res["conflict_id"] == conflict_id
    assert res["chosen_candidate_id"] == cand_1
    assert set(res["retained_candidate_ids"]) == {cand_1, cand_2}
    assert res["decided_by"] == "u-maker"

    # 5) Re-deciding closed conflict with CHECKER -> 409 STATE_INVALID
    r_closed = client.post(
        f"/api/v1/conflicts/{conflict_id}/decision",
        headers={"X-Acting-User": "u-checker"},
        json=payload,
    )
    assert r_closed.status_code == 409
    assert r_closed.json()["exceptions"][0]["code"] == "STATE_INVALID"
