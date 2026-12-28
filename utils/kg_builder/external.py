#!/usr/bin/env python3
"""Any property graph -> Ariadne's canonical files (Era 2, Step 14).

A source reader yields a :class:`SourceGraph`: nodes and links as the source has them.
:func:`normalise` applies one set of rules to every graph, and :func:`write_canonical` writes the
files the loader, the schema registry and the name look-up read. Nothing here names a graph.

The rules:

* **One id per node**: the public id the reader found, if every node that has one has its own; else
  ``NODE-<n>``, numbered in the order of the source's own keys. The same source gives the same ids. The
  source key is kept in ``canonical/source-ids.json``, not on the node.
* **Names the stores cannot hold** (a space, a hyphen, a leading digit) get ``_`` for each such
  character. Two names that become equal are an error, never a merge.
* **Reserved property names** (``id``, ``eid``, ``attack_id``, ``stix_type``, ``properties_json``) are
  kept as ``source_<name>``: the stores and the tools give those names a meaning of their own.
* **Labels that start with ``_``** belong to a tool, not to the data (Neo4j Bloom writes some). Their
  nodes and links are left out, and counted.
* **A node without a label** that has a property or a link is kept under the kind ``Unlabelled`` (the next
  free name if the graph has that one, and the notes say so). One that has neither says nothing: it is left
  out, and counted. No link is ever dropped for a missing label.
* **A node with several labels** is filed under the one that most nodes carry; a tie goes to the label that
  comes first in plain character order. A label on every labelled node tells nothing apart, so it is passed over
  unless a node has no other. The other labels stay on the node in the list property ``other_labels`` (the next
  free name if the graph has that one), written as the source writes them. A tool's label beside a
  real one is dropped. A source in Ariadne's own format states its kinds, and they are kept (``kinds_stated``).
* **Values:** dates and times as ISO text; map points dropped, and counted; the rest by
  :mod:`utils.kg_builder.property_encoding`.
* **A property that is a list on some nodes of a kind and one value on others** is stored as a list on all
  of that kind that have it. Gremlin returns one value and a list of one alike, so nobody could tell them
  apart there, and a filter would work differently on the two databases. It is decided kind by kind, as the
  card gives every kind its own property types: a property that is one value on all of a kind stays one,
  whatever another kind does. No text changes, and a node without the property gets none. Counted in the notes.
  In such a property a list that holds lists, maps or several types gets its odd parts as JSON text: the
  stores would otherwise keep that whole list as one text (:mod:`utils.kg_builder.property_encoding`).
* **A node's name** is the value of its label's key property: ``name``, ``title`` or ``<label>Name``; else
  a text property ending in ``name`` if most nodes have their own value (an order's ``shipName`` is its
  customer's name, not its own); else a property that is different on every node of the label. A node left without one is named by its
  id, because the name look-up holds only entities that have a name. The card check counts those.
"""

from __future__ import annotations

import itertools
import json
import re
from collections import Counter, defaultdict
from collections.abc import Iterable
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any

from .exporters.gremlin import export_gremlin_artifacts
from .exporters.neo4j_csv import export_neo4j_csv_artifacts
from .io import file_sha256, write_json, write_jsonl, write_text
from .property_encoding import is_json_encoded, stored_properties

RESERVED = ("id", "eid", "attack_id", "stix_type", "properties_json")
_SAFE = re.compile(r"^[A-Za-z][A-Za-z0-9_]*$")
#: An id a person can type: what the question generator and the name look-up accept.
_PUBLIC = re.compile(r"^(?!NODE-)[A-Za-z0-9][A-Za-z0-9_.-]{0,23}$")
_POINTS = ("CartesianPoint", "WGS84Point", "Point")
#: A longer text is a description, not a name.
NAME_CHARS = 80
OWN_NAME_SHARE = 0.8
DATASET = re.compile(r"^[a-z][a-z0-9-]*$")


