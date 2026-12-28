"""Members of a set are read through the store's index on their id (Era 2, Step 14)."""

from __future__ import annotations

from typing import Any

import pytest

from utils.agent import exact as X

IDS = [f"NODE-{i}" for i in range(40)]


class Client:
    """Answers any Gremlin request with ``reply(bindings)`` and keeps what it was sent."""

    def __init__(self, reply: Any) -> None:
        self.sent: list[tuple[str, dict[str, Any]]] = []
        self.reply = reply

    def submit(self, query: str, bindings: dict[str, Any]) -> Client:
        self.sent.append((query, bindings))
        return self

    def all(self) -> Client:
        return self

    def result(self, timeout: float) -> list[Any]:
        return self.reply(self.sent[-1][1])


class Driver:
    def __init__(self) -> None:
        self.sent: list[tuple[str, dict[str, Any]]] = []

    def session(self, **_: Any) -> Driver:
        return self

    def run(self, query: Any, params: dict[str, Any]) -> list[Any]:
        self.sent.append((query.text, params))
        return []

    def close(self) -> None: ...


def test_gremlin_looks_ids_up_one_by_one_and_never_sends_more_values_than_the_server_takes() -> None:
    c = Client(lambda b: [{"id": i, "v": {"name": [i.lower()]}} for i in b.values()])
    got = X.GremlinBackend(c, id_props=("id",)).property_values([*IDS, IDS[0]], ("name",))
    assert got == {i: {"name": i.lower()} for i in IDS}
    assert [len(b) for _, b in c.sent] == [15, 15, 10]
    assert all("within" not in q for q, _ in c.sent)


def test_gremlin_counts_of_the_parts_are_added_up() -> None:
    c = Client(lambda b: [{"Person": len(b), "City": 1}])
    assert X.GremlinBackend(c, id_props=("id",)).facet_counts(IDS, None) == {"Person": 40, "City": 3}


def test_gremlin_neighbours_reached_from_two_parts_are_counted_once() -> None:
    c = Client(lambda b: ["Z", *sorted(b.values())[:1]])
    back = X.GremlinBackend(c, id_props=("id",))
    got = X.fetch(back, X.SetSpec(tuple(IDS), "KNOWS"))
    assert got.ids == sorted({"Z", *(sorted(IDS[k:k + 15])[0] for k in (0, 15, 30))})
    assert (got.total, got.complete) == (4, True)
    few = X.fetch(back, X.SetSpec(tuple(IDS), "KNOWS"), ceiling=2)
    assert (few.total, len(few.ids), few.complete) == (4, 2, False)


def test_neo4j_names_every_kind_so_that_each_has_its_index() -> None:
    d = Driver()
    X.CypherBackend(d, id_props=("id",), labels=("City", "Person")).property_values(IDS, ("name",))
    q, params = d.sent[0]
    assert "MATCH (n:City) WHERE n.id = i" in q
    assert "MATCH (n:Person) WHERE n.id = i" in q
    assert params["ids"] == IDS


def test_a_label_that_is_no_name_is_refused() -> None:
    with pytest.raises(ValueError, match="unsafe label"):
        X.CypherBackend(Driver(), id_props=("id",), labels=("a) DETACH DELETE (n",))


@pytest.mark.parametrize("n", [1, 40])
def test_a_graph_with_several_id_properties_is_read_as_before(n: int) -> None:
    c = Client(lambda b: [])
    back = X.GremlinBackend(c)
    back.property_values(IDS[:n], ("name",))
    back.anchors_found(tuple(IDS[:n]))
    back.anchor_facets(tuple(IDS[:n]))
    back.stream(X.SetSpec(tuple(IDS[:n]), "KNOWS"), 10)
    assert len(c.sent) == 5
    assert all(q.startswith("g.V().or(__.has('eid', within(seeds))") and b["seeds"] == IDS[:n] for q, b in c.sent)
    d = Driver()
    back = X.CypherBackend(d, labels=("City",))
    back.facet_counts(IDS[:n], None)
    back.anchor_facets(tuple(IDS[:n]))
    assert all("coalesce(" in q and "City" not in q for q, _ in d.sent)


@pytest.mark.parametrize("n", [1, X.FEW])
def test_a_few_anchors_are_asked_for_as_before(n: int) -> None:
    c = Client(lambda b: [])
    X.GremlinBackend(c, id_props=("id",)).anchors_found(tuple(IDS[:n]))
    assert c.sent == [("g.V().has('id', within(seeds)).values('id').dedup()", {"seeds": IDS[:n]})]
