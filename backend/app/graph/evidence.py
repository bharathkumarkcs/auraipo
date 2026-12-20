"""In-memory evidence lineage and bounded stale propagation (Annex D.13)."""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass, replace

NODE_KINDS = {
    "DOCUMENT",
    "PAGE",
    "CELL",
    "CANDIDATE",
    "ACCEPTED_VALUE",
    "METRIC",
    "METRIC_RUN",
    "RULE",
    "RULE_RESULT",
    "COMPLIANCE_RESULT",
    "EXCEPTION",
    "NOTE_CLAIM",
    "OUTPUT_SECTION",
    "OUTPUT_BUILD",
    "REVIEWER_DECISION",
    "SNAPSHOT",
    "AUDIT_EVENT",
}
EDGE_TYPES = {
    "SUPPORTED_BY",
    "CONFLICTS_WITH",
    "DERIVED_FROM",
    "USED_BY_FORMULA",
    "TESTED_BY_RULE",
    "CITED_IN",
    "SUPERSEDES",
    "REVIEWED_BY",
    "INVALIDATES",
}
LINEAGE_EDGES = {
    "SUPPORTED_BY",
    "DERIVED_FROM",
    "USED_BY_FORMULA",
    "TESTED_BY_RULE",
    "CITED_IN",
}


@dataclass(frozen=True)
class Node:
    node_id: str
    kind: str
    status: str
    version: int

    def __post_init__(self) -> None:
        if self.kind not in NODE_KINDS or self.version < 1 or not self.node_id:
            raise ValueError("Invalid graph node")


@dataclass(frozen=True)
class Edge:
    source: str
    target: str
    edge_type: str = "INVALIDATES"

    def __post_init__(self) -> None:
        if self.edge_type not in EDGE_TYPES:
            raise ValueError("Unsupported edge type")


@dataclass(frozen=True)
class StaleException:
    node_id: str
    category: str = "STALE"
    status: str = "OPEN"


@dataclass(frozen=True)
class Propagation:
    superseded_id: str
    replacement_id: str
    stale_ids: tuple[str, ...]
    exceptions: tuple[StaleException, ...]
    readiness_closed: bool
    recompute_order: tuple[str, ...]


class EvidenceGraph:
    """Temporary pure graph; persistence and audit events belong to the platform."""

    def __init__(self, *, traversal_limit: int = 100_000) -> None:
        if traversal_limit < 1:
            raise ValueError("Traversal limit must be positive")
        self.nodes: dict[str, Node] = {}
        self.edges: set[Edge] = set()
        self._children: dict[str, set[str]] = {}
        self._all_children: dict[str, set[str]] = {}
        self._lineage_children: dict[str, set[str]] = {}
        self.traversal_limit = traversal_limit

    def add_node(self, node: Node) -> None:
        if node.node_id in self.nodes:
            raise ValueError("Duplicate node")
        self.nodes[node.node_id] = node
        self._children[node.node_id] = set()
        self._all_children[node.node_id] = set()
        self._lineage_children[node.node_id] = set()

    def add_edge(self, edge: Edge) -> None:
        if edge.source not in self.nodes or edge.target not in self.nodes:
            raise KeyError("Unknown graph node")
        if edge.source == edge.target or edge.source in self._walk(edge.target, self._all_children):
            raise ValueError("Graph cycle rejected")
        self.edges.add(edge)
        self._all_children[edge.source].add(edge.target)
        if edge.edge_type == "INVALIDATES":
            self._children[edge.source].add(edge.target)
        if edge.edge_type in LINEAGE_EDGES:
            self._lineage_children[edge.source].add(edge.target)

    def dependants(self, source: str) -> tuple[str, ...]:
        return self._walk(source, self._children)

    def lineage(self, source: str) -> tuple[str, ...]:
        """Follow cited and derived evidence toward its underlying sources."""
        return self._walk(source, self._lineage_children)

    def _walk(self, source: str, links: dict[str, set[str]]) -> tuple[str, ...]:
        if source not in self.nodes:
            raise KeyError(source)
        found: set[str] = set()
        queue = deque(sorted(links[source]))
        ordered: list[str] = []
        while queue:
            node_id = queue.popleft()
            if node_id in found:
                continue
            found.add(node_id)
            if len(found) > self.traversal_limit:
                raise ValueError("Graph traversal limit exceeded")
            ordered.append(node_id)
            queue.extend(sorted(links[node_id]))
        return tuple(ordered)

    def supersede(self, old_id: str, replacement: Node) -> Propagation:
        old = self.nodes[old_id]
        if old.kind != "ACCEPTED_VALUE" or replacement.kind != old.kind:
            raise ValueError("Only accepted values can be superseded")
        if replacement.version <= old.version:
            raise ValueError("Replacement must have a later version")
        stale_ids = self.dependants(old_id)
        self.add_node(replacement)
        self.nodes[old_id] = replace(old, status="SUPERSEDED")
        for node_id in stale_ids:
            self.nodes[node_id] = replace(self.nodes[node_id], status="STALE")
        return Propagation(
            old_id,
            replacement.node_id,
            stale_ids,
            tuple(StaleException(node_id) for node_id in stale_ids),
            bool(stale_ids),
            tuple(
                node_id
                for node_id in stale_ids
                if self.nodes[node_id].kind in {"METRIC", "RULE_RESULT"}
            ),
        )
