"""How the import gives every node one kind: nodes without a label (offline, on made-up graphs)."""

from __future__ import annotations

import json
import os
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


# -- several labels ----------------------------------------------------------- #

def people() -> X.SourceGraph:
    """``Being`` is on every node. Person 4 beats King 2 and Alive 1; Red and Blue tie at 1; Dog is alone."""
    nodes = [node("p1", "Being", "King", "Person", name="Ann", seen="2020-04-11T20:00:40.000000000+00:00"), node("p2", "Being", "King", "Person", name="Bob", seen="2020-04-11T20:00:41.000000000+00:00"),
             node("p3", "Alive", "Being", "Person", name="Cid"), node("p4", "Being", "Person", name="Dee"),
             node("d1", "Being", "Dog", name="Rex"), node("t1", "Being", "Blue", "Red", name="Tie"),
             node("b1", "Being", name="Only")]
    return X.SourceGraph(nodes, [X.SourceLink("OWNS", "p1", "d1", {}, "1")])


def by_key(g: X.Canonical) -> dict[str, dict]:
    return {g.source_ids[n["id"]]: n for n in g.nodes}


def test_a_node_is_filed_under_the_label_most_nodes_carry() -> None:
    got = by_key(X.normalise(people()))
    assert {k: n["label"] for k, n in got.items()} == {
        "p1": "Person", "p2": "Person", "p3": "Person", "p4": "Person", "d1": "Dog", "t1": "Blue", "b1": "Being"}


def test_the_other_labels_stay_and_can_be_read() -> None:
    got = by_key(X.normalise(people()))
    assert got["p1"]["properties"]["other_labels"] == ["Being", "King"]
    assert got["t1"]["properties"]["other_labels"] == ["Being", "Red"]
    assert "other_labels" not in got["b1"]["properties"]
    assert got["p1"]["labels"] == ["Person", "Being", "King"]


def test_the_notes_list_the_kinds_and_warn_of_a_label_on_nearly_every_node() -> None:
    n = X.normalise(people()).notes["several_labels"]
    assert n == {"kinds": {"Being": 1, "Blue": 1, "Dog": 1, "Person": 4},
                 "other_labels": {"Alive": 1, "Being": 6, "King": 2, "Red": 1},
                 "on_nearly_every_node": {"Being": 7}, "property": "other_labels"}


def test_a_label_on_all_nodes_but_one_is_not_passed_over_but_the_notes_warn() -> None:
    nodes = [node(f"n{i}", "Entity", "Car" if i % 2 else "Bus", name=f"n{i}") for i in range(19)] + [node("x", "Road", name="A1")]
    g = X.normalise(X.SourceGraph(nodes, []))
    assert {n["label"] for n in g.nodes} == {"Entity", "Road"}
    assert g.notes["several_labels"]["on_nearly_every_node"] == {"Entity": 19}


def test_the_order_of_labels_and_nodes_in_the_source_changes_nothing() -> None:
    src = people()
    turned = X.SourceGraph([X.SourceNode(n.key, n.labels[::-1], n.properties) for n in src.nodes[::-1]], src.links)
    a, b = X.normalise(src), X.normalise(turned)
    assert (a.nodes, a.links, a.notes) == (b.nodes, b.links, b.notes)


@pytest.mark.parametrize("name", ["other_labels", "Other_Labels", "other labels"])
def test_a_property_of_that_name_is_left_alone(name: str) -> None:
    src = people()
    src.nodes.append(node("own", "Dog", "Being", **{name: "mine", "name": "Sam"}))
    g = X.normalise(src)
    assert g.notes["several_labels"]["property"] == "other_labels2"
    assert by_key(g)["own"]["properties"][X.safe_name(name)] == "mine"
    assert by_key(g)["own"]["properties"]["other_labels2"] == ["Being"]


def test_a_tools_label_beside_a_real_one_is_no_kind_and_a_tools_node_is_left_out() -> None:
    src = X.SourceGraph([node("a", "Boat", "_View", name="Ada"), node("t", "_A", "_View", name="layout")], [])
    g = X.normalise(src)
    assert [(n["label"], n["labels"]) for n in g.nodes] == [("Boat", ["Boat"])]
    assert g.notes["tool_labels_left_out"] == {"_A": 1}


