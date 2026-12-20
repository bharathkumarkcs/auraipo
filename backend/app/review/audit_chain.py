"""Hash-chained append-only audit trail (Spec Section 8.4, Annex D.15)."""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import threading
from decimal import Decimal
from typing import Any

from sqlalchemy import Engine, select, text
from sqlalchemy.orm import Session, sessionmaker

from app.models.base import new_uuid, utc_now
from app.models.review import AuditEvent

_DEAL_LOCKS: dict[str, threading.Lock] = {}
_DEAL_LOCKS_GUARD = threading.Lock()


def _get_deal_lock(lock_key: str) -> threading.Lock:
    with _DEAL_LOCKS_GUARD:
        lock = _DEAL_LOCKS.get(lock_key)
        if lock is None:
            lock = threading.Lock()
            _DEAL_LOCKS[lock_key] = lock
        return lock


def _normalize_value(val: Any) -> Any:
    if isinstance(val, Decimal):
        return str(val)
    if isinstance(val, dt.datetime):
        utc_dt = val.replace(tzinfo=dt.UTC) if val.tzinfo is None else val.astimezone(dt.UTC)
        ms = utc_dt.microsecond // 1000
        return utc_dt.strftime("%Y-%m-%dT%H:%M:%S.") + f"{ms:03d}Z"
    if isinstance(val, dt.date):
        return val.isoformat()
    if isinstance(val, dict):
        return {str(k): _normalize_value(v) for k, v in val.items()}
    if isinstance(val, (list, tuple)):
        return [_normalize_value(v) for v in val]
    return val


def canonical_json(data: Any) -> str:
    """Serialize data as UTF-8 canonical JSON (sorted keys, no whitespace, Decimals as strings)."""
    normalized = _normalize_value(data)
    return json.dumps(normalized, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def genesis_hash(deal_id: str) -> str:
    """Compute hash_0 = SHA-256(deal_id) per Annex D.15."""
    return hashlib.sha256(deal_id.encode("utf-8")).hexdigest()


def _event_payload(ev: AuditEvent) -> dict[str, Any]:
    return {
        "id": ev.id,
        "deal_id": ev.deal_id,
        "seq": ev.seq,
        "actor_id": ev.actor_id,
        "actor_kind": ev.actor_kind,
        "action": ev.action,
        "ref_type": ev.ref_type,
        "ref_id": ev.ref_id,
        "before_json": ev.before_json,
        "after_json": ev.after_json,
        "reason": ev.reason,
        "model_id": ev.model_id,
        "prompt_version": ev.prompt_version,
        "rule_version": ev.rule_version,
        "created_at": ev.created_at,
    }


def compute_event_hash(prev_hash: str, ev: AuditEvent) -> str:
    """Compute hash_n = SHA-256(prev_hash || canonical_json(event_n without hash fields))."""
    body = prev_hash + canonical_json(_event_payload(ev))
    return hashlib.sha256(body.encode("utf-8")).hexdigest()


def append_audit_event(
    session_factory: sessionmaker[Session],
    *,
    deal_id: str,
    actor_id: str,
    actor_kind: str,
    action: str,
    ref_type: str,
    ref_id: str,
    before_json: dict[str, Any] | None = None,
    after_json: dict[str, Any] | None = None,
    reason: str = "",
    model_id: str | None = None,
    prompt_version: str | None = None,
    rule_version: str | None = None,
) -> AuditEvent:
    """Append a hash-chained audit event under a per-deal lock."""
    engine = session_factory.kw.get("bind")
    db_key = str(engine.url) if isinstance(engine, Engine) else "default"
    lock = _get_deal_lock(f"{db_key}:{deal_id}")

    norm_before = _normalize_value(before_json) if before_json is not None else None
    norm_after = _normalize_value(after_json) if after_json is not None else None

    with lock, session_factory() as session:
        dialect = session.bind.dialect.name if session.bind is not None else "sqlite"
        if dialect == "sqlite":
            session.execute(text("BEGIN IMMEDIATE"))
        elif dialect == "postgresql":
            lock_id = int.from_bytes(hashlib.sha256(deal_id.encode("utf-8")).digest()[:8], "big")
            session.execute(
                text("SELECT pg_advisory_xact_lock(:lid)"),
                {"lid": lock_id & 0x7FFFFFFFFFFFFFFF},
            )

        last = session.scalar(
            select(AuditEvent)
            .where(AuditEvent.deal_id == deal_id)
            .order_by(AuditEvent.seq.desc())
            .limit(1)
        )
        next_seq = 1 if last is None else last.seq + 1
        prev_hash = genesis_hash(deal_id) if last is None else last.hash

        ev = AuditEvent(
            id=new_uuid(),
            deal_id=deal_id,
            seq=next_seq,
            actor_id=actor_id,
            actor_kind=actor_kind,
            action=action,
            ref_type=ref_type,
            ref_id=ref_id,
            before_json=norm_before,
            after_json=norm_after,
            reason=reason,
            model_id=model_id,
            prompt_version=prompt_version,
            rule_version=rule_version,
            created_at=utc_now(),
            prev_hash=prev_hash,
            hash="",
        )
        ev.hash = compute_event_hash(prev_hash, ev)
        session.add(ev)
        session.commit()
        session.refresh(ev)
        return ev


def verify_chain(session: Session, deal_id: str) -> dict[str, Any]:
    """Recompute and verify the entire audit chain for a deal starting at seq=1."""
    rows = session.scalars(
        select(AuditEvent).where(AuditEvent.deal_id == deal_id).order_by(AuditEvent.seq.asc())
    ).all()

    expected_prev = genesis_hash(deal_id)
    expected_seq = 1

    for row in rows:
        if row.seq != expected_seq:
            return {
                "deal_id": deal_id,
                "valid": False,
                "count": len(rows),
                "first_broken_seq": expected_seq,
                "reason": f"Expected seq {expected_seq}, found {row.seq}",
            }
        if row.prev_hash != expected_prev:
            return {
                "deal_id": deal_id,
                "valid": False,
                "count": len(rows),
                "first_broken_seq": row.seq,
                "reason": "prev_hash mismatch",
            }
        expected_hash = compute_event_hash(expected_prev, row)
        if row.hash != expected_hash:
            return {
                "deal_id": deal_id,
                "valid": False,
                "count": len(rows),
                "first_broken_seq": row.seq,
                "reason": "hash mismatch",
            }
        expected_prev = row.hash
        expected_seq += 1

    return {
        "deal_id": deal_id,
        "valid": True,
        "count": len(rows),
        "first_broken_seq": None,
        "head_hash": expected_prev,
    }


def event_to_dict(ev: AuditEvent) -> dict[str, Any]:
    """Serialize an AuditEvent for API responses."""
    return {
        "id": ev.id,
        "deal_id": ev.deal_id,
        "seq": ev.seq,
        "actor_id": ev.actor_id,
        "actor_kind": ev.actor_kind,
        "action": ev.action,
        "ref_type": ev.ref_type,
        "ref_id": ev.ref_id,
        "before_json": ev.before_json,
        "after_json": ev.after_json,
        "reason": ev.reason,
        "model_id": ev.model_id,
        "prompt_version": ev.prompt_version,
        "rule_version": ev.rule_version,
        "created_at": _normalize_value(ev.created_at),
        "prev_hash": ev.prev_hash,
        "hash": ev.hash,
    }
