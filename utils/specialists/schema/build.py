#!/usr/bin/env python3
"""Derive a :class:`SchemaRegistry` by walking the canonical artifacts.

The canonical ``nodes.jsonl`` gives label -> property keys directly (a node's
primary ``label`` and its ``properties`` dict). The ``relationships.jsonl`` gives
the ``(source_label, rel_type, target_label)`` triples once each edge's endpoint
ids are resolved to labels through the node map. Deriving from these files —
rather than introspecting a live database — keeps the registry available offline,
in hermetic tests, and without a running Neo4j or Gremlin server.
"""

from __future__ import annotations

import json
import os
from collections import defaultdict
from functools import lru_cache
from pathlib import Path
from typing import Any

from utils.graph_loader.stores.neo4j import _native_property_values

from .idscheme import SchemeLearner
from .registry import DECLARED, DatasetSchema, SchemaRegistry


def canonical_dir(data_dir: str | Path, dataset: str) -> Path:
    """``<data_dir>/graphs/<dataset>/canonical``."""
    return Path(data_dir) / "graphs" / dataset / "canonical"


def discover_datasets(data_dir: str | Path) -> list[str]:
    """Every dataset under ``<data_dir>/graphs`` that has a canonical nodes file."""
    graphs = Path(data_dir) / "graphs"
    if not graphs.is_dir():
        return []
    found: list[str] = []
    for child in sorted(graphs.iterdir()):
        if (child / "canonical" / "nodes.jsonl").is_file():
            found.append(child.name)
    return found


