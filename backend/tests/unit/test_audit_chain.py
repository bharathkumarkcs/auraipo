"""Unit and contract tests for P1.4 hash-chained audit events (T-REV, Annex D.15)."""

from __future__ import annotations

import datetime as dt
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text


@pytest.mark.unit
def test_t_rev_canonical_json_formatting() -> None:
    """T-REV / D.15: canonical_json uses UTF-8, sorted keys, no whitespace, Decimals, UTC ms."""
    from app.review.audit_chain import canonical_json

    payload = {
        "z": Decimal("50.8800"),
        "d": dt.date(2026, 10, 14),
        "a": dt.datetime(2026, 10, 14, 12, 30, 5, 123456, tzinfo=dt.UTC),
        "b": [1, {"d": "x", "c": "y"}],
    }
    encoded = canonical_json(payload)
    assert encoded == (
        '{"a":"2026-10-14T12:30:05.123Z","b":[1,{"c":"y","d":"x"}],'
        '"d":"2026-10-14","z":"50.8800"}'
    )


@pytest.mark.unit
def test_t_rev_audit_chain_valid_and_tamper_detection(tmp_path: Path) -> None:
    """T-REV: Valid chain passes verification; tampered event reports first broken seq."""
    from app.db import create_session_factory, init_db
    from app.review.audit_chain import append_audit_event, verify_chain

    sf = create_session_factory(f"sqlite:///{tmp_path / 'audit.db'}")
    init_db(sf)
    deal_id = "deal-tonbo-001"

    append_audit_event(
        sf,
        deal_id=deal_id,
        actor_id="u-maker",
        actor_kind="USER",
        action="DEAL_CREATED",
        ref_type="deal",
        ref_id=deal_id,
        after_json={"state": "CREATED"},
        reason="Initial creation",
    )
    append_audit_event(
        sf,
        deal_id=deal_id,
        actor_id="u-maker",
        actor_kind="USER",
        action="DOC_REGISTERED",
        ref_type="document",
        ref_id="doc-1",
        after_json={"sha256": "abc"},
        reason="Upload RHP",
    )
    append_audit_event(
        sf,
        deal_id=deal_id,
        actor_id="u-checker",
        actor_kind="USER",
        action="VALUE_ACCEPTED",
        ref_type="accepted_value",
        ref_id="av-1",
        after_json={"amount": Decimal("362.648")},
        reason="Verified against RHP page 93",
    )

    with sf() as session:
        ok = verify_chain(session, deal_id)
        assert ok["valid"] is True
        assert ok["count"] == 3
        assert ok["first_broken_seq"] is None

    # Simulate DB-level tamper by temporarily dropping trigger in test DB only
    with sf() as session:
        session.execute(text("DROP TRIGGER trg_audit_events_no_update"))
        session.execute(
            text("UPDATE audit_events SET reason = 'TAMPERED' WHERE deal_id = :d AND seq = 2"),
            {"d": deal_id},
        )
        session.commit()

    with sf() as session:
        broken = verify_chain(session, deal_id)
        assert broken["valid"] is False
        assert broken["first_broken_seq"] == 2

    # Also test prev_hash mismatch and seq gap detection
    with sf() as session:
        session.execute(
            text("UPDATE audit_events SET prev_hash = 'deadbeef' WHERE deal_id = :d AND seq = 1"),
            {"d": deal_id},
        )
        session.commit()
        broken_prev = verify_chain(session, deal_id)
        assert broken_prev["valid"] is False
        assert broken_prev["first_broken_seq"] == 1

        session.execute(text("DROP TRIGGER trg_audit_events_no_delete"))
        session.execute(
            text("DELETE FROM audit_events WHERE deal_id = :d AND seq = 1"),
            {"d": deal_id},
        )
        session.commit()
        broken_seq = verify_chain(session, deal_id)
        assert broken_seq["valid"] is False
        assert broken_seq["first_broken_seq"] == 1


@pytest.mark.unit
def test_t_rev_concurrent_audit_inserts_preserve_chain(tmp_path: Path) -> None:
    """T-REV: Concurrent inserts for the same deal serialize via per-deal lock."""
    from app.db import create_session_factory, init_db
    from app.review.audit_chain import append_audit_event, verify_chain

    sf = create_session_factory(f"sqlite:///{tmp_path / 'audit_conc.db'}")
    init_db(sf)
    deal_id = "deal-conc-001"

    def _write(i: int) -> int:
        ev = append_audit_event(
            sf,
            deal_id=deal_id,
            actor_id="u-maker",
            actor_kind="USER",
            action=f"STEP_{i}",
            ref_type="field",
            ref_id=f"f-{i}",
            reason=f"concurrent step {i}",
        )
        return ev.seq

    with ThreadPoolExecutor(max_workers=6) as pool:
        seqs = sorted(pool.map(_write, range(10)))

    assert seqs == list(range(1, 11))
    with sf() as session:
        res = verify_chain(session, deal_id)
        assert res["valid"] is True
        assert res["count"] == 10


@pytest.mark.contract
def test_t_rev_audit_api_list_and_verify(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """T-REV: GET /api/v1/deals/{deal_id}/audit and /verify return envelope with chain status."""
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path / 'audit_api.db'}")
    from app.main import create_app
    from app.review.audit_chain import append_audit_event

    app = create_app(init_on_create=True)
    append_audit_event(
        app.state.session_factory,
        deal_id="deal-api-1",
        actor_id="u-maker",
        actor_kind="USER",
        action="DEAL_CREATED",
        ref_type="deal",
        ref_id="deal-api-1",
        reason="API verify test",
    )

    client = TestClient(app)
    hdr = {"X-Acting-User": "u-auditor"}
    r_list = client.get("/api/v1/deals/deal-api-1/audit", headers=hdr)
    assert r_list.status_code == 200
    assert len(r_list.json()["result"]["items"]) == 1

    r_verify = client.get("/api/v1/deals/deal-api-1/audit/verify", headers=hdr)
    assert r_verify.status_code == 200
    assert r_verify.json()["result"]["valid"] is True
    assert r_verify.json()["result"]["count"] == 1
