"""Reading jobs run one at a time and resume after a server restart."""

from __future__ import annotations

import threading
import time
from pathlib import Path

import pytest


def _setup(tmp_path: Path):  # type: ignore[no-untyped-def]
    from app.db import create_session_factory, init_db
    from app.worker import OutboxWorker

    sf = create_session_factory(f"sqlite:///{tmp_path / 'jobs.db'}")
    init_db(sf)
    return sf, OutboxWorker(sf)


def _enqueue(sf, doc_id: str, status: str = "PENDING") -> str:  # type: ignore[no-untyped-def]
    from app.jobs import enqueue_event

    with sf() as session:
        ev = enqueue_event(
            session,
            deal_id="deal-1",
            event_type="document.registered",
            handler="read",
            payload={"doc_id": doc_id},
        )
        ev.status = status
        session.commit()
        return str(ev.id)


@pytest.mark.module
def test_drain_reads_files_one_at_a_time(tmp_path: Path) -> None:
    sf, worker = _setup(tmp_path)
    running = 0
    peak = 0
    done: list[str] = []
    guard = threading.Lock()

    def _handler(payload: dict[str, object]) -> dict[str, object]:
        nonlocal running, peak
        with guard:
            running += 1
            peak = max(peak, running)
        time.sleep(0.05)
        with guard:
            running -= 1
            done.append(str(payload["doc_id"]))
        return {"ok": True}

    worker.register("read", _handler)
    for i in range(5):
        _enqueue(sf, f"doc-{i}")

    threads = [threading.Thread(target=worker.drain) for _ in range(5)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert sorted(done) == [f"doc-{i}" for i in range(5)]
    assert peak == 1


@pytest.mark.module
def test_recover_interrupted_requeues_reads_cut_off_by_a_restart(tmp_path: Path) -> None:
    sf, worker = _setup(tmp_path)
    done: list[str] = []
    worker.register("read", lambda p: done.append(str(p["doc_id"])) or {"ok": True})
    _enqueue(sf, "doc-cut", status="PROCESSING")

    assert worker.recover_interrupted() == 1
    worker.drain()

    assert done == ["doc-cut"]
