"""Where finished narrative blocks wait for the routes to serve them (in memory in this branch).

The integration branch adds a database table behind the same two methods.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Sequence

from app.rag.narrative import NarrativeBlock


class NarrativeStore:
    def __init__(self) -> None:
        self._blocks: dict[str, dict[str, NarrativeBlock]] = defaultdict(dict)

    def put(self, block: NarrativeBlock) -> None:
        """Replace the block of the same topic for the same deal (one current block per topic)."""
        self._blocks[block.deal_id][block.topic] = block

    def for_deal(self, deal_id: str, topic: str | None = None) -> Sequence[NarrativeBlock]:
        blocks = self._blocks.get(deal_id, {})
        if topic is not None:
            return [blocks[topic]] if topic in blocks else []
        return [blocks[t] for t in sorted(blocks)]