class SourceError(ValueError):
    """The source cannot be turned into canonical files under the rules."""


@dataclass(frozen=True)
class SourceNode:
    key: str
    labels: tuple[str, ...]
    properties: dict[str, Any]
    public_id: str | None = None


@dataclass(frozen=True)
class SourceLink:
    type: str
    source: str
    target: str
    properties: dict[str, Any]
    key: str = ""


@dataclass
class SourceGraph:
    nodes: list[SourceNode]
    links: list[SourceLink]
    #: the first label of each node is its kind, by the source's own word
    kinds_stated: bool = False


@dataclass
class Canonical:
    nodes: list[dict[str, Any]]
    links: list[dict[str, Any]]
    source_ids: dict[str, str]
    keys: dict[str, str | None]
    notes: dict[str, Any] = field(default_factory=dict)


def safe_name(name: str) -> str:
    """``name`` as the stores can hold it."""
    s = re.sub(r"[^A-Za-z0-9_]", "_", str(name))
    return s if _SAFE.match(s) else f"x{s}" if s else "x"


def _rename(names: Iterable[str], what: str, reserved: tuple[str, ...] = ()) -> dict[str, str]:
    out: dict[str, str] = {}
    back: dict[str, str] = {}
    for n in sorted(set(names)):
        new = f"source_{n}" if n in reserved else safe_name(n)
        if new in back:
            raise SourceError(f"{what} names {back[new]!r} and {n!r} both become {new!r}")
        out[n], back[new] = new, n
    return out


def _value(v: Any) -> Any:
    """A source value as canonical JSON can hold it; ``None`` when it is not kept."""
    if type(v).__name__ in _POINTS:
        return None
    if hasattr(v, "iso_format"):                       # the Neo4j driver's own date and time types
        return v.iso_format()
    if hasattr(v, "isoformat"):
        return v.isoformat()
    if isinstance(v, (list, tuple)):
        return [x for x in (_value(i) for i in v) if x is not None]
    return v


def _as_list(v: Any) -> list[Any]:
    """``v`` as a list both stores hold as a list: of one type, anything but a plain value as its JSON text."""
    items = v if isinstance(v, list) else [v]
    return [x if isinstance(x, str) else json.dumps(x, sort_keys=True) for x in items] if is_json_encoded(items) else items


def key_property(label: str, rows: list[dict[str, Any]]) -> str | None:
    """The property that names a node of ``label`` (the rule in the module docstring), or ``None``."""
    props = {k for r in rows for k in r}
    low = label[:1].lower() + label[1:]
    for k in ("name", "title", f"{low}Name", f"{low}_name"):
        if k in props:
            return k
    for k in sorted(p for p in props if p.lower().endswith("name")):
        vals = [r[k] for r in rows if k in r]
        if all(isinstance(v, str) for v in vals) and len(set(vals)) >= OWN_NAME_SHARE * len(rows):
            return k
    return natural_key(rows)


def natural_key(rows: list[dict[str, Any]]) -> str | None:
    """A property every row has, with a different short value on each: text before whole numbers."""
    if len(rows) < 2:
        return None
    for kind in (str, int):
        for k in sorted(set.intersection(*(set(r) for r in rows))):
            vals = [r[k] for r in rows]
            if all(type(v) is kind and len(str(v)) <= NAME_CHARS for v in vals) and len(set(vals)) == len(vals):
                return k
    return None


UNLABELLED = "Unlabelled"


def _free(name: str, taken: Iterable[str]) -> str:
    """``name``, or ``name2``, ``name3``, ... when the graph has it already, however it is written."""
    used = {safe_name(t).lower() for t in taken}
    return next(n for i in itertools.count(1) if (n := name if i == 1 else f"{name}{i}").lower() not in used)


