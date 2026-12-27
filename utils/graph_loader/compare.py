#!/usr/bin/env python3
"""Is a store's copy of a graph the canonical graph, item by item? (Era 2, Step 14)

Every node, property and link is compared by identifier, not a sample. Each store is read into a
:class:`Snapshot` and compared with the canonical files' snapshot; two stores that both equal it are
equal to each other. Reading is the only thing this module does to a store.

Allowed differences, and no others: a float within ``1e-9``; the order inside a list; Neo4j's link
type names against Gremlin's upper-case form, mapped by the loader's own function.
"""

from __future__ import annotations

import json
from collections import Counter
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from typing import Any

from utils.kg_builder.property_encoding import stored_properties

SHOWN = 20
#: Written by the Neo4j loader beside the properties, for its own readers.
_LOADER_ONLY = ("properties_json",)


@dataclass
class Snapshot:
    """``nodes``: id -> (labels, properties). ``links``: (type, from, to, properties) with repeats."""

    nodes: dict[str, tuple[frozenset[str], dict[str, Any]]] = field(default_factory=dict)
    links: Counter[tuple[str, str, str, str]] = field(default_factory=Counter)
    repeated_ids: list[str] = field(default_factory=list)

    def add(self, i: Any, labels: Iterable[str], props: dict[str, Any]) -> None:
        if i is None or i in self.nodes:
            self.repeated_ids.append(str(i))
        self.nodes[str(i)] = (frozenset(labels), {k: _plain(v) for k, v in props.items()})


def _plain(v: Any) -> Any:
    if isinstance(v, (list, tuple)):
        return sorted((_plain(x) for x in v), key=lambda x: (type(x).__name__, str(x)))
    if hasattr(v, "iso_format"):
        return v.iso_format()
    if isinstance(v, float):
        return round(v, 9)
    return v


def _same(a: Any, b: Any) -> bool:
    if isinstance(a, bool) or isinstance(b, bool):
        return a is b
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        return abs(a - b) <= 1e-9 * max(1.0, abs(a), abs(b))
    if isinstance(a, list) and isinstance(b, list):
        return len(a) == len(b) and all(_same(x, y) for x, y in zip(a, b, strict=True))
    return type(a) is type(b) and a == b


def _text(props: dict[str, Any]) -> str:
    """One text for a link's properties: whole floats as integers, since Gremlin may return either."""
    def one(v: Any) -> Any:
        if isinstance(v, list):
            return [one(x) for x in v]
        return int(v) if isinstance(v, float) and v.is_integer() else v
    return json.dumps({k: one(_plain(v)) for k, v in props.items()}, sort_keys=True, default=str)


def canonical_snapshot(nodes: Iterable[dict[str, Any]], links: Iterable[dict[str, Any]], *,
                       link_name: Callable[[str], str] = str, one_label: bool = False) -> Snapshot:
    """What a store should hold. For Gremlin: ``link_name`` is the loader's edge name, and ``one_label``
    keeps the first label only, since a Gremlin vertex has one."""
    out = Snapshot()
    for n in nodes:
        props = stored_properties(n["properties"])
        if n.get("name") is not None:
            props["name"] = n["name"]
        out.add(n["id"], n["labels"][:1] if one_label else n["labels"], props)
    for e in links:
        out.links[(link_name(e["type"]), e["source_id"], e["target_id"], _text(stored_properties(e["properties"])))] += 1
    return out


def neo4j_snapshot(driver: Any, *, id_prop: str = "id", where: str = "") -> Snapshot:
    """Everything the store holds (``where``: a Cypher condition on ``n``, for a store of several graphs)."""
    from neo4j import READ_ACCESS

    out = Snapshot()
    cond = f"WHERE {where} " if where else ""
    with driver.session(default_access_mode=READ_ACCESS, fetch_size=10_000) as s:
        for r in s.run(f"MATCH (n) {cond}RETURN labels(n) AS l, properties(n) AS p"):
            p = {k: v for k, v in r["p"].items() if k not in _LOADER_ONLY}
            out.add(p.pop(id_prop, None), r["l"], p)
        for r in s.run(f"MATCH (n)-[r]->(m) {cond}RETURN type(r) AS t, n[$k] AS a, m[$k] AS b, properties(r) AS p",
                       k=id_prop):
            p = {k: v for k, v in r["p"].items() if k != "id"}
            out.links[(r["t"], str(r["a"]), str(r["b"]), _text(p))] += 1
    return out


