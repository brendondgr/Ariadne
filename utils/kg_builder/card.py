#!/usr/bin/env python3
"""A source card from canonical files alone, for any graph (Era 2, Step 14).

Everything on the card is read from the data: labels, link types, which labels each link type joins,
properties and their types. There are no written descriptions; a label or link is known by its name.
ATT&CK's and CAPEC's cards have their own builders (:mod:`utils.kg_builder.registry`).
"""

from __future__ import annotations

import json
import re
from collections import defaultdict
from pathlib import Path
from typing import Any

from .external import stored_view
from .io import file_sha256, read_jsonl

_DATE = re.compile(r"^-?\d{4,}-\d{2}-\d{2}$")
_DATETIME = re.compile(r"^-?\d{4,}-\d{2}-\d{2}T\d{2}:\d{2}")
_EXAMPLE = 80


def value_type(values: list[Any]) -> str:
    """The card type of a property, from every value it has in the graph."""
    kinds = {type(v) for v in values}
    if kinds == {bool}:
        return "boolean"
    if kinds == {int}:
        return "integer"
    if kinds <= {int, float}:
        return "number"
    if list in kinds:
        return "array" if kinds == {list} else "string"
    if kinds == {str}:
        if all(_DATE.match(v) for v in values):
            return "date"
        if all(_DATETIME.match(v) for v in values):
            return "datetime"
    return "string"


def _example(values: list[Any]) -> Any:
    v = min(values, key=lambda x: json.dumps(x, sort_keys=True))
    if isinstance(v, str) and len(v) > _EXAMPLE:
        return v[:_EXAMPLE] + "…"
    return v[:3] if isinstance(v, list) else v


def build_card(canonical_dir: str | Path, *, runtime_backend: str = "neo4j") -> dict[str, Any]:
    """The card of the graph in ``canonical_dir``."""
    canon = Path(canonical_dir)
    manifest = json.loads((canon / "manifest.json").read_text(encoding="utf-8"))
    dataset = manifest["dataset"]
    values: dict[str, dict[str, list[Any]]] = defaultdict(lambda: defaultdict(list))
    total: dict[str, int] = defaultdict(int)
    label_of: dict[str, str] = {}
    for n in read_jsonl(canon / "nodes.jsonl"):
        lab = n["label"]
        label_of[n["id"]] = lab
        total[lab] += 1
        values[lab]["id"].append(n["id"])
        if n.get("name") is not None:
            values[lab]["name"].append(n["name"])
        for k, v in stored_view(n["properties"]).items():
            values[lab][k].append(v)
    patterns: dict[str, set[tuple[str, str]]] = defaultdict(set)
    for e in read_jsonl(canon / "relationships.jsonl"):
        patterns[e["type"]].add((label_of[e["source_id"]], label_of[e["target_id"]]))
    return {
        "schema_version": "1.0", "dataset": dataset, "runtime_backend": runtime_backend,
        "canonical_dir": canon.as_posix(), "canonical_manifest": (canon / "manifest.json").as_posix(),
        "exports": manifest["exports"], "endpoints": {"neo4j": "", "gremlin": ""},
        "node_labels": sorted(total), "relationship_types": sorted(patterns),
        "node_properties": {lab: {k: {"type": value_type(vs), "optional": len(vs) < total[lab], "example": _example(vs)}
                                  for k, vs in sorted(values[lab].items())} for lab in sorted(total)},
        "safety": {"allowed_edge_patterns": {t: [list(p) for p in sorted(ps)] for t, ps in sorted(patterns.items())}},
        "identity": {"join_key": ["id"], "unique_backstop": "id"},
        "provenance": {"id_property": "id", "generated_from": file_sha256(canon / "manifest.json")},
        "entity_descriptions": {},
        "audience": "general",      # the question generator's wording: this graph is not about cybersecurity
    }


__all__ = ["build_card", "value_type"]