def _give_kind_to_unlabelled(nodes: list[SourceNode], links: list[SourceLink]) -> tuple[list[SourceNode], dict[str, Any]]:
    """The nodes with a kind on each, and what the notes say of those that had none."""
    bare = [n for n in nodes if not n.labels]
    if not bare:
        return nodes, {}
    linked = {k for e in links for k in (e.source, e.target)}
    kind = _free(UNLABELLED, (x for n in nodes for x in n.labels))
    out = [n if n.labels else replace(n, labels=(kind,)) for n in nodes if n.labels or n.properties or n.key in linked]
    if not out:
        raise SourceError("the source has no nodes that say anything")
    left = len(nodes) - len(out)
    return out, {"unlabelled": {"kind": kind, "kept": len(bare) - left, "empty_left_out": left}}


OTHER_LABELS = "other_labels"
#: A label on this share of the nodes may hide the real kinds: the notes say so, for a person to look.
NEARLY_ALL = 0.9


def _choose_kinds(nodes: list[SourceNode]) -> tuple[list[SourceNode], dict[str, Any]]:
    """The nodes with their kind as the first label, and what the notes say when any had a choice."""
    if all(len(n.labels) < 2 for n in nodes):
        return nodes, {}
    own = [tuple(x for x in n.labels if not x.startswith("_")) for n in nodes]
    carried = Counter(x for labels in own for x in set(labels))
    total = sum(1 for labels in own if labels)
    out = []
    for n, labels in zip(nodes, own, strict=True):
        told = [x for x in labels if carried[x] < total] or list(labels)
        kind = min(told, key=lambda x: (-carried[x], x), default=None)
        # a node with nothing but a tool's labels keeps them, and is left out as a tool's node
        out.append(n if kind is None else replace(n, labels=(kind, *sorted(set(labels) - {kind}))))
    kinds = Counter(n.labels[0] for n in out if n.labels and not n.labels[0].startswith("_"))
    others = Counter(x for n in out if n.labels and not n.labels[0].startswith("_") for x in n.labels[1:])
    wide = {x: c for x, c in sorted(carried.items()) if c >= NEARLY_ALL * total}
    return out, {"several_labels": {"kinds": dict(sorted(kinds.items())), "other_labels": dict(sorted(others.items())),
                                    "on_nearly_every_node": wide}}


