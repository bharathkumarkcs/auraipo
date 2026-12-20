"""Reviewer active time from audit-chain timestamps (Target 6 timing tool).

Active time = the sum of the gaps between one reviewer event and the next, with every gap capped
at 10 minutes (a longer pause is counted as 10 minutes: the person may have walked away). Only the
events of the chosen actor kind (USER by default) are used. This measures the tool-side time. It
says nothing about the manual baseline: see docs/PRODUCTIVITY_TRIAL.md.

Usage (standard library only):
    python tools/active_time.py --json audit_items.json          # the "items" of GET /deals/{id}/audit
    python tools/active_time.py --db backend/aura.db --deal DEAL_ID
"""

from __future__ import annotations

import argparse
import json
import sqlite3
import sys
from collections.abc import Iterable, Sequence
from datetime import datetime, timedelta
from pathlib import Path

GAP_CAP_SECONDS = 600


def parse_time(text: str) -> datetime:
    return datetime.fromisoformat(text.replace("Z", "+00:00"))


def active_seconds(
    times: Iterable[datetime], cap_seconds: int = GAP_CAP_SECONDS
) -> int:
    """Sum of gaps between consecutive times, each gap capped; fewer than two times give 0."""
    ordered = sorted(times)
    cap = timedelta(seconds=cap_seconds)
    total = timedelta(0)
    for earlier, later in zip(ordered, ordered[1:], strict=False):
        total += min(later - earlier, cap)
    return int(total.total_seconds())


def times_from_events(
    events: Sequence[dict[str, str]], actor_kind: str = "USER"
) -> list[datetime]:
    return [
        parse_time(e["created_at"]) for e in events if e.get("actor_kind") == actor_kind
    ]


def _events_from_db(db: Path, deal: str) -> list[dict[str, str]]:
    with sqlite3.connect(db) as conn:
        rows = conn.execute(
            "SELECT actor_kind, created_at FROM audit_events WHERE deal_id = ? ORDER BY seq",
            (deal,),
        ).fetchall()
    return [{"actor_kind": kind, "created_at": str(stamp)} for kind, stamp in rows]


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--json", type=Path, help="file with a list of audit events")
    parser.add_argument("--db", type=Path, help="SQLite database file")
    parser.add_argument("--deal", help="deal id (with --db)")
    parser.add_argument("--actor-kind", default="USER")
    args = parser.parse_args(argv)
    if args.json:
        events = json.loads(args.json.read_text(encoding="utf-8"))
    elif args.db and args.deal:
        events = _events_from_db(args.db, args.deal)
    else:
        parser.error("give --json, or --db with --deal")
    times = times_from_events(events, args.actor_kind)
    seconds = active_seconds(times)
    print(
        f"events by {args.actor_kind}: {len(times)}; active time: {seconds // 60} min {seconds % 60} s"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