def test_a_source_that_states_its_kinds_keeps_them() -> None:
    src = people()
    src.kinds_stated = True
    g = X.normalise(src)
    assert by_key(g)["p1"]["label"] == "Being"
    assert "several_labels" not in g.notes


def test_a_node_without_a_label_does_not_count_for_any() -> None:
    src = people()
    src.nodes.append(node("u", name="Una"))
    got = by_key(X.normalise(src))
    assert got["u"]["label"] == "Unlabelled"
    assert got["p4"]["label"] == "Person"


def test_the_card_offers_the_other_labels_as_a_property_to_filter(tmp_path: Path) -> None:
    from utils.kg_builder.card import build_card

    card = build_card(X.write_canonical(X.normalise(people()), tmp_path, "made-up"))
    assert "other_labels" in json.dumps(card["node_properties"]["Person"])
    assert "King" not in card["node_labels"]


# -- both real databases ------------------------------------------------------ #

@pytest.mark.integration
@pytest.mark.skipif("ARIADNE_EMPTY_STORES" not in os.environ, reason="needs two empty throwaway stores: <bolt uri>,<ws uri>")
def test_both_databases_hold_the_same_and_filter_the_same(tmp_path: Path) -> None:
    from utils.agent.catalog import catalog_for
    from utils.agent.handles import HandleStore
    from utils.agent.tools import Tools
    from utils.graph_loader.protocol.registration import parse
    from utils.graph_loader.protocol.steps import BACKENDS, LiveStores
    from utils.kg_builder.card import build_card
    from utils.kg_builder.io import write_json
    from utils.planner.cards import SourceCardView

    src = people()
    src.nodes += [node("empty"), node("told", name="Una"), node("own", "Being", "Unlabelled", name="Taken")]
    src.links.append(X.SourceLink("OWNS", "told", "d1", {}, "2"))
    neo, gre = os.environ["ARIADNE_EMPTY_STORES"].split(",")
    reg = parse({"name": "made-up", "group": "unseen", "source": {"format": "simplekg", "location": "none"},
                 "stores": {"neo4j": neo, "gremlin": gre}, "licence": "none", "publish": False})
    canon = X.write_canonical(X.normalise(src), tmp_path, "made-up")
    write_json(tmp_path / "source_cards" / "made-up.json", card := build_card(canon))
    nodes, links = ([json.loads(x) for x in (canon / f).read_text().splitlines()] for f in ("nodes.jsonl", "relationships.jsonl"))
    kings = {n["id"] for n in nodes if n["name"] in ("Ann", "Bob")}
    stores = LiveStores(reg, tmp_path)
    try:
        for b in BACKENDS:
            assert stores.count(b) == 0, "the stores must be empty"
            stores.load(b)
            one = b == "gremlin"
            want = C.canonical_snapshot(nodes, links, **({"link_name": gremlin_edge_label, "one_label": True} if one else {}))
            found = C.differences(want, stores.snapshot(b, C.list_properties(nodes)))
            assert found["same"], found
            cat = catalog_for(SourceCardView.from_card_dict({**card, "runtime_backend": b}))
            tools = Tools(cat, stores.exact(b, cat), HandleStore(str(tmp_path / f"{b}.sqlite"), "q"))
            persons = tools.handles.put("Person", [n["id"] for n in nodes if n["label"] == "Person"], query="test",
                                        origin={"tool": "test"})
            got = tools.call("filter", {"set": persons.handle, "property": "other_labels", "op": "contains", "value": "King"})
            assert got["ok"], got
            assert set(tools.handles.get(got["handle"]).ids) == kings
            got = tools.call("filter", {"set": persons.handle, "property": "seen", "op": "<=", "value": "2020-04-11T20:00:40"})
            assert [n["name"] for n in nodes if n["id"] in tools.handles.get(got["handle"]).ids] == ["Ann"]
    finally:
        stores.close()
