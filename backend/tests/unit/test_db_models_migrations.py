"""Unit and migration tests for P1.3 DB schema, NUMERIC money, and write-once rules."""

from __future__ import annotations

import os
from decimal import Decimal
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import inspect, text
from sqlalchemy.exc import DBAPIError, IntegrityError, OperationalError

ROOT = Path(__file__).resolve().parents[3]


def _alembic_cfg(db_url: str) -> Config:
    cfg = Config(str(ROOT / "backend" / "alembic.ini"))
    cfg.set_main_option("script_location", str(ROOT / "backend" / "migrations"))
    cfg.set_main_option("sqlalchemy.url", db_url)
    return cfg


@pytest.mark.unit
def test_migrations_up_down_up(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """P1.3: alembic upgrade head -> downgrade base -> upgrade head succeeds cleanly."""
    db_url = f"sqlite:///{tmp_path / 'mig.db'}"
    monkeypatch.setenv("DATABASE_URL", db_url)
    cfg = _alembic_cfg(db_url)

    command.upgrade(cfg, "head")

    from app.db import create_engine_for_url

    engine = create_engine_for_url(db_url)
    tables = set(inspect(engine).get_table_names())
    expected = {
        "deals",
        "documents",
        "snapshots",
        "pages",
        "blocks",
        "tables",
        "cells",
        "sections",
        "field_defs",
        "field_candidates",
        "accepted_values",
        "conflicts",
        "conflict_members",
        "conflict_decisions",
        "graph_edges",
        "formula_defs",
        "metric_runs",
        "metric_inputs",
        "policy_packs",
        "policy_rules",
        "compliance_runs",
        "compliance_results",
        "exposure_snapshots",
        "exceptions",
        "note_sections",
        "note_claims",
        "output_builds",
        "reviews",
        "audit_events",
        "users",
        "llm_calls",
        "provider_health",
        "failover_events",
        "verified_cache",
        "exemplars",
        "ml_models",
        "config_entries",
        "config_history",
        "usage_events",
        "outbox_events",
        "job_executions",
        "idempotency_records",
        "secrets",
    }
    assert expected.issubset(tables)

    command.downgrade(cfg, "base")
    tables_after_down = set(inspect(engine).get_table_names()) - {"alembic_version"}
    assert tables_after_down == set()

    command.upgrade(cfg, "head")
    tables_after_reup = set(inspect(engine).get_table_names())
    assert expected.issubset(tables_after_reup)


@pytest.mark.unit
def test_numeric_decimal_precision(tmp_path: Path) -> None:
    """P1.3 / BR-04: Money and percentages round-trip as exact Decimal via NUMERIC."""
    from app.db import create_session_factory, init_db
    from app.models.base import new_uuid, utc_now
    from app.models.deals import Deal
    from app.models.fields import FieldCandidate

    sf = create_session_factory(f"sqlite:///{tmp_path / 'dec.db'}")
    init_db(sf)
    exact_money = Decimal("40097470000.1234567891")
    exact_conf = Decimal("0.9876543210")

    with sf() as session:
        deal = Deal(
            id=new_uuid(),
            name="Tonbo Imaging",
            issuer="Tonbo Imaging India Limited",
            board="MAINBOARD",
            state="CREATED",
            created_by="u-maker",
            created_at=utc_now(),
        )
        session.add(deal)
        session.flush()
        cand = FieldCandidate(
            id=new_uuid(),
            deal_id=deal.id,
            field_key="offer.market_cap",
            value_decimal=exact_money,
            unit_canonical="INR",
            reader="A",
            confidence=exact_conf,
            validation_status="PENDING",
            created_at=utc_now(),
        )
        session.add(cand)
        session.commit()
        cid = cand.id

    with sf() as session:
        loaded = session.get(FieldCandidate, cid)
        assert loaded is not None
        assert isinstance(loaded.value_decimal, Decimal)
        assert loaded.value_decimal == exact_money
        assert loaded.confidence == exact_conf


@pytest.mark.unit
def test_write_once_tables_reject_update_and_delete(tmp_path: Path) -> None:
    """P1.3 / Annex F: UPDATE and DELETE fail on write-once tables at both ORM and SQL level."""
    from app.db import WRITE_ONCE_TABLES, create_session_factory, init_db
    from app.errors import AppError
    from app.models.base import new_uuid, utc_now
    from app.models.deals import Deal
    from app.models.review import AuditEvent

    sf = create_session_factory(f"sqlite:///{tmp_path / 'wo.db'}")
    init_db(sf)

    with sf() as session:
        deal = Deal(
            id=new_uuid(),
            name="Tonbo",
            issuer="Tonbo Ltd",
            board="MAINBOARD",
            state="CREATED",
            created_by="u-maker",
            created_at=utc_now(),
        )
        session.add(deal)
        session.flush()
        ev = AuditEvent(
            id=new_uuid(),
            deal_id=deal.id,
            seq=1,
            actor_id="u-maker",
            actor_kind="USER",
            action="DEAL_CREATED",
            ref_type="deal",
            ref_id=deal.id,
            reason="init",
            created_at=utc_now(),
            prev_hash="0" * 64,
            hash="1" * 64,
        )
        session.add(ev)
        session.commit()
        eid = ev.id

    # ORM update blocked
    with sf() as session:
        row = session.get(AuditEvent, eid)
        assert row is not None
        row.action = "TAMPERED"
        with pytest.raises(AppError):
            session.commit()
        session.rollback()

    # ORM delete blocked
    with sf() as session:
        row = session.get(AuditEvent, eid)
        assert row is not None
        session.delete(row)
        with pytest.raises(AppError):
            session.commit()
        session.rollback()

    # Raw SQL UPDATE and DELETE blocked by SQLite trigger
    with sf() as session:
        with pytest.raises((OperationalError, IntegrityError)):
            session.execute(text("UPDATE audit_events SET action = 'HACK'"))
            session.commit()
        session.rollback()

        with pytest.raises((OperationalError, IntegrityError)):
            session.execute(text("DELETE FROM audit_events"))
            session.commit()
        session.rollback()

        # Verify triggers exist for all 13 write-once tables
        trig_names = {
            r[0]
            for r in session.execute(
                text("SELECT name FROM sqlite_master WHERE type='trigger'")
            ).fetchall()
        }
        for tbl in WRITE_ONCE_TABLES:
            assert f"trg_{tbl}_no_update" in trig_names
            assert f"trg_{tbl}_no_delete" in trig_names


@pytest.mark.unit
def test_postgresql_write_once_triggers() -> None:
    """P1.3 / Annex F: Verify PostgreSQL write-once triggers block UPDATE and DELETE."""
    pg_url = os.getenv("TEST_POSTGRES_URL")
    if not pg_url:
        env_url = os.getenv("DATABASE_URL", "")
        if env_url.startswith("postgresql"):
            pg_url = env_url
    if not pg_url:
        pytest.skip("PostgreSQL not available (set TEST_POSTGRES_URL for PG trigger test)")

    from app.db import WRITE_ONCE_TABLES, create_session_factory, init_db
    from app.errors import AppError
    from app.models.base import new_uuid, utc_now
    from app.models.deals import Deal
    from app.models.review import AuditEvent

    try:
        sf = create_session_factory(pg_url)
        with sf() as probe:
            probe.execute(text("SELECT 1"))
        init_db(sf)
    except Exception as exc:  # noqa: BLE001
        pytest.skip(f"PostgreSQL unavailable or driver missing: {exc}")

    with sf() as session:
        deal = Deal(
            id=new_uuid(),
            name="Tonbo PG Test",
            issuer="Tonbo Ltd",
            board="MAINBOARD",
            state="CREATED",
            created_by="u-maker",
            created_at=utc_now(),
        )
        session.add(deal)
        session.flush()
        ev = AuditEvent(
            id=new_uuid(),
            deal_id=deal.id,
            seq=1,
            actor_id="u-maker",
            actor_kind="USER",
            action="DEAL_CREATED",
            ref_type="deal",
            ref_id=deal.id,
            reason="pg trigger test",
            created_at=utc_now(),
            prev_hash="0" * 64,
            hash="1" * 64,
        )
        session.add(ev)
        session.commit()
        eid = ev.id

    with sf() as session:
        row = session.get(AuditEvent, eid)
        assert row is not None
        row.action = "TAMPERED"
        with pytest.raises(AppError):
            session.commit()
        session.rollback()

    with sf() as session:
        with pytest.raises(DBAPIError):
            session.execute(
                text("UPDATE audit_events SET action = 'HACK' WHERE id = :id"),
                {"id": eid},
            )
            session.commit()
        session.rollback()

        with pytest.raises(DBAPIError):
            session.execute(
                text("DELETE FROM audit_events WHERE id = :id"),
                {"id": eid},
            )
            session.commit()
        session.rollback()

        trig_names = {
            r[0]
            for r in session.execute(
                text("SELECT tgname FROM pg_trigger WHERE NOT tgisinternal")
            ).fetchall()
        }
        for tbl in WRITE_ONCE_TABLES:
            assert f"trg_{tbl}_write_once" in trig_names