def normalise(src: SourceGraph) -> Canonical:
    """The canonical records of ``src``, by the rules in the module docstring."""
    if not src.nodes:
        raise SourceError("the source has no nodes")
    if len({n.key for n in src.nodes}) != len(src.nodes):
        raise SourceError("two nodes share a source key")
    chosen, several = (src.nodes, {}) if src.kinds_stated else _choose_kinds(src.nodes)
    skipped = Counter(n.labels[0] for n in chosen if n.labels and n.labels[0].startswith("_"))
    nodes = [n for n in chosen if not (n.labels and n.labels[0].startswith("_"))]
    nodes, unlabelled = _give_kind_to_unlabelled(nodes, src.links)
    held = {n.key for n in nodes}
    known = {n.key for n in src.nodes}
    lost = [k for k in src.links if k.source not in known or k.target not in known]
    if lost:
        raise SourceError(f"{len(lost)} links point at a node the source does not have")
    links = [k for k in src.links if k.source in held and k.target in held]

    labels = _rename((x for n in nodes for x in n.labels), "label")
    types = _rename((k.type for k in links), "link type")
    by_upper: dict[str, str] = {}
    for t in types.values():
        from utils.graph_loader.stores.gremlin import gremlin_edge_label

        up = gremlin_edge_label(t)
        if up in by_upper:
            raise SourceError(f"link types {by_upper[up]!r} and {t!r} are both stored as {up!r} in Gremlin")
        by_upper[up] = t
    props = {lab: _rename((p for n in nodes if n.labels[0] == lab for p in n.properties), f"{lab} property", RESERVED)
             for lab in sorted({n.labels[0] for n in nodes})}
    eprops = {t: _rename((p for k in links if k.type == t for p in k.properties), f"{t} property", RESERVED)
              for t in types}

    others = _free(OTHER_LABELS, (p for m in props.values() for p in m.values())) if several else None
    if others:
        several["several_labels"]["property"] = others

    dropped: Counter[str] = Counter()
    clean: dict[str, dict[str, Any]] = {}
    for n in nodes:
        out = {}
        for p, v in n.properties.items():
            val = _value(v)
            if val is None:
                if v is not None:
                    dropped[f"{n.labels[0]}.{p}"] += 1
                continue
            out[props[n.labels[0]][p]] = val
        clean[n.key] = out
    rows: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for n in nodes:
        rows[n.labels[0]].append(clean[n.key])
    keys = {lab: key_property(labels[lab], rows[lab]) for lab in props}

    forms: dict[tuple[str, str], set[str]] = defaultdict(set)
    for n in nodes:
        for p, v in clean[n.key].items():
            if v != []:
                forms[n.labels[0], p].add("one" if not isinstance(v, list) else "text" if is_json_encoded(v) else "list")
    lists = {k for k, f in forms.items() if len(f) > 1}
    mixed: set[tuple[str, str]] = set()
    changed: set[str] = set()
    inner: set[tuple[tuple[str, str], str]] = set()

    order = sorted(nodes, key=lambda n: (n.labels[0], n.key))
    public = [n.public_id for n in order if n.public_id is not None]
    if len(set(public)) != len(public) or any(not _PUBLIC.match(p) for p in public):
        raise SourceError("the public ids are not all different, or not all short words")
    ids = {n.key: n.public_id or f"NODE-{i}" for i, n in enumerate(order, 1)}
    recs = []
    for n in order:
        p = dict(clean[n.key])
        k = keys[n.labels[0]]
        name = p.get(k) if k else None
        if k == "name":
            p.pop("name", None)
        for q in p:
            if (n.labels[0], q) in lists and p[q] != (new := _as_list(p[q])):
                if is_json_encoded(p[q] if isinstance(p[q], list) else [p[q]]):
                    inner.add(((n.labels[0], q), n.key))
                p[q] = new
                mixed.add((n.labels[0], q))
                changed.add(n.key)
        own = [labels[x] for x in n.labels]
        if others and n.labels[1:]:
            p[others] = list(n.labels[1:])
        recs.append({"id": ids[n.key], "label": own[0], "labels": own,
                     "name": ids[n.key] if name in (None, "", []) else str(name), "properties": p})
    edges = []
    for lk in links:
        p = {eprops[lk.type][k]: val for k, v in lk.properties.items() if (val := _value(v)) is not None}
        edges.append({"type": types[lk.type], "source_id": ids[lk.source], "target_id": ids[lk.target], "properties": p,
                      "_order": (types[lk.type], ids[lk.source], ids[lk.target], json.dumps(p, sort_keys=True), lk.key)})
    edges.sort(key=lambda e: e["_order"])
    for i, e in enumerate(edges, 1):
        del e["_order"]
        e["id"] = f"LINK-{i}"
    renamed = {f"{w}": {a: b for a, b in m.items() if a != b} for w, m in
               (("labels", labels), ("link_types", types), *((f"{lab} properties", m) for lab, m in props.items()),
                *((f"{t} properties", m) for t, m in eprops.items()))}
    notes = {"renamed": {k: v for k, v in renamed.items() if v}, "tool_labels_left_out": dict(skipped),
             "links_left_out_with_them": len(src.links) - len(links), "values_dropped": dict(sorted(dropped.items())),
             **unlabelled, **several}
    if mixed:
        notes["made_lists"] = {"properties": len(mixed), "entities": len(changed)}
    if inner:       # not the source's form any more: a list inside a list is now a text inside it
        notes["made_lists"]["inner_parts_now_json_text"] = {"properties": len({k for k, _ in inner}),
                                                            "entities": len({e for _, e in inner})}
    return Canonical(recs, edges, {ids[k]: k for k in ids}, {labels[lab]: k for lab, k in keys.items()}, notes)


