"""P2: End-to-end 12-step HTTP walkthrough test from login and PDF upload to outputs and replay."""

from __future__ import annotations

import datetime as dt
import io
import time
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
from app.models.base import utc_now
from app.models.conflicts import Conflict, ConflictMember
from app.models.fields import FieldCandidate
from app.models.policy import PolicyPack, PolicyRule
from app.reading.job import get_worker
from fastapi.testclient import TestClient
from reportlab.pdfgen import canvas
from tests.conftest import TEST_DEMO_PASSWORD, auth_headers_for, login_as

ROOT = Path(__file__).resolve().parents[3]
TONBO_RHP = ROOT / "samples" / "tonbo_imaging" / "Tonbo_RHP_2026-10_BSE.pdf"

MANDATORY_FACTS: tuple[tuple[str, str, str], ...] = (
    ("post_issue_shares", "1000", "SHARES"),
    ("price", "50", "INR_PER_SHARE"),
    ("pat", "25", "INR"),
    ("revenue", "500", "INR"),
    ("issue.fees", "5", "INR"),
    ("issue.expenses", "10", "INR"),
    ("issue.fresh_amount", "500", "INR"),
    ("issue.ofs_amount", "80", "INR"),
    ("issue.fresh_shares", "10", "SHARES"),
    ("issue.ofs_shares", "2", "SHARES"),
)


def _make_synthetic_rhp_pdf() -> bytes:
    buf = io.BytesIO()
    pdf = canvas.Canvas(buf)
    pdf.drawString(72, 750, "RED HERRING PROSPECTUS - SYNTHETIC IPO LTD")
    pdf.drawString(72, 720, "Consolidated Revenue from operations: INR 500")
    pdf.drawString(72, 700, "Profit after tax (PAT): INR 25")
    pdf.showPage()
    pdf.drawString(72, 750, "OFFER DETAILS - SYNTHETIC")
    pdf.drawString(72, 720, "Price Band: INR 50 per equity share; Post-issue shares: 1000")
    pdf.showPage()
    pdf.save()
    return buf.getvalue()


def _assert_envelope(resp_json: dict[str, Any], *, status: str = "OK") -> dict[str, Any]:
    assert set(resp_json.keys()) == {
        "status",
        "result",
        "evidence",
        "exceptions",
        "meta",
    }
    assert resp_json["status"] == status
    return dict(resp_json["result"])


def _next_ms(after: dt.datetime | None = None) -> dt.datetime:
    baseline = after if after is not None else utc_now()
    while utc_now() <= baseline:
        time.sleep(0.001)
    return utc_now()


