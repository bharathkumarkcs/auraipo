"""Database engine, session management, and write-once enforcement (Spec Annex F)."""

from __future__ import annotations

from collections.abc import Generator
from pathlib import Path
from typing import Any
from urllib.parse import unquote

from fastapi import Request
from sqlalchemy import Connection, Engine, create_engine, event, text
from sqlalchemy.orm import Session, sessionmaker

import app.models  # noqa: F401
from app.config import get_database_url
from app.errors import AppError
from app.models.ai import FailoverEvent
from app.models.base import Base
from app.models.calc import MetricRun
from app.models.conflicts import ConflictDecision
from app.models.documents import Block, Cell, Document, Page, Table
from app.models.fields import AcceptedValue, FieldCandidate
from app.models.outputs import OutputBuild
from app.models.policy import ComplianceResult
from app.models.review import AuditEvent

WRITE_ONCE_TABLES: tuple[str, ...] = (
    "documents",
    "pages",
    "blocks",
    "tables",
    "cells",
    "field_candidates",
    "accepted_values",
    "conflict_decisions",
    "audit_events",
    "metric_runs",
    "compliance_results",
    "output_builds",
    "failover_events",
)

WRITE_ONCE_MODELS: tuple[type[Base], ...] = (
    Document,
    Page,
    Block,
    Table,
    Cell,
    FieldCandidate,
    AcceptedValue,
    ConflictDecision,
    AuditEvent,
    MetricRun,
    ComplianceResult,
    OutputBuild,
    FailoverEvent,
)


def create_engine_for_url(database_url: str | None = None) -> Engine:
    """Create a SQLAlchemy Engine with SQLite/PostgreSQL settings (lazy connect)."""
    url = database_url or get_database_url()
    if url.startswith("sqlite:///"):
        engine = create_engine(
            url,
            connect_args={"check_same_thread": False},
            future=True,
        )

        @event.listens_for(engine, "connect")
        def _set_sqlite_pragma(dbapi_conn: Any, _conn_record: Any) -> None:
            cursor = dbapi_conn.cursor()
            cursor.execute("PRAGMA foreign_keys=ON;")
            cursor.execute("PRAGMA busy_timeout=5000;")
            cursor.close()

        return engine

    return create_engine(url, future=True, pool_pre_ping=True)


def ensure_sqlite_parent_dir(url: str) -> None:
    """Ensure parent folder exists for a file-based SQLite URL."""
    if url.startswith("sqlite:///"):
        raw_path = unquote(url.removeprefix("sqlite:///")).split("?", 1)[0]
        db_file = Path(raw_path)
        if str(db_file) != ":memory:":
            db_file.parent.mkdir(parents=True, exist_ok=True)


def _install_orm_write_once_guard(session_factory: sessionmaker[Session]) -> None:
    @event.listens_for(session_factory, "before_flush")
    def _block_write_once_mutations(session: Session, _flush_context: Any, _instances: Any) -> None:
        for obj in session.dirty:
            if isinstance(obj, WRITE_ONCE_MODELS) and session.is_modified(
                obj, include_collections=False
            ):
                raise AppError(
                    "STATE_INVALID",
                    f"Write-once record {obj.__tablename__} cannot be updated",
                )
        for obj in session.deleted:
            if isinstance(obj, WRITE_ONCE_MODELS):
                raise AppError(
                    "STATE_INVALID",
                    f"Write-once record {obj.__tablename__} cannot be deleted",
                )


def create_session_factory(database_url: str | None = None) -> sessionmaker[Session]:
    """Create a configured sessionmaker bound to the target database."""
    engine = create_engine_for_url(database_url)
    sf = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)
    _install_orm_write_once_guard(sf)
    return sf


def _apply_write_once_triggers(conn: Connection) -> None:
    dialect = conn.dialect.name
    existing_tables = set(conn.dialect.get_table_names(conn))
    for table in WRITE_ONCE_TABLES:
        if table not in existing_tables:
            continue
        if dialect == "sqlite":
            conn.execute(
                text(
                    f"CREATE TRIGGER IF NOT EXISTS trg_{table}_no_update "
                    f"BEFORE UPDATE ON {table} BEGIN "
                    f"SELECT RAISE(ABORT, 'write-once table {table} cannot be updated'); "
                    f"END;"
                )
            )
            conn.execute(
                text(
                    f"CREATE TRIGGER IF NOT EXISTS trg_{table}_no_delete "
                    f"BEFORE DELETE ON {table} BEGIN "
                    f"SELECT RAISE(ABORT, 'write-once table {table} cannot be deleted'); "
                    f"END;"
                )
            )
        elif dialect == "postgresql":
            conn.execute(
                text(
                    "CREATE OR REPLACE FUNCTION aura_forbid_write_once() "
                    "RETURNS trigger AS $$ BEGIN "
                    "RAISE EXCEPTION 'write-once table % cannot be modified', TG_TABLE_NAME; "
                    "END; $$ LANGUAGE plpgsql;"
                )
            )
            conn.execute(
                text(
                    f"DROP TRIGGER IF EXISTS trg_{table}_write_once ON {table}; "
                    f"CREATE TRIGGER trg_{table}_write_once "
                    f"BEFORE UPDATE OR DELETE ON {table} "
                    f"FOR EACH ROW EXECUTE FUNCTION aura_forbid_write_once();"
                )
            )


def install_write_once_triggers(bind: Engine | Connection) -> None:
    """Install SQLite/PostgreSQL triggers blocking UPDATE and DELETE on write-once tables."""
    if isinstance(bind, Connection):
        _apply_write_once_triggers(bind)
    else:
        with bind.begin() as conn:
            _apply_write_once_triggers(conn)


def init_db(session_factory: sessionmaker[Session]) -> None:
    """Create tables for dev/tests, install write-once triggers, and seed users."""
    from app.review.roles import seed_users

    engine = session_factory.kw.get("bind")
    assert isinstance(engine, Engine)
    ensure_sqlite_parent_dir(str(engine.url))
    Base.metadata.create_all(bind=engine)
    install_write_once_triggers(engine)
    seed_users(session_factory)


def get_db(request: Request) -> Generator[Session, None, None]:
    """FastAPI dependency yielding a DB session from app.state.session_factory."""
    sf: sessionmaker[Session] = request.app.state.session_factory
    session = sf()
    try:
        yield session
    finally:
        session.close()
