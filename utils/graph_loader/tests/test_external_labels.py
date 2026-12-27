"""How the import gives every node one kind: nodes without a label (offline, on made-up graphs)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from utils.graph_loader import compare as C
from utils.graph_loader.stores.gremlin import gremlin_edge_label
from utils.kg_builder import external as X


def node(key: str, *labels: str, **props: object) -> X.SourceNode:
    return X.SourceNode(key, labels, props)


def without_labels(*more: X.SourceNode) -> X.SourceGraph:
    nodes = [node("a", "Boat", name="Ada"), node("b", "Boat", name="Bee"),
             node("empty"), node("told", name="Cay"), node("linked"), *more]
    return X.SourceGraph(nodes, [X.SourceLink("Near", "a", "linked", {}, "1"), X.SourceLink("Near", "told", "b", {}, "2")])


def test_a_node_that_says_nothing_is_left_out_and_every_other_one_is_kept() -> None:
    g = X.normalise(without_labels())
    assert sorted((n["label"], n["name"]) for n in g.nodes if n["label"] == "Boat") == [("Boat", "Ada"), ("Boat", "Bee")]
    assert sorted(g.source_ids.values()) == ["a", "b", "linked", "told"]
    assert {g.source_ids[n["id"]] for n in g.nodes if n["label"] == "Unlabelled"} == {"linked", "told"}
    assert g.notes["unlabelled"] == {"kind": "Unlabelled", "kept": 2, "empty_left_out": 1}


def test_no_link_is_dropped() -> None:
    src = without_labels()
    g = X.normalise(src)
    assert len(g.links) == len(src.links)
    assert g.notes["links_left_out_with_them"] == 0


@pytest.mark.parametrize("taken", ["Unlabelled", "unlabelled", "UNLABELLED"])
def test_a_kind_of_that_name_is_not_mixed_with_the_unlabelled(taken: str) -> None:
    g = X.normalise(without_labels(node("own", taken, name="Dot")))
    assert g.notes["unlabelled"]["kind"] == "Unlabelled2"
    assert [g.source_ids[n["id"]] for n in g.nodes if n["label"] == taken] == ["own"]


def test_a_graph_whose_nodes_all_have_a_label_says_nothing_new() -> None:
    src = without_labels()
    labelled = X.SourceGraph([n for n in src.nodes if n.labels], [])
    assert set(X.normalise(labelled).notes) == {"renamed", "tool_labels_left_out", "links_left_out_with_them", "values_dropped"}


def test_a_source_of_empty_nodes_only_is_refused() -> None:
    with pytest.raises(X.SourceError, match="no nodes"):
        X.normalise(X.SourceGraph([node("a"), node("b")], []))


def test_the_files_hold_the_same_nodes_for_both_databases(tmp_path: Path) -> None:
    canon = X.write_canonical(X.normalise(without_labels()), tmp_path, "made-up")
    nodes = [json.loads(x) for x in (canon / "nodes.jsonl").read_text().splitlines()]
    links = [json.loads(x) for x in (canon / "relationships.jsonl").read_text().splitlines()]
    neo = C.canonical_snapshot(nodes, links)
    gre = C.canonical_snapshot(nodes, links, link_name=gremlin_edge_label, one_label=True)
    assert neo.nodes == gre.nodes
    assert len(neo.nodes) == 4
