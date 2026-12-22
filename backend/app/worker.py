"""Idempotent outbox worker and stuck-job sweeper (Spec Section 8.2)."""

from __future__ import annotations

import datetime as dt
import threading
from collections.abc import Callable
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.models.base import utc_now
from app.models.jobs import JobExecution, OutboxEvent
from app.observability.logging import redact_secrets

JobHandler = Callable[[dict[str, Any]], dict[str, Any]]


class OutboxWorker:
    """In-process outbox worker guaranteeing at-most-once execution per (event_id, handler)."""

    def __init__(
        self,
        session_factory: sessionmaker[Session],
        *,
        lease_seconds: int = 120,
        max_attempts: int = 3,
    ) -> None:
        self._sf = session_factory
        self._lease_seconds = lease_seconds
        self._max_attempts = max_attempts
        self._handlers: dict[str, JobHandler] = {}
        self._drain_lock = threading.Lock()

    def register(self, handler_name: str, fn: JobHandler) -> None:
        """Register an idempotent handler callback for an outbox handler name."""
        self._handlers[handler_name] = fn

    def sweep_stuck(self, *, now: dt.datetime | None = None) -> int:
        """Reset PROCESSING events whose lease expired back to PENDING."""
        ts = now or utc_now()
        reclaimed = 0
        with self._sf() as session:
            rows = session.scalars(
                select(OutboxEvent).where(
                    OutboxEvent.status == "PROCESSING",
                    OutboxEvent.locked_until.is_not(None),
                    OutboxEvent.locked_until < ts,
                )
            ).all()
            for row in rows:
                row.status = "PENDING"
                row.locked_until = None
                row.updated_at = ts
                reclaimed += 1
            if reclaimed:
                session.commit()
        return reclaimed

    def recover_interrupted(self) -> int:
        """At start-up: put every PROCESSING event back to PENDING.

        One server process runs the worker, so a PROCESSING event at start-up was cut off by a
        restart (for example the container ran out of memory) and will never finish otherwise.
        """
        with self._sf() as session:
            rows = session.scalars(
                select(OutboxEvent).where(
                    OutboxEvent.status == "PROCESSING",
                    OutboxEvent.handler.in_(tuple(self._handlers)),
                )
            ).all()
            for row in rows:
                row.status = "PENDING"
                row.locked_until = None
                row.updated_at = utc_now()
            if rows:
                session.commit()
            return len(rows)

    def has_pending(self) -> bool:
        with self._sf() as session:
            found = session.scalar(
                select(OutboxEvent.id)
                .where(
                    OutboxEvent.status == "PENDING",
                    OutboxEvent.handler.in_(tuple(self._handlers)),
                )
                .limit(1)
            )
            return found is not None

    def drain(self) -> int:
        """Run every pending event, one at a time across all callers.

        Each upload asks for a drain; only one runs, so a bulk upload reads its files in turn
        instead of all at once (which ran a small server out of memory).
        """
        processed = 0
        while True:
            if not self._drain_lock.acquire(blocking=False):
                return processed
            try:
                while self.run_once(limit=1, known_only=True):
                    processed += 1
            finally:
                self._drain_lock.release()
            # An event queued just before the lock was released would otherwise wait.
            if not self.has_pending():
                return processed

    def run_once(self, *, limit: int = 10, known_only: bool = False) -> int:
        """Claim and execute up to `limit` pending outbox events."""
        processed = 0
        for _ in range(limit):
            ev_id = self._claim_next(known_only=known_only)
            if ev_id is None:
                break
            self._execute(ev_id)
            processed += 1
        return processed

    def _claim_next(self, *, known_only: bool = False) -> str | None:
        now = utc_now()
        lease_until = now + dt.timedelta(seconds=self._lease_seconds)
        with self._sf() as session:
            ev = session.scalar(
                select(OutboxEvent)
                .where(
                    OutboxEvent.status == "PENDING",
                    *([OutboxEvent.handler.in_(tuple(self._handlers))] if known_only else []),
                )
                .order_by(OutboxEvent.created_at.asc())
                .limit(1)
            )
            if ev is None:
                return None
            ev.status = "PROCESSING"
            ev.attempts += 1
            ev.locked_until = lease_until
            ev.updated_at = now
            session.commit()
            return ev.id

    def _execute(self, event_id: str) -> None:
        with self._sf() as session:
            ev = session.get(OutboxEvent, event_id)
            if ev is None:
                return

            already = session.get(JobExecution, (ev.id, ev.handler))
            if already is not None:
                ev.status = "DONE"
                ev.progress_pct = 100
                ev.locked_until = None
                ev.updated_at = utc_now()
                session.commit()
                return

            fn = self._handlers.get(ev.handler)
            if fn is None:
                ev.status = "FAILED"
                ev.error_message = f"No handler registered for {ev.handler}"
                ev.locked_until = None
                ev.updated_at = utc_now()
                session.commit()
                return

            try:
                result = fn(dict(ev.payload_json))
                now = utc_now()
                session.add(
                    JobExecution(
                        event_id=ev.id,
                        handler=ev.handler,
                        status="DONE",
                        result_json=result,
                        executed_at=now,
                        created_at=now,
                    )
                )
                ev.status = "DONE"
                ev.progress_pct = 100
                ev.locked_until = None
                ev.error_message = None
                ev.updated_at = now
                session.commit()
            except Exception as exc:  # noqa: BLE001
                now = utc_now()
                ev.error_message = redact_secrets(str(exc))[:500]
                ev.locked_until = None
                ev.status = "FAILED" if ev.attempts >= self._max_attempts else "PENDING"
                ev.updated_at = now
                session.commit()
