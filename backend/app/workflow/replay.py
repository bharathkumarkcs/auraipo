"""P7.2 immutable as-of replay selector for caller-supplied version records."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True)
class ReplayRecord:
    kind: str
    key: str
    version: str
    received_at: datetime
    payload: Mapping[str, str]

    def __post_init__(self) -> None:
        if not self.kind or not self.key or not self.version or self.received_at.tzinfo is None:
            raise ValueError("Replay record needs kind, key, version and timezone")


def replay_as_of(
    records: tuple[ReplayRecord, ...], as_of: datetime
) -> dict[tuple[str, str], ReplayRecord]:
    """Select latest received record at cutoff; never use future evidence."""
    if as_of.tzinfo is None:
        raise ValueError("Replay cutoff needs timezone")
    selected: dict[tuple[str, str], ReplayRecord] = {}
    for record in records:
        if record.received_at > as_of:
            continue
        key = record.kind, record.key
        prior = selected.get(key)
        if prior is None or (record.received_at, record.version) > (
            prior.received_at,
            prior.version,
        ):
            selected[key] = record
    return selected