def gremlin_snapshot(client: Any, *, id_prop: str = "id", list_props: frozenset[tuple[str, str]] = frozenset(),
                     labels: Iterable[str] | None = None, timeout_s: float = 300.0) -> Snapshot:
    """Everything the server holds. ``list_props`` are the kinds and names that hold lists in the canonical graph:
    a list of one and a single value look alike in Gremlin's reply, so the reader has to be told."""
    out = Snapshot()
    names = sorted(labels) if labels is not None else None
    start = "g.V()" + (".hasLabel(within(labels))" if names else "")
    bind = {"labels": names} if names else {}

    def ask(q: str) -> list[Any]:
        return client.submit(q, bindings=bind, request_options={"evaluationTimeout": int(timeout_s * 1000)}).all().result(
            timeout=timeout_s)

    def value(kind: str, k: str, vs: list[Any]) -> Any:
        if (kind, k) in list_props:
            return [x for v in vs for x in (v if isinstance(v, list) else [v])]
        return vs[0] if len(vs) == 1 else vs

    for r in ask(f"{start}.project('l', 'p').by(label()).by(valueMap())"):
        p = {k: value(r["l"], k, v) for k, v in r["p"].items()}
        out.add(p.pop(id_prop, None), [r["l"]], p)
    for r in ask(f"{start}.outE().project('t', 'a', 'b', 'p').by(label()).by(outV().values('{id_prop}'))"
                 f".by(inV().values('{id_prop}')).by(valueMap())"):
        p = {k: v for k, v in r["p"].items() if k != "id"}
        out.links[(r["t"], str(r["a"]), str(r["b"]), _text(p))] += 1
    return out


def differences(want: Snapshot, got: Snapshot) -> dict[str, Any]:
    """Every way ``got`` is not ``want``: counts, and up to 20 examples of each kind."""
    found: dict[str, list[Any]] = {
        "ids_missing_or_repeated": list(got.repeated_ids),
        "nodes_missing": sorted(want.nodes.keys() - got.nodes.keys()),
        "nodes_extra": sorted(got.nodes.keys() - want.nodes.keys()),
        "labels_differ": [], "properties_differ": [],
        "links_missing": sorted((want.links - got.links).elements()),
        "links_extra": sorted((got.links - want.links).elements()),
    }
    for i in sorted(want.nodes.keys() & got.nodes.keys()):
        (la, pa), (lb, pb) = want.nodes[i], got.nodes[i]
        if la != lb:
            found["labels_differ"].append([i, sorted(la), sorted(lb)])
        for k in sorted(pa.keys() | pb.keys()):
            if k not in pa or k not in pb or not _same(pa[k], pb[k]):
                found["properties_differ"].append([i, k, str(pa.get(k))[:80], str(pb.get(k))[:80]])
    counts = {k: len(v) for k, v in found.items()}
    return {"same": not any(counts.values()), "nodes": len(got.nodes), "links": sum(got.links.values()),
            "counts": counts, "examples": {k: v[:SHOWN] for k, v in found.items() if v}}


def list_properties(nodes: Iterable[dict[str, Any]]) -> frozenset[tuple[str, str]]:
    """``(kind, property)`` for every property that holds a list on a node of the kind."""
    return frozenset((n["label"], k) for n in nodes for k, v in stored_properties(n["properties"]).items() if isinstance(v, list))


__all__ = ["Snapshot", "canonical_snapshot", "differences", "gremlin_snapshot", "list_properties", "neo4j_snapshot"]
