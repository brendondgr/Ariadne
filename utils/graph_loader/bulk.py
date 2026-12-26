#!/usr/bin/env python3
"""Load canonical files into empty stores in batches (Era 2, Step 14).

The shipped loader writes one node or link per request and finds each link's ends by scanning, which is
fine for a few thousand nodes and not for hundreds of thousands. This writes the same stored form
(:mod:`utils.kg_builder.property_encoding`), grouped by label and link type. It only ever adds, and is
meant for an empty store; :mod:`utils.graph_loader.compare` then checks every item it wrote.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterator
from typing import Any

from utils.graph_loader.stores.gremlin import _sanitize_label as gremlin_label
from utils.graph_loader.stores.gremlin import gremlin_edge_label
from utils.graph_loader.stores.neo4j import _sanitize_label, _sanitize_rel_type
from utils.kg_builder.property_encoding import stored_properties

BATCH = 1000


def _parts(rows: list[Any], n: int = BATCH) -> Iterator[list[Any]]:
    for i in range(0, len(rows), n):
        yield rows[i:i + n]


def _payload(record: dict[str, Any]) -> dict[str, Any]:
    p = stored_properties(record["properties"])
    if "id" in p:
        raise ValueError(f"{record['id']} carries a property named id")
    return {**p, "id": record["id"]}


def load_neo4j(driver: Any, nodes: list[dict[str, Any]], links: list[dict[str, Any]]) -> None:
    by_label: dict[tuple[str, ...], list[dict[str, Any]]] = defaultdict(list)
    label_of = {}
    for n in nodes:
        label_of[n["id"]] = n["label"]
        by_label[tuple(n["labels"])].append({**_payload(n), "name": n["name"]})
    by_type: dict[tuple[str, str, str], list[dict[str, Any]]] = defaultdict(list)
    for e in links:
        by_type[(label_of[e["source_id"]], e["type"], label_of[e["target_id"]])].append(
            {"a": e["source_id"], "b": e["target_id"], "p": _payload(e)})
    with driver.session() as s:
        for lab in sorted(set(label_of.values())):
            lab = _sanitize_label(lab)
            s.run(f"CREATE CONSTRAINT {lab}_id_unique IF NOT EXISTS FOR (n:{lab}) REQUIRE n.id IS UNIQUE").consume()
            s.run(f"CREATE INDEX {lab}_name IF NOT EXISTS FOR (n:{lab}) ON (n.name)").consume()
        s.run("CALL db.awaitIndexes(120)").consume()
        for labels, rows in by_label.items():
            q = f"UNWIND $rows AS row CREATE (n:{':'.join(_sanitize_label(x) for x in labels)}) SET n = row"
            for part in _parts(rows):
                s.run(q, rows=part).consume()
        for (a, t, b), rows in by_type.items():
            q = (f"UNWIND $rows AS row MATCH (a:{_sanitize_label(a)} {{id: row.a}}), (b:{_sanitize_label(b)} "
                 f"{{id: row.b}}) CREATE (a)-[r:{_sanitize_rel_type(t)}]->(b) SET r = row.p")
            for part in _parts(rows):
                s.run(q, rows=part).consume()


_VERTICES = """
for (row in rows) {
  def v = graph.addVertex(T.label, row.label)
  row.p.each { k, x -> v.property(VertexProperty.Cardinality.single, k, x) }
}
rows.size()
"""
_EDGES = """
for (row in rows) {
  def e = g.V().has('id', row.a).next().addEdge(row.label, g.V().has('id', row.b).next())
  row.p.each { k, x -> e.property(k, x) }
}
rows.size()
"""


def load_gremlin(client: Any, nodes: list[dict[str, Any]], links: list[dict[str, Any]]) -> None:
    def send(script: str, rows: list[Any]) -> None:
        got = client.submit(script, bindings={"rows": rows}, request_options={"evaluationTimeout": 300_000})
        if got.all().result(timeout=320) != [len(rows)]:
            raise RuntimeError("the server did not write the whole batch")

    client.submit("graph.createIndex('id', Vertex.class); 1").all().result(timeout=60)
    for part in _parts([{"label": gremlin_label(n["label"]), "p": {**_payload(n), "name": n["name"]}} for n in nodes], 500):
        send(_VERTICES, part)
    for part in _parts([{"a": e["source_id"], "b": e["target_id"], "label": gremlin_edge_label(e["type"]),
                         "p": _payload(e)} for e in links]):
        send(_EDGES, part)


__all__ = ["load_gremlin", "load_neo4j"]
