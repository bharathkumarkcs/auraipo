"""T-STL-01..15: hand-written synthetic reachability and version expectations."""

import pytest
from app.graph.evidence import Edge, EvidenceGraph, Node


def graph() -> EvidenceGraph:
    g = EvidenceGraph()
    for key, kind in (
        ("v1", "ACCEPTED_VALUE"),
        ("v2", "ACCEPTED_VALUE"),
        ("m1", "METRIC"),
        ("m2", "METRIC"),
        ("r1", "RULE_RESULT"),
        ("c1", "NOTE_CLAIM"),
        ("b1", "OUTPUT_BUILD"),
    ):
        g.add_node(Node(key, kind, "CURRENT", 1))
    for source, target in (
        ("v1", "m1"),
        ("m1", "r1"),
        ("r1", "c1"),
        ("c1", "b1"),
        ("v2", "m2"),
    ):
        g.add_edge(Edge(source, target, "INVALIDATES"))
    return g


@pytest.mark.parametrize(
    ("case_id", "source", "expected"),
    [
        ("T-STL-01", "v1", ("m1", "r1", "c1", "b1")),
        ("T-STL-02", "v2", ("m2",)),
        ("T-STL-03", "m1", ("r1", "c1", "b1")),
        ("T-STL-04", "r1", ("c1", "b1")),
        ("T-STL-05", "c1", ("b1",)),
        ("T-STL-06", "b1", ()),
    ],
)
def test_reachability(case_id: str, source: str, expected: tuple[str, ...]) -> None:
    assert graph().dependants(source) == expected, case_id


def test_t_stl_07_change_marks_all_dependants() -> None:
    g = graph()
    outcome = g.supersede("v1", Node("v1_new", "ACCEPTED_VALUE", "CURRENT", 2))
    assert outcome.stale_ids == ("m1", "r1", "c1", "b1")
    assert all(g.nodes[key].status == "STALE" for key in outcome.stale_ids)
    assert g.nodes["v1"].status == "SUPERSEDED"


def test_t_stl_08_unrelated_branch_stays_current() -> None:
    g = graph()
    g.supersede("v1", Node("v1_new", "ACCEPTED_VALUE", "CURRENT", 2))
    assert g.nodes["m2"].status == "CURRENT"


def test_t_stl_09_stale_exceptions_exact() -> None:
    outcome = graph().supersede("v1", Node("v1_new", "ACCEPTED_VALUE", "CURRENT", 2))
    assert tuple(item.node_id for item in outcome.exceptions) == outcome.stale_ids
    assert all(item.category == "STALE" for item in outcome.exceptions)


def test_t_stl_10_gate_closes() -> None:
    assert graph().supersede("v1", Node("v1_new", "ACCEPTED_VALUE", "CURRENT", 2)).readiness_closed


def test_t_stl_11_no_auto_approval() -> None:
    g = graph()
    g.supersede("v1", Node("v1_new", "ACCEPTED_VALUE", "CURRENT", 2))
    assert all(g.nodes[key].status == "STALE" for key in ("m1", "r1", "c1", "b1"))


def test_t_stl_12_recompute_keeps_old_version() -> None:
    g = graph()
    g.supersede("v1", Node("v1_new", "ACCEPTED_VALUE", "CURRENT", 2))
    g.add_node(Node("m1_new", "METRIC", "CURRENT", 2))
    assert g.nodes["m1"].status == "STALE"
    assert g.nodes["m1_new"].status == "CURRENT"


def test_t_stl_13_direct_cycle_rejected() -> None:
    g = graph()
    with pytest.raises(ValueError, match="cycle"):
        g.add_edge(Edge("m1", "v1", "INVALIDATES"))


def test_t_stl_14_transitive_cycle_rejected() -> None:
    g = graph()
    with pytest.raises(ValueError, match="cycle"):
        g.add_edge(Edge("b1", "v1", "INVALIDATES"))


def test_t_stl_15_unknown_node_rejected() -> None:
    with pytest.raises(KeyError):
        graph().add_edge(Edge("v1", "absent", "INVALIDATES"))


def test_evidence_lineage_to_document() -> None:
    g = graph()
    for key, kind in (("cell", "CELL"), ("page", "PAGE"), ("doc", "DOCUMENT")):
        g.add_node(Node(key, kind, "CURRENT", 1))
    g.add_edge(Edge("v1", "cell", "SUPPORTED_BY"))
    g.add_edge(Edge("cell", "page", "SUPPORTED_BY"))
    g.add_edge(Edge("page", "doc", "SUPPORTED_BY"))
    assert g.lineage("v1") == ("cell", "page", "doc")
    assert g.dependants("v1") == ("m1", "r1", "c1", "b1")


def test_mixed_edge_cycle_rejected() -> None:
    g = graph()
    g.add_node(Node("doc", "DOCUMENT", "CURRENT", 1))
    g.add_edge(Edge("b1", "doc", "CITED_IN"))
    with pytest.raises(ValueError, match="cycle"):
        g.add_edge(Edge("doc", "v1", "DERIVED_FROM"))
