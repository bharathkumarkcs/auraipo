"""T2: deal, document and extract routes: roles, deal scoping, limits, audit chain (SYNTHETIC)."""

from __future__ import annotations

import datetime as dt
from collections.abc import Callable
from decimal import Decimal
from typing import TYPE_CHECKING, Any

import pytest
from app.models.review import AuditEvent
from app.reading import job as job_module
from app.reading.pipeline import ExtractedCandidate, PipelineResult
from app.reading.types import Box
from app.review.audit_chain import verify_chain
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import select
from tests.module.p2_helpers import create_deal, error_code, headers, make_pdf, upload

if TYPE_CHECKING:
    # starlette's TestClient is typed against httpx2; import it only for the checker.
    import httpx2 as httpx

pytestmark = pytest.mark.module
DEAL = {"name": "Synthetic Deal", "issuer": "SYNTHETIC LTD", "board": "MAINBOARD"}


def _actions(app: FastAPI, deal_id: str) -> list[str]:
    with app.state.session_factory() as session:
        rows = session.scalars(
            select(AuditEvent).where(AuditEvent.deal_id == deal_id).order_by(AuditEvent.seq)
        ).all()
        return [r.action for r in rows]


# ---- deals -------------------------------------------------------------------------------------


def test_deal_routes_need_a_known_user(client: TestClient) -> None:
    calls: tuple[Callable[[], httpx.Response], ...] = (
        lambda: client.post("/api/v1/deals", json=DEAL),
        lambda: client.get("/api/v1/deals"),
    )
    for call in calls:
        response = call()
        assert response.status_code == 403 and error_code(response) == "ROLE_FORBIDDEN"
    unknown = client.get("/api/v1/deals", headers=headers("u-nobody"))
    assert unknown.status_code == 403


def test_a_write_user_creates_lists_and_gets_a_deal(app: FastAPI, client: TestClient) -> None:
    deal_id = create_deal(client)
    listed = client.get("/api/v1/deals", headers=headers("u-maker")).json()["result"]["items"]
    assert [d["deal_id"] for d in listed] == [deal_id]
    got = client.get(f"/api/v1/deals/{deal_id}", headers=headers("u-maker"))
    assert got.status_code == 200 and got.json()["result"]["created_by"] == "u-maker"
    assert _actions(app, deal_id) == ["deal.create"]


def test_a_read_only_user_cannot_create_but_can_read(client: TestClient) -> None:
    deal_id = create_deal(client)
    denied = client.post("/api/v1/deals", json=DEAL, headers=headers("u-reviewer"))
    assert denied.status_code == 403 and error_code(denied) == "ROLE_FORBIDDEN"
    assert client.get(f"/api/v1/deals/{deal_id}", headers=headers("u-reviewer")).status_code == 200


def test_the_ai_user_can_do_nothing_here(client: TestClient) -> None:
    deal_id = create_deal(client)
    for response in (
        client.post("/api/v1/deals", json=DEAL, headers=headers("u-ai")),
        client.get("/api/v1/deals", headers=headers("u-ai")),
        client.get(f"/api/v1/deals/{deal_id}", headers=headers("u-ai")),
    ):
        assert response.status_code == 403 and error_code(response) == "AI_ACTOR_FORBIDDEN"


def test_a_maker_sees_only_own_deals_and_oversight_roles_see_all(
    client: TestClient,
) -> None:
    mine = create_deal(client, "u-maker", "mine")
    other = create_deal(client, "u-dual", "other")
    seen = {
        d["deal_id"]
        for d in client.get("/api/v1/deals", headers=headers("u-maker")).json()["result"]["items"]
    }
    assert seen == {mine}
    wrong = client.get(f"/api/v1/deals/{other}", headers=headers("u-maker"))
    assert wrong.status_code == 404 and error_code(wrong) == "NOT_FOUND"
    all_seen = client.get("/api/v1/deals", headers=headers("u-auditor")).json()["result"]["items"]
    assert {d["deal_id"] for d in all_seen} == {mine, other}


@pytest.mark.parametrize(
    "body",
    [
        {**DEAL, "board": "OTHER"},
        {**DEAL, "name": ""},
        {**DEAL, "name": "x" * 256},
        {**DEAL, "extra": 1},
        {**DEAL, "issue_open": "2026-12-10", "issue_close": "2026-12-01"},
        {"name": "only a name"},
    ],
)
def test_deal_input_is_validated(client: TestClient, body: dict[str, object]) -> None:
    response = client.post("/api/v1/deals", json=body, headers=headers("u-maker"))
    assert response.status_code == 422 and error_code(response) == "VALIDATION_ERROR"