@pytest.mark.e2e
def test_walkthrough_http_synthetic_end_to_end(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Walkthrough over HTTP: auth, deal, upload, extract, evidence, calc, outputs, replay."""
    monkeypatch.delenv("ALLOW_ACTING_USER_HEADER", raising=False)
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path / 'walkthrough.sqlite'}")
    monkeypatch.setenv("ARTIFACT_DIR", str(tmp_path / "artifacts"))
    from app.main import create_app

    app = create_app(init_on_create=True)
    app.state.extract_autorun = False

    maker_client = TestClient(app)
    checker_client = TestClient(app)
    approver_client = TestClient(app)

    # Step 1: Login enforcement — header-only returns 401, AI login refused, maker logs in
    assert (
        maker_client.get("/api/v1/deals", headers={"X-Acting-User": "u-maker"}).status_code == 401
    )
    assert login_as(maker_client, "u-ai", TEST_DEMO_PASSWORD).status_code == 403
    login_resp = login_as(maker_client, "u-maker", TEST_DEMO_PASSWORD)
    assert login_resp.status_code == 200
    _assert_envelope(login_resp.json())
    assert login_as(checker_client, "u-checker", TEST_DEMO_PASSWORD).status_code == 200
    assert login_as(approver_client, "u-approver", TEST_DEMO_PASSWORD).status_code == 200
    ai_hdr = auth_headers_for(app, "u-ai")

    # Step 2: Create deal (AI refused)
    deal_payload = {
        "name": "SYNTHETIC Walkthrough",
        "issuer": "SYNTHETIC Ltd",
        "board": "MAINBOARD",
    }
    assert maker_client.post("/api/v1/deals", json=deal_payload, headers=ai_hdr).status_code == 403
    deal_resp = maker_client.post("/api/v1/deals", json=deal_payload)
    assert deal_resp.status_code == 201, deal_resp.text
    deal_id = _assert_envelope(deal_resp.json())["deal_id"]

    # Step 3: Upload synthetic RHP PDF
    pdf_bytes = _make_synthetic_rhp_pdf()
    up_resp = maker_client.post(
        f"/api/v1/deals/{deal_id}/documents",
        files={"file": ("synthetic_rhp.pdf", pdf_bytes, "application/pdf")},
        data={
            "doc_type": "RHP",
            "confidentiality": "PUBLIC",
            "licence_note": "Synthetic test",
        },
    )
    assert up_resp.status_code == 201, up_resp.text
    doc_id = _assert_envelope(up_resp.json())["doc_id"]

    # Step 4: Run extraction job and verify completion
    ext_start = maker_client.post(f"/api/v1/documents/{doc_id}/extract")
    assert ext_start.status_code == 202, ext_start.text
    get_worker(app).run_once()
    ext_done = maker_client.get(f"/api/v1/documents/{doc_id}/extraction")
    assert ext_done.status_code == 200
    assert _assert_envelope(ext_done.json())["status"] == "DONE"

    # Seed cited candidates tied to the uploaded document for the 10 mandatory fields + 1 conflict
    cand_ids: dict[str, str] = {}
    with app.state.session_factory() as db:
        for field_key, val, unit in MANDATORY_FACTS:
            cid = f"walk-{field_key}"
            db.add(
                FieldCandidate(
                    id=cid,
                    deal_id=deal_id,
                    source_document_id=doc_id,
                    field_key=field_key,
                    period_key="FY25",
                    value_decimal=Decimal(val),
                    unit_canonical=unit,
                    pdf_page_index=1,
                    printed_page_label="1",
                    display_value=f"SYNTHETIC {field_key}={val}",
                    reader="RULE",
                    validation_status="PENDING",
                )
            )
            cand_ids[field_key] = cid
        other_fee_cid = "walk-issue.fees.alt"
        db.add(
            FieldCandidate(
                id=other_fee_cid,
                deal_id=deal_id,
                source_document_id=doc_id,
                field_key="issue.fees",
                period_key="FY25",
                value_decimal=Decimal("6"),
                unit_canonical="INR",
                pdf_page_index=2,
                printed_page_label="2",
                display_value="SYNTHETIC issue.fees=6",
                reader="B",
                validation_status="CONFLICT",
            )
        )
        db.add(
            FieldCandidate(
                id="walk-na-cand",
                deal_id=deal_id,
                source_document_id=doc_id,
                field_key="anchor.lock_in_note",
                period_key="STATIC",
                value_text="Not available",
                pdf_page_index=2,
                printed_page_label="2",
                display_value="SYNTHETIC anchor.lock_in_note",
                reader="RULE",
                validation_status="PENDING",
            )
        )
        db.flush()
        db.add(
            Conflict(
                id="walk-conflict-1",
                deal_id=deal_id,
                field_key="issue.fees",
                kind="VALUE",
                status="OPEN",
            )
        )
        db.flush()
        db.add_all(
            [
                ConflictMember(
                    conflict_id="walk-conflict-1",
                    candidate_id=cand_ids["issue.fees"],
                    ladder_rank=1,
                ),
                ConflictMember(
                    conflict_id="walk-conflict-1",
                    candidate_id=other_fee_cid,
                    ladder_rank=2,
                ),
            ]
        )
        db.add(
            PolicyPack(
                id="walk-pack-1",
                name="SYNTHETIC_WALK",
                board="MAINBOARD",
                status="APPROVED",
                sha256="b" * 64,
                created_by="u-policy",
                approved_by="u-admin",
            )
        )
        db.flush()
        db.add(
            PolicyRule(
                id="walk-rule-1",
                pack_id="walk-pack-1",
                rule_key="SYNTHETIC.PAT_POSITIVE",
                input_ref="pat",
                operator="GT",
                threshold=Decimal("0"),
            )
        )
        db.commit()

    # Step 5: Read candidate list and verify citations
    cand_list = maker_client.get(f"/api/v1/deals/{deal_id}/candidates?limit=100")
    assert cand_list.status_code == 200
    items = _assert_envelope(cand_list.json())["items"]
    assert len(items) >= 10
    assert all(item["pdf_page_index"] is not None for item in items)

    # Step 6: Accept 10 fields via evidence routes, plus one correct and one not-available
    for field_key, _, _ in MANDATORY_FACTS:
        acc = maker_client.post(
            f"/api/v1/deals/{deal_id}/evidence/fields/{field_key}/accept",
            json={"candidate_id": cand_ids[field_key], "period_key": "FY25"},
        )
        assert acc.status_code == 200, acc.text

    corr = maker_client.post(
        f"/api/v1/deals/{deal_id}/evidence/fields/pat/correct",
        json={
            "value": "25",
            "unit": "INR",
            "period_key": "FY25",
            "reason": "Confirmed PAT figure from synthetic statement",
        },
    )
    assert corr.status_code == 200, corr.text

    na = maker_client.post(
        f"/api/v1/deals/{deal_id}/evidence/fields/anchor.lock_in_note/not-available",
        json={
            "period_key": "STATIC",
            "reason": "Not disclosed in synthetic offer document",
        },
    )
    assert na.status_code == 200, na.text

    # Step 7: Run calculations and verify Decimal metrics
    calc = maker_client.post(
        f"/api/v1/deals/{deal_id}/calculations/run",
        json={"price_basis": "cap", "formulas": ["FM-04", "FM-16"]},
    )
    assert calc.status_code == 200, calc.text
    calc_rows = {
        r["formula_id"]: (r["status"], Decimal(r["value"]))
        for r in _assert_envelope(calc.json())["results"]
    }
    assert calc_rows == {
        "FM-04": ("OK", Decimal("5")),
        "FM-16": ("OK", Decimal("50000")),
    }

    # Step 8: Run policy check
    packs_resp = maker_client.get("/api/v1/policy-packs")
    assert packs_resp.status_code == 200
    comp = maker_client.post(
        f"/api/v1/deals/{deal_id}/compliance/run",
        json={"policy_pack_id": "walk-pack-1"},
    )
    assert comp.status_code == 200, comp.text
    verdicts = {r["rule_key"]: r["verdict"] for r in _assert_envelope(comp.json())["results"]}
    assert verdicts["SYNTHETIC.PAT_POSITIVE"] == "PASS"

    # Step 9: List conflict and resolve as checker (AI refused)
    conf_list = maker_client.get(f"/api/v1/deals/{deal_id}/conflicts")
    assert conf_list.status_code == 200
    conflicts = _assert_envelope(conf_list.json())["items"]
    assert len(conflicts) == 1 and conflicts[0]["status"] == "OPEN"

    decision_body = {
        "chosen_candidate_id": cand_ids["issue.fees"],
        "reason": "Primary fee schedule matches consolidated table",
    }
    assert (
        maker_client.post(
            "/api/v1/conflicts/walk-conflict-1/decision",
            json=decision_body,
            headers=ai_hdr,
        ).status_code
        == 403
    )
    decided = checker_client.post("/api/v1/conflicts/walk-conflict-1/decision", json=decision_body)
    assert decided.status_code == 200, decided.text

    # Step 10: Check readiness (gates still open for MAKER_CHECKER)
    rdy = maker_client.get(f"/api/v1/deals/{deal_id}/readiness")
    assert rdy.status_code == 200
    rdy_res = _assert_envelope(rdy.json())
    assert rdy_res["can_export_final"] is False
    assert "MAKER_CHECKER" in rdy_res["open_gates"]

    # Step 11: Build all four outputs; final download locked while gate is open
    out = maker_client.post(
        f"/api/v1/deals/{deal_id}/outputs/all",
        json={
            "mandatory_fields": [k for k, _, _ in MANDATORY_FACTS],
            "price_basis": "cap",
        },
    )
    assert out.status_code == 200, out.text
    builds = _assert_envelope(out.json())["builds"]
    assert {"excel", "note_docx", "exceptions", "audit"} <= set(builds)

    # The latest draft of each kind can be read back later (page reload, another browser).
    listed = maker_client.get(f"/api/v1/deals/{deal_id}/outputs")
    assert listed.status_code == 200, listed.text
    latest = _assert_envelope(listed.json())["builds"]
    assert {k: v["output_id"] for k, v in latest.items()} == {
        k: v["output_id"] for k, v in builds.items()
    }
    assert all("path" not in v for v in latest.values())

    excel_id = builds["excel"]["output_id"]
    draft_dl = maker_client.get(f"/api/v1/outputs/{excel_id}/download?final=false")
    assert draft_dl.status_code == 200 and len(draft_dl.content) > 0
    final_locked = maker_client.get(f"/api/v1/outputs/{excel_id}/download?final=true")
    assert final_locked.status_code == 409
    assert final_locked.json()["exceptions"][0]["code"] == "GATE_OPEN"

    # Step 12: Workflow transitions + review signoffs (maker != checker, approver -> IC_READY)
    maker_client.post(
        f"/api/v1/deals/{deal_id}/reviews",
        json={"role": "MAKER", "decision": "APPROVED", "comment": "Maker verified"},
    )
    checker_client.post(
        f"/api/v1/deals/{deal_id}/reviews",
        json={"role": "CHECKER", "decision": "APPROVED", "comment": "Checker verified"},
    )
    sub = maker_client.post(
        f"/api/v1/deals/{deal_id}/transition",
        json={"action": "submit_maker", "comment": "Maker submit"},
    )
    assert sub.status_code == 200, sub.text
    cutoff_after_maker = _next_ms()
    _next_ms(cutoff_after_maker)

    self_chk = maker_client.post(
        f"/api/v1/deals/{deal_id}/transition",
        json={"action": "sign_checker", "comment": "Maker cannot sign checker"},
    )
    assert self_chk.status_code == 403
    assert self_chk.json()["exceptions"][0]["code"] == "ROLE_FORBIDDEN"

    # Dual-role user (MAKER + CHECKER) cannot self-approve their own review sign-off
    dual_client = TestClient(app)
    assert login_as(dual_client, "u-dual", TEST_DEMO_PASSWORD).status_code == 200
    dual_deal = dual_client.post(
        "/api/v1/deals",
        json={
            "name": "SYNTHETIC Self Check",
            "issuer": "SYNTHETIC Ltd",
            "board": "MAINBOARD",
        },
    ).json()["result"]["deal_id"]
    assert (
        dual_client.post(
            f"/api/v1/deals/{dual_deal}/reviews",
            json={"role": "MAKER", "decision": "APPROVED", "comment": "Dual maker"},
        ).status_code
        == 200
    )
    dual_self = dual_client.post(
        f"/api/v1/deals/{dual_deal}/reviews",
        json={
            "role": "CHECKER",
            "decision": "APPROVED",
            "comment": "Self approval attempt",
        },
    )
    assert dual_self.status_code == 403
    assert dual_self.json()["exceptions"][0]["code"] == "SELF_APPROVAL"

    chk = checker_client.post(
        f"/api/v1/deals/{deal_id}/transition",
        json={"action": "sign_checker", "comment": "Checker approved"},
    )
    assert chk.status_code == 200, chk.text

    app_resp = approver_client.post(
        f"/api/v1/deals/{deal_id}/transition",
        json={"action": "approve", "comment": "IC approved"},
    )
    assert app_resp.status_code == 200, app_resp.text
    assert _assert_envelope(app_resp.json())["to"] == "IC_READY"

    # All gates closed -> final output download unlocked
    rdy_closed = maker_client.get(f"/api/v1/deals/{deal_id}/readiness")
    assert _assert_envelope(rdy_closed.json())["can_export_final"] is True
    final_ok = maker_client.get(f"/api/v1/outputs/{excel_id}/download?final=true")
    assert final_ok.status_code == 200 and len(final_ok.content) > 0

    # Step 13: Verify audit chain
    verify = maker_client.get(f"/api/v1/deals/{deal_id}/audit/verify")
    assert verify.status_code == 200
    verify_res = _assert_envelope(verify.json())
    assert verify_res["valid"] is True
    assert verify_res["count"] >= 5

    # Step 14: Replay as of earlier event returns MAKER_APPROVED (v1.0)
    replay = maker_client.post(
        f"/api/v1/deals/{deal_id}/replay",
        params={"as_of": cutoff_after_maker.isoformat()},
    )
    assert replay.status_code == 200, replay.text
    replay_res = _assert_envelope(replay.json())
    assert replay_res["state"] == "MAKER_APPROVED"
    assert replay_res["version"] == "v1.0"


@pytest.mark.e2e
@pytest.mark.slow
@pytest.mark.skipif(
    not TONBO_RHP.is_file(),
    reason="Tonbo RHP sample not present; run python tools/fetch_samples.py",
)
def test_walkthrough_http_on_tonbo_pdf(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Upload the real Tonbo RHP over HTTP with cookie auth and verify candidate citations."""
    monkeypatch.delenv("ALLOW_ACTING_USER_HEADER", raising=False)
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path / 'tonbo_http.sqlite'}")
    monkeypatch.setenv("ARTIFACT_DIR", str(tmp_path / "artifacts"))
    from app.main import create_app

    app = create_app(init_on_create=True)
    app.state.extract_autorun = False
    client = TestClient(app)
    assert login_as(client, "u-maker", TEST_DEMO_PASSWORD).status_code == 200

    deal_id = client.post(
        "/api/v1/deals",
        json={"name": "Tonbo HTTP", "issuer": "Tonbo Imaging", "board": "MAINBOARD"},
    ).json()["result"]["deal_id"]
    up = client.post(
        f"/api/v1/deals/{deal_id}/documents",
        files={"file": (TONBO_RHP.name, TONBO_RHP.read_bytes(), "application/pdf")},
        data={"confidentiality": "PUBLIC"},
    )
    assert up.status_code == 201
    doc_id = up.json()["result"]["doc_id"]
    assert client.post(f"/api/v1/documents/{doc_id}/extract").status_code == 202
    get_worker(app).run_once()
    status = client.get(f"/api/v1/documents/{doc_id}/extraction").json()["result"]
    assert status["status"] == "DONE"
    cands = client.get(f"/api/v1/deals/{deal_id}/candidates?limit=50").json()["result"]["items"]
    assert len(cands) > 0
    assert all(c["pdf_page_index"] is not None for c in cands)