def counts_of(nodes: list[dict[str, Any]], links: list[dict[str, Any]]) -> dict[str, Any]:
    return {"nodes": len(nodes), "relationships": len(links),
            "nodes_by_label": dict(sorted(Counter(n["label"] for n in nodes).items())),
            "relationships_by_type": dict(sorted(Counter(e["type"] for e in links).items()))}


def write_canonical(graph: Canonical, data_dir: str | Path, dataset: str) -> Path:
    """Write ``<data_dir>/graphs/<dataset>/{canonical,exports}``; returns the canonical folder.

    The same graph gives the same bytes: nothing written here holds a time or a host.
    """
    if not DATASET.match(dataset):
        raise SourceError(f"a graph's name is lower-case letters, digits and hyphens: {dataset!r}")
    root = Path(data_dir) / "graphs" / dataset
    canon = root / "canonical"
    nodes = sorted(graph.nodes, key=lambda n: n["id"])
    links = sorted(graph.links, key=lambda e: (e["type"], e["source_id"], e["target_id"], e["id"]))
    label_of = {n["id"]: n["label"] for n in nodes}
    patterns = sorted({(label_of[e["source_id"]], e["type"], label_of[e["target_id"]]) for e in links})
    labels = sorted({n["label"] for n in nodes})
    write_jsonl(canon / "nodes.jsonl", nodes)
    write_jsonl(canon / "relationships.jsonl", links)
    write_json(canon / "schema.json", {
        "schema_version": "1.0", "dataset": dataset, "node_labels": labels,
        "relationship_types": sorted({e["type"] for e in links}),
        "relationship_endpoints": [{"source": s, "type": t, "target": o} for s, t, o in patterns]})
    write_json(canon / "source-ids.json", graph.source_ids)
    neo = export_neo4j_csv_artifacts(nodes, links, root / "exports" / "neo4j", dataset=dataset)
    cons = root / "exports" / "neo4j" / "constraints.cypher"
    write_text(cons, "".join(f"CREATE CONSTRAINT {lab}_id_unique IF NOT EXISTS FOR (n:{lab}) REQUIRE n.id IS UNIQUE;\n"
                             for lab in labels))
    gre = export_gremlin_artifacts(nodes, links, root / "exports" / "gremlin")
    files = {"canonical": {"nodes_jsonl": canon / "nodes.jsonl", "relationships_jsonl": canon / "relationships.jsonl",
                           "schema_json": canon / "schema.json"},
             "neo4j": {"nodes_csv": neo["nodes"], "relationships_csv": neo["relationships"], "constraints_cypher": cons},
             "gremlin": {"nodes_jsonl": gre["nodes"], "relationships_jsonl": gre["relationships"]}}
    text = {k: {n: Path(p).as_posix() for n, p in v.items()} for k, v in files.items()}
    hashes = {**{n: file_sha256(Path(p)) for n, p in files["canonical"].items()},
              **{f"{b}_{n}": file_sha256(Path(p)) for b in ("neo4j", "gremlin") for n, p in files[b].items()}}
    write_json(canon / "manifest.json", {
        "schema_version": "1.0", "dataset": dataset, "counts": counts_of(nodes, links), "canonical": text["canonical"],
        "exports": {b: text[b] for b in ("neo4j", "gremlin")}, "hashes": hashes, "keys": graph.keys,
        "notes": graph.notes})
    return canon


def stored_view(properties: dict[str, Any]) -> dict[str, Any]:
    """The properties of one record as both stores should hold them."""
    return stored_properties(properties)


__all__ = ["Canonical", "RESERVED", "SourceError", "SourceGraph", "SourceLink", "SourceNode", "counts_of",
           "key_property", "normalise", "safe_name", "stored_view", "write_canonical"]