def test_deal_list_limit_is_capped(client: TestClient) -> None:
    assert client.get("/api/v1/deals?limit=101", headers=headers("u-maker")).status_code == 422
    assert client.get("/api/v1/deals?offset=-1", headers=headers("u-maker")).status_code == 422


# ---- documents ---------------------------------------------------------------------------------


def test_upload_stores_a_pdf_with_checksum_tier_and_confidentiality(
    app: FastAPI, client: TestClient
) -> None:
    deal_id = create_deal(client)
    response = upload(client, deal_id, make_pdf(), confidentiality="PUBLIC")
    assert response.status_code == 201, response.text
    doc = response.json()["result"]
    assert doc["doc_type"] == "RHP" and doc["tier"] == 1 and doc["page_count"] == 2
    assert doc["confidentiality"] == "PUBLIC" and len(doc["sha256"]) == 64
    assert doc["duplicate"] is False and doc["uploaded_by"] == "u-maker"
    listed = client.get(f"/api/v1/deals/{deal_id}/documents", headers=headers("u-maker"))
    assert [d["doc_id"] for d in listed.json()["result"]["items"]] == [doc["doc_id"]]
    got = client.get(f"/api/v1/documents/{doc['doc_id']}", headers=headers("u-maker"))
    assert got.status_code == 200 and got.json()["result"]["sha256"] == doc["sha256"]
    assert _actions(app, deal_id) == ["deal.create", "document.upload"]
    with app.state.session_factory() as session:
        assert verify_chain(session, deal_id)["valid"] is True


def test_upload_roles_no_user_read_only_ai_and_wrong_deal(client: TestClient) -> None:
    deal_id = create_deal(client, "u-maker")
    other = create_deal(client, "u-dual")
    data = make_pdf()
    assert upload(client, deal_id, data, user="").status_code == 403
    read_only = upload(client, deal_id, data, user="u-reviewer")
    assert read_only.status_code == 403 and error_code(read_only) == "ROLE_FORBIDDEN"
    ai = upload(client, deal_id, data, user="u-ai")
    assert ai.status_code == 403 and error_code(ai) == "AI_ACTOR_FORBIDDEN"
    wrong = upload(client, other, data, user="u-maker")
    assert wrong.status_code == 404 and error_code(wrong) == "NOT_FOUND"
    assert upload(client, "no-such-deal", data).status_code == 404