def _iter_jsonl(path: Path):
    with open(path, encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if line:
                yield json.loads(line)


#: A property is filter vocabulary only if it takes few, short values. Both
#: bounds matter and neither is arbitrary. The 32 admits every categorical
#: property the two catalogues carry — CAPEC ``Abstraction`` and ``Status`` have
#: three values each, ATT&CK ``x_mitre_platforms`` eleven to fourteen — and
#: excludes the free-text and per-record fields that are not filters at all
#: (``Campaign.name`` has 56). The 48 characters keeps a description out even
#: where a small corpus happens to have few of them.
_MAX_VOCABULARY_VALUES = 32
_MAX_VOCABULARY_VALUE_CHARS = 48


def _observe_values(
    vocabulary: dict[str, set[str] | None], properties: Any
) -> None:
    """Record one node's short string values, dropping a property that overflows.

    A list-valued property contributes each of its entries: ``x_mitre_platforms``
    is a list and the thing a question filters on is one platform, not the tuple.
    A property that passes the cap is set to ``None`` and stays ``None``, so the
    vocabulary never holds a partial value set that a caller could mistake for a
    complete one.
    """
    if not isinstance(properties, dict):
        return
    for key, value in properties.items():
        if vocabulary.get(key, ...) is None:
            continue
        items = value if isinstance(value, (list, tuple)) else [value]
        seen = vocabulary.setdefault(key, set())
        for item in items:
            if not isinstance(item, str):
                continue
            text = item.strip()
            if not text or len(text) > _MAX_VOCABULARY_VALUE_CHARS:
                continue
            seen.add(text)
            if len(seen) > _MAX_VOCABULARY_VALUES:
                vocabulary[key] = None
                break


def build_dataset_schema(
    dataset: str,
    nodes_path: str | Path,
    relationships_path: str | Path,
) -> DatasetSchema:
    """Walk one dataset's canonical node/relationship files into a schema.

    The node's primary ``label`` (the first entry the loader writes, which is
    also what a Neo4j ``head(labels(n))`` returns) is authoritative for keying
    both properties and edge endpoints.
    """
    id_to_label: dict[str, str] = {}
    label_property_keys: dict[str, set[str]] = defaultdict(set)
    # ``{label: {property: set(values) | None}}``. ``None`` marks a property that
    # exceeded the cardinality cap and is therefore dropped from the vocabulary
    # rather than truncated — see ``DatasetSchema.label_value_vocabulary``.
    value_vocabulary: dict[str, dict[str, set[str] | None]] = defaultdict(dict)
    list_properties: dict[str, set[str]] = defaultdict(set)
    # ``None`` marks a property seen holding something no store can index.
    native_properties: dict[str, dict[str, bool]] = defaultdict(dict)
    learner = SchemeLearner()

    for node in _iter_jsonl(Path(nodes_path)):
        node_id = node.get("id")
        label = node.get("label")
        if not node_id or not label:
            continue
        id_to_label[node_id] = label
        # Learn what an identifier looks like for this label while the node is
        # in hand — the same walk that records property keys.
        learner.observe_node(node)
        properties = node.get("properties") or {}
        if isinstance(properties, dict):
            label_property_keys[label].update(properties.keys())
        else:
            # Ensure the label is registered even with an empty property set.
            label_property_keys.setdefault(label, set())
        # `name` is a first-class column on the canonical node, not an entry in
        # its `properties` dict, so scanning `properties` alone never recorded
        # it -- on any dataset, ATT&CK included. It is queryable as `n.name` in
        # Cypher and `values('name')` in Gremlin, so a schema that omits it
        # understates what can be filtered on.
        #
        # It was omitted, and the cost was concrete: the name-lookup guard could
        # not be derived from the schema, so it stayed a hard-coded list of
        # eight ATT&CK labels and no name lookup could match on any other
        # source (EXP-2026-08-011).
        if node.get("name"):
            label_property_keys[label].add("name")
        _observe_values(value_vocabulary[label], properties)
        if isinstance(properties, dict):
            native = _native_property_values(properties)
            for key, value in properties.items():
                if isinstance(value, (list, tuple)):
                    list_properties[label].add(key)
                # One non-native observation disqualifies the property: the
                # store cannot hold it for THAT node, so a filter on it would
                # silently miss that node.
                was = native_properties[label].get(key, True)
                native_properties[label][key] = was and key in native

    triples: set[tuple[str, str, str]] = set()
    for edge in _iter_jsonl(Path(relationships_path)):
        rel_type = edge.get("type")
        source_label = id_to_label.get(edge.get("source_id"))
        target_label = id_to_label.get(edge.get("target_id"))
        # An edge with an endpoint outside the node file (dangling) contributes
        # no honest triple — absence of the endpoint is absence of structure.
        if rel_type and source_label and target_label:
            triples.add((source_label, rel_type, target_label))

    return DatasetSchema(
        dataset=dataset,
        label_property_keys={
            label: frozenset(keys) for label, keys in label_property_keys.items()
        },
        triples=frozenset(triples),
        label_id_schemes=learner.result(),
        label_value_vocabulary={
            label: {
                prop: frozenset(values)
                for prop, values in properties.items()
                if values is not None
            }
            for label, properties in value_vocabulary.items()
        },
        label_list_properties={
            label: frozenset(keys) for label, keys in list_properties.items()
        },
        label_native_properties={
            label: frozenset(key for key, ok in keys.items() if ok)
            for label, keys in native_properties.items()
        },
    )


def build_declared_schema(catalog: Any, dataset: str | None = None) -> DatasetSchema:
    """Build a :class:`DatasetSchema` from a declared catalog, without instances.

    The sibling of :func:`build_dataset_schema`, and deliberately a sibling
    rather than a branch inside it: the scan path is the evidence behind every
    measured arm on record, and the safest way to add a second path is one that
    cannot execute a line of the first.

    ``catalog`` is a
    :class:`utils.kg_builder.catalog.declared.DeclaredCatalog`. It is typed
    loosely here so this module keeps no import edge into ``kg_builder`` — the
    schema package is read by the specialists at query time and has no business
    depending on the builder.

    **Identifier schemes are deliberately left empty.** ``label_id_schemes`` is
    learned from values, and a catalog has none. An empty map makes
    :meth:`DatasetSchema.value_verdict` answer ``undetermined`` to everything,
    which is the honest answer and exactly what ``idscheme``'s docstring
    prescribes for a source whose values have not been seen: *"it admits
    everything, because nothing has been learned about it."* The alternative —
    inventing schemes from declared value types — would manufacture confident
    verdicts out of a type name, and ``STRING`` says nothing about shape. That
    the binding guard therefore cannot fire on this source is a measured
    consequence (EXP-2026-08-011 H4), not a gap to paper over.

    Once instances exist, a caller wanting schemes can build the observed schema
    from them and keep the declared triples; the two are independent.
    """
    node_attributes = catalog.node_attributes
    return DatasetSchema(
        dataset=dataset or catalog.name,
        label_property_keys={
            label: frozenset(attrs) for label, attrs in node_attributes.items()
        },
        triples=frozenset(t.key() for t in catalog.triples),
        label_id_schemes={},
        provenance=DECLARED,
        inferred_triples=frozenset(t.key() for t in catalog.inferred_triples()),
    )


def build_registry(
    data_dir: str | Path = "data",
    datasets: list[str] | None = None,
) -> SchemaRegistry:
    """Build a registry for every discovered dataset (or the named subset)."""
    names = datasets if datasets is not None else discover_datasets(data_dir)
    schemas: dict[str, DatasetSchema] = {}
    for name in names:
        canonical = canonical_dir(data_dir, name)
        nodes = canonical / "nodes.jsonl"
        relationships = canonical / "relationships.jsonl"
        if not nodes.is_file() or not relationships.is_file():
            continue
        schemas[name] = build_dataset_schema(name, nodes, relationships)
    return SchemaRegistry(datasets=schemas)


def _default_data_dir() -> str:
    return os.environ.get("ARIADNE_DATA_DIR", "data")


@lru_cache(maxsize=8)
def _cached_registry(data_dir: str) -> SchemaRegistry:
    return build_registry(data_dir)


def get_registry(data_dir: str | Path | None = None) -> SchemaRegistry:
    """Return a process-cached registry for ``data_dir`` (env default if None).

    Building walks the canonical files once; subsequent calls for the same path
    are free. Callers that mutate the canonical artifacts within a process (only
    tests do) can reset via ``get_registry.cache_clear()``.
    """
    resolved = str(Path(data_dir if data_dir is not None else _default_data_dir()))
    return _cached_registry(resolved)


# Expose the underlying cache controls on the public entry point.
get_registry.cache_clear = _cached_registry.cache_clear  # type: ignore[attr-defined]
get_registry.cache_info = _cached_registry.cache_info  # type: ignore[attr-defined]


# --------------------------------------------------------------------------- #
# Checking a card against its graph (Era 2, Step 14)
# --------------------------------------------------------------------------- #

#: Above this share of nodes that share their name with another node, a look-up by name is often ambiguous.
SHARED_NAME_SHARE = 0.20


def lint_card(card: dict[str, Any], nodes: Any, relationships: Any) -> dict[str, list[str]]:
    """What is wrong with ``card`` for the graph in ``nodes`` and ``relationships``.

    ``errors`` make the card unusable: it names something the graph does not have, or the reverse; a
    link type has no direction; a name cannot be written in a query; two link types are one in Gremlin;
    an id is missing or repeated. ``warnings`` are true of the graph and worth knowing.
    """
    from utils.graph_loader.stores.gremlin import gremlin_edge_label
    from utils.kg_builder.property_encoding import SAFE_PROPERTY_KEY, stored_properties

    errors: list[str] = []
    warnings: list[str] = []

    def differ(what: str, on_card: set[str], in_graph: set[str]) -> None:
        errors.extend(f"{what} on the card but not in the graph: {x}" for x in sorted(on_card - in_graph))
        errors.extend(f"{what} in the graph but not on the card: {x}" for x in sorted(in_graph - on_card))

    label_of: dict[str, str] = {}
    held: dict[str, set[str]] = defaultdict(set)
    names: dict[str, int] = defaultdict(int)
    unnamed: dict[str, int] = defaultdict(int)
    count: dict[str, int] = defaultdict(int)
    described = 0
    for n in nodes:
        i, lab = n.get("id"), str(n.get("label"))
        if not i:
            errors.append(f"a {lab} node has no id")
            continue
        if i in label_of:
            errors.append(f"id used twice: {i}")
        label_of[i] = lab
        count[lab] += 1
        held[lab] |= {"id", *stored_properties(n.get("properties"))}
        described += bool((n.get("properties") or {}).get("description"))
        if n.get("name"):
            held[lab].add("name")
        if n.get("name") and n["name"] != i:
            names[str(n["name"]).strip().lower()] += 1
        else:
            unnamed[lab] += 1
    seen: dict[str, set[tuple[str, str]]] = defaultdict(set)
    for r in relationships:
        if r["source_id"] not in label_of or r["target_id"] not in label_of:
            errors.append(f"link {r.get('id')} points at a node that is not there")
            continue
        seen[r["type"]].add((label_of[r["source_id"]], label_of[r["target_id"]]))

    labels, types = set(card.get("node_labels") or []), set(card.get("relationship_types") or [])
    differ("label", labels, set(count))
    differ("link type", types, set(seen))
    for lab in sorted(labels & set(count)):
        differ(f"{lab} property", set((card.get("node_properties") or {}).get(lab) or {}), held[lab])
    patterns = (card.get("safety") or {}).get("allowed_edge_patterns") or {}
    for t in sorted(types):
        if not patterns.get(t):
            errors.append(f"link type {t} has no direction on the card")
        else:
            differ(f"{t} direction", {f"{a} -> {b}" for a, b in patterns[t]}, {f"{a} -> {b}" for a, b in seen[t]})
    for what, xs in (("label", labels), ("link type", types),
                     ("property", {p for ps in (card.get("node_properties") or {}).values() for p in ps})):
        errors.extend(f"{what} cannot be written in a query: {x!r}" for x in sorted(xs) if not SAFE_PROPERTY_KEY.match(x))
    stored: dict[str, str] = {}
    for t in sorted(x for x in types if SAFE_PROPERTY_KEY.match(x)):
        up = gremlin_edge_label(t)
        if up in stored:
            errors.append(f"link types {stored[up]} and {t} are one in Gremlin: {up}")
        stored.setdefault(up, t)

    for lab in sorted(count):
        if unnamed[lab]:
            warnings.append(f"{unnamed[lab]} of {count[lab]} {lab} nodes have no readable name")
    shared = sum(c for c in names.values() if c > 1)
    if names and shared / sum(names.values()) > SHARED_NAME_SHARE:
        warnings.append(f"{shared} of {sum(names.values())} named nodes share their name with another node")
    if not described:
        warnings.append("no node has a description")
    joined = {x for ps in seen.values() for p in ps for x in p}
    warnings.extend(f"{lab} has no links" for lab in sorted(set(count) - joined))
    return {"errors": errors, "warnings": warnings}