def test_an_oversize_upload_is_rejected_with_413(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("AURA_MAX_UPLOAD_MB", "1")
    deal_id = create_deal(client)
    big = make_pdf() + b"\n%" + b"x" * (1024 * 1024 + 10) + b"\n"
    response = upload(client, deal_id, big)
    assert response.status_code == 413 and error_code(response) == "FILE_REJECTED"
    assert response.json()["result"]["details"]["reason"] == "TOO_LARGE"


@pytest.mark.parametrize(
    ("filename", "data", "reason"),
    [
        ("notes.txt", b"hello", "NOT_PDF"),
        ("fake.pdf", b"hello, not a pdf", "CONTENT_MISMATCH"),
        ("empty.pdf", b"", "EMPTY"),
        ("../evil.pdf", make_pdf(), "PATH_TRICK"),
    ],
)
def test_a_non_pdf_or_unsafe_file_is_rejected(
    client: TestClient, filename: str, data: bytes, reason: str
) -> None:
    deal_id = create_deal(client)
    response = upload(client, deal_id, data, filename=filename)
    assert response.status_code == 400 and error_code(response) == "FILE_REJECTED"
    assert response.json()["result"]["details"]["reason"] == reason


def test_a_pdf_with_javascript_is_rejected(client: TestClient) -> None:
    deal_id = create_deal(client)
    response = upload(client, deal_id, make_pdf() + b"\n% /JavaScript (app.alert(1))\n")
    assert response.status_code == 400
    assert response.json()["result"]["details"]["reason"] == "ACTIVE_CONTENT"


def test_a_duplicate_upload_returns_the_first_record(app: FastAPI, client: TestClient) -> None:
    deal_id = create_deal(client)
    data = make_pdf()
    first = upload(client, deal_id, data)
    again = upload(client, deal_id, data)
    assert (first.status_code, again.status_code) == (201, 200)
    assert again.json()["result"]["doc_id"] == first.json()["result"]["doc_id"]
    assert again.json()["result"]["duplicate"] is True
    assert again.json()["exceptions"][0]["code"] == "DUPLICATE"
    items = client.get(f"/api/v1/deals/{deal_id}/documents", headers=headers("u-maker"))
    assert len(items.json()["result"]["items"]) == 1
    assert _actions(app, deal_id)[-2:] == [
        "document.upload",
        "document.upload_duplicate",
    ]


def test_an_unknown_doc_type_or_level_is_a_validation_error(client: TestClient) -> None:
    deal_id = create_deal(client)
    assert upload(client, deal_id, make_pdf(), doc_type="NOPE").status_code == 422
    assert upload(client, deal_id, make_pdf(), confidentiality="SECRET").status_code == 422


def test_a_role_cannot_store_above_the_level_it_may_view(client: TestClient) -> None:
    deal_id = create_deal(client, "u-maker")
    response = upload(client, deal_id, make_pdf(), confidentiality="CONFIDENTIAL")
    assert response.status_code == 403 and error_code(response) == "ROLE_FORBIDDEN"


def test_confidential_documents_are_hidden_from_lower_roles(client: TestClient) -> None:
    deal_id = create_deal(client, "u-dual")
    doc = upload(client, deal_id, make_pdf(), user="u-dual", confidentiality="CONFIDENTIAL")
    doc_id = doc.json()["result"]["doc_id"]
    reviewer = headers("u-reviewer")  # sees every deal, but not the CONFIDENTIAL level
    assert client.get(f"/api/v1/documents/{doc_id}", headers=reviewer).status_code == 403
    listed = client.get(f"/api/v1/deals/{deal_id}/documents", headers=reviewer)
    assert listed.json()["result"]["items"] == []
    assert (
        client.get(f"/api/v1/documents/{doc_id}", headers=headers("u-auditor")).status_code == 200
    )


def test_document_routes_hide_other_deals_and_the_ai(client: TestClient) -> None:
    deal_id = create_deal(client, "u-dual")
    doc_id = upload(client, deal_id, make_pdf(), user="u-dual").json()["result"]["doc_id"]
    assert client.get(f"/api/v1/documents/{doc_id}", headers=headers("u-maker")).status_code == 404
    ai = client.get(f"/api/v1/documents/{doc_id}", headers=headers("u-ai"))
    assert ai.status_code == 403 and error_code(ai) == "AI_ACTOR_FORBIDDEN"
    assert client.get(f"/api/v1/documents/{doc_id}").status_code == 403
    assert client.get("/api/v1/documents/bad id!", headers=headers("u-auditor")).status_code == 422


# ---- extraction --------------------------------------------------------------------------------


def _stub_result() -> PipelineResult:
    box = Box(x0=10.0, top=20.0, x1=300.0, bottom=31.0)
    common: dict[str, Any] = {
        "period_end": None,
        "scope": None,
        "unit_scale": None,
        "confidence": Decimal("0"),
    }
    return PipelineResult(
        pdf_pages=2,
        routing={"DIGITAL": 2},
        statement_pages=(1,),
        unmapped_rows=0,
        crashes=(),
        seconds={"read_text": 0.1},
        candidates=(
            ExtractedCandidate(
                field_key="fin.revenue_from_operations", kind="financial", status="FOUND",
                value_decimal=Decimal("360.08"), value_text=None, period_key="STUB:2026-06-30",
                page_index0=1, box=box, excerpt="360.08",
                **{**common, "period_end": dt.date(2026, 6, 30), "unit_scale": 1000000},
            ),
            ExtractedCandidate(
                field_key="issue.price_floor", kind="fact", status="NOT_DISCLOSED",
                value_decimal=None, value_text=None, period_key="STATIC", page_index0=0,
                box=None, excerpt="Price Band of ₹ [●] to ₹ [●]", **common,
            ),
        ),
    )  # fmt: skip


@pytest.fixture
def stub_pipeline(monkeypatch: pytest.MonkeyPatch) -> list[int]:
    calls: list[int] = []

    def fake(_path, **_options):  # type: ignore[no-untyped-def]
        calls.append(1)
        return _stub_result()

    monkeypatch.setattr(job_module, "run_pipeline", fake)
    return calls


def _doc(client: TestClient, user: str = "u-maker") -> tuple[str, str]:
    deal_id = create_deal(client, user)
    doc = upload(client, deal_id, make_pdf(), user=user, confidentiality="PUBLIC")
    return deal_id, str(doc.json()["result"]["doc_id"])


def test_start_extraction_runs_the_job_and_stores_candidates_with_evidence(
    app: FastAPI, client: TestClient, stub_pipeline: list[int]
) -> None:
    deal_id, doc_id = _doc(client)
    started = client.post(f"/api/v1/documents/{doc_id}/extract", headers=headers("u-maker"))
    assert started.status_code == 202, started.text
    status = client.get(f"/api/v1/documents/{doc_id}/extraction", headers=headers("u-maker"))
    body = status.json()["result"]
    assert body["status"] == "DONE" and body["summary"]["candidates"] == 2
    assert body["summary"]["not_disclosed"] == 1 and body["summary"]["crashes"] == []
    got = client.get(f"/api/v1/deals/{deal_id}/candidates", headers=headers("u-maker")).json()
    items = {i["field_key"]: i for i in got["result"]["items"]}
    fin = items["fin.revenue_from_operations"]
    assert fin["value"] == "360.08" and fin["pdf_page_index"] == 2 and fin["page_index0"] == 1
    assert fin["bbox"] == {"x0": 10.0, "top": 20.0, "x1": 300.0, "bottom": 31.0}
    assert fin["period_end"] == "2026-06-30" and fin["status"] == "PENDING"
    blank = items["issue.price_floor"]
    assert blank["status"] == "NOT_DISCLOSED" and blank["value"] is None
    assert got["result"]["total"] == 2 and len(got["evidence"]) == 2
    assert _actions(app, deal_id) == [
        "deal.create", "document.upload", "extract.start", "extract.completed",
    ]  # fmt: skip
    with app.state.session_factory() as session:
        assert verify_chain(session, deal_id)["valid"] is True


def test_extraction_is_stored_once_per_document(
    client: TestClient, stub_pipeline: list[int]
) -> None:
    deal_id, doc_id = _doc(client)
    for _ in range(2):
        assert (
            client.post(
                f"/api/v1/documents/{doc_id}/extract", headers=headers("u-maker")
            ).status_code
            == 202
        )
    total = client.get(f"/api/v1/deals/{deal_id}/candidates", headers=headers("u-maker")).json()
    assert total["result"]["total"] == 2 and stub_pipeline == [1]


def test_a_repeat_start_while_a_job_is_pending_returns_that_job(
    app: FastAPI, client: TestClient, stub_pipeline: list[int]
) -> None:
    app.state.extract_autorun = False
    _, doc_id = _doc(client)
    first = client.post(f"/api/v1/documents/{doc_id}/extract", headers=headers("u-maker"))
    again = client.post(f"/api/v1/documents/{doc_id}/extract", headers=headers("u-maker"))
    assert (first.status_code, again.status_code) == (202, 200)
    assert first.json()["result"]["job_id"] == again.json()["result"]["job_id"]
    assert stub_pipeline == []


def test_extract_roles_ai_wrong_deal_and_confidentiality(
    client: TestClient, stub_pipeline: list[int]
) -> None:
    deal_id = create_deal(client, "u-dual")
    doc_id = upload(
        client, deal_id, make_pdf(), user="u-dual", confidentiality="CONFIDENTIAL"
    ).json()["result"]["doc_id"]
    url = f"/api/v1/documents/{doc_id}/extract"
    assert client.post(url).status_code == 403
    read_only = client.post(url, headers=headers("u-reviewer"))
    assert read_only.status_code == 403 and error_code(read_only) == "ROLE_FORBIDDEN"
    ai = client.post(url, headers=headers("u-ai"))
    assert ai.status_code == 403 and error_code(ai) == "AI_ACTOR_FORBIDDEN"
    assert client.post(url, headers=headers("u-maker")).status_code == 404
    assert stub_pipeline == []
    assert (
        client.get(f"/api/v1/documents/{doc_id}/extraction", headers=headers("u-dual")).status_code
        == 404
    )


def test_candidates_hide_confidential_documents_and_validate_filters(
    client: TestClient, stub_pipeline: list[int]
) -> None:
    deal_id = create_deal(client, "u-dual")
    doc_id = upload(
        client, deal_id, make_pdf(), user="u-dual", confidentiality="CONFIDENTIAL"
    ).json()["result"]["doc_id"]
    assert (
        client.post(f"/api/v1/documents/{doc_id}/extract", headers=headers("u-dual")).status_code
        == 202
    )
    base = f"/api/v1/deals/{deal_id}/candidates"
    assert client.get(base, headers=headers("u-reviewer")).json()["result"]["total"] == 0
    assert client.get(base, headers=headers("u-auditor")).json()["result"]["total"] == 2
    assert client.get(base, headers=headers("u-maker")).status_code == 404
    assert client.get(base, headers=headers("u-ai")).status_code == 403
    for query in (
        "limit=501",
        "limit=0",
        "field_prefix=Bad Prefix!",
        "status=WRONG",
        "document_id=x y",
    ):
        assert client.get(f"{base}?{query}", headers=headers("u-auditor")).status_code == 422
    only = client.get(f"{base}?field_prefix=fin.&status=PENDING", headers=headers("u-auditor"))
    assert [i["field_key"] for i in only.json()["result"]["items"]] == [
        "fin.revenue_from_operations"
    ]


def test_a_failing_job_reports_only_the_error_class(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    def boom(_path, **_options):  # type: ignore[no-untyped-def]
        raise OSError("C:\\secret\\path\\file.pdf cannot be read")

    monkeypatch.setattr(job_module, "run_pipeline", boom)
    _, doc_id = _doc(client)
    client.post(f"/api/v1/documents/{doc_id}/extract", headers=headers("u-maker"))
    body = client.get(f"/api/v1/documents/{doc_id}/extraction", headers=headers("u-maker")).json()
    assert "secret" not in str(body) and "OSError" in str(body["result"]["error_message"])


# ---- bonus: document status and checksum re-verify ---------------------------------------------


def _blob(app: FastAPI, doc_id: str):  # type: ignore[no-untyped-def]
    from app.vault.service import blob_root
    from app.vault.store import BlobStore

    with app.state.session_factory() as session:
        from app.models.documents import Document

        sha = session.get(Document, doc_id).sha256
    return BlobStore(blob_root()).path_for(sha)


def test_status_reports_pages_ocr_extraction_and_blob(
    client: TestClient, stub_pipeline: list[int]
) -> None:
    deal_id, doc_id = _doc(client)
    before = client.get(f"/api/v1/documents/{doc_id}/status", headers=headers("u-maker")).json()
    assert before["result"]["extraction"] is None and before["result"]["blob_present"] is True
    assert before["result"]["page_count"] == 2 and before["result"]["candidates"] == 0
    client.post(f"/api/v1/documents/{doc_id}/extract", headers=headers("u-maker"))
    after = client.get(f"/api/v1/documents/{doc_id}/status", headers=headers("u-maker")).json()
    assert after["result"]["extraction"]["status"] == "DONE"
    assert after["result"]["candidates"] == 2 and after["result"]["last_verified"] is None


def test_verify_reports_an_intact_file_and_logs_it(app: FastAPI, client: TestClient) -> None:
    deal_id, doc_id = _doc(client)
    response = client.post(f"/api/v1/documents/{doc_id}/verify", headers=headers("u-checker"))
    assert response.status_code == 200
    assert response.json()["result"]["verified"] is True and response.json()["exceptions"] == []
    status = client.get(f"/api/v1/documents/{doc_id}/status", headers=headers("u-maker")).json()
    assert status["result"]["last_verified"]["event"] == "checksum_verified"
    assert _actions(app, deal_id)[-1] == "document.verify"


def test_verify_reports_a_changed_file_as_failed(app: FastAPI, client: TestClient) -> None:
    deal_id, doc_id = _doc(client)
    blob = _blob(app, doc_id)
    blob.chmod(0o666)
    blob.write_bytes(blob.read_bytes() + b"changed")
    response = client.post(f"/api/v1/documents/{doc_id}/verify", headers=headers("u-maker"))
    body = response.json()
    assert response.status_code == 200 and body["result"]["verified"] is False
    assert body["exceptions"][0]["code"] == "CHECKSUM_MISMATCH"
    status = client.get(f"/api/v1/documents/{doc_id}/status", headers=headers("u-maker")).json()
    assert status["result"]["last_verified"]["event"] == "checksum_failed"


def test_status_and_verify_respect_roles_deals_and_levels(client: TestClient) -> None:
    deal_id = create_deal(client, "u-dual")
    doc_id = upload(
        client, deal_id, make_pdf(), user="u-dual", confidentiality="CONFIDENTIAL"
    ).json()["result"]["doc_id"]
    for url, call in (
        (f"/api/v1/documents/{doc_id}/status", client.get),
        (f"/api/v1/documents/{doc_id}/verify", client.post),
    ):
        assert call(url).status_code == 403
        ai = call(url, headers=headers("u-ai"))
        assert ai.status_code == 403 and error_code(ai) == "AI_ACTOR_FORBIDDEN"
        assert call(url, headers=headers("u-maker")).status_code == 404  # another maker's deal
        assert call(url, headers=headers("u-reviewer")).status_code == 403  # above the level
        assert call(url, headers=headers("u-auditor")).status_code == 200
