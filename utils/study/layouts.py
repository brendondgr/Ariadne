#!/usr/bin/env python3
"""ATT&CK and CAPEC together, laid out in three ways, for Phase G of Era 2 Step 15. Ariadne answers in all of them; in two
of them a model that writes its own queries answers too (:data:`CROSS_WAYS`).

=================  =======================================================  =====================================
layout             stores                                                   session
=================  =======================================================  =====================================
two-engines        ATT&CK on Neo4j, CAPEC on Gremlin                        :func:`utils.agent.agent.open_graphs_session`
two-databases      ATT&CK on Neo4j, CAPEC on another Neo4j                  the same
one-database       both on one Neo4j                                        :func:`utils.agent.agent.open_session`
=================  =======================================================  =====================================

**The join.** Two graphs are joined by the declared key: a CAPEC taxonomy entry of the taxonomy ATTACK holds the number of an
ATT&CK technique, and the tool ``join`` carries a set over by that value. In one database the agent has no such tool, so the
same pairs are links there: ``(TaxonomyEntry)-[:SAME_AS]->(Technique or SubTechnique)``. They are worked out from the same
declaration (:mod:`utils.planner.join_keys`) and nothing else is added, renamed or left out. Going over is one call in every layout.

The graph of the older experiment (``utils/kg_builder/merge.py``) isn't used: it writes an identifier into CAPEC's entries
that ATT&CK's entries have too, so that two entries answer to one identifier, and it has no link between them.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from utils.agent.catalog import CardModel, Catalog, LabelModel, RelationModel, RelationOption

LAYOUTS = {"two-engines": {"attack": "neo4j", "capec": "gremlin"}, "two-databases": {"attack": "neo4j", "capec": "neo4j"},
           "one-database": {"attack-capec": "neo4j"}}
#: The ways of answering over both graphs, and the layout of each. A free way has the free ways' look-ups, checks and prompt
#: (:mod:`utils.study.ways`), and its queries may use the entries of earlier results.
CROSS_WAYS = {"free-two-engines": "two-engines", "two-engines": "two-engines", "free-one-database": "one-database", "one-database": "one-database",
              "two-databases": "two-databases"}
#: What ``run --cross`` asks unless it is told otherwise: the model and Ariadne, apart and together.
FOUR = ("free-two-engines", "two-engines", "free-one-database", "one-database")
SOURCES = ("attack", "capec")
MERGED = "attack-capec"
SAME = "SAME_AS"
#: The second sentence says what the tool ``join`` says when it is given a set that carries no key.
GLOSS = ("The entry of ATT&CK that a CAPEC taxonomy entry stands for: the same technique, recorded in both catalogs. "
         "To go from an AttackPattern to ATT&CK, expand to TaxonomyEntry over MAPS_TO first, then over SAME_AS.")


def pairs(nodes: dict[str, list[dict[str, Any]]]) -> list[tuple[str, str]]:
    """``(taxonomy entry, technique)`` for each value of the declared key that both graphs hold, by their stored ids."""
    from utils.planner.join_keys import value_keys_between

    key = value_keys_between("capec", "attack")[0]

    def by_value(dataset: str) -> dict[str, list[str]]:
        end, out = key.endpoint_for(dataset), {}
        assert end is not None
        for n in nodes[dataset]:
            props = n.get("properties") or {}
            v = props.get(end.property)
            if n["label"] in end.labels and v not in (None, "") and all(str(props.get(p)) == want for p, want in end.where):
                out.setdefault(str(v).removeprefix(end.prefix) if end.prefix else str(v), []).append(str(n["id"]))
        return out

    here, there = by_value("capec"), by_value("attack")
    return sorted((a, b) for v in here.keys() & there.keys() for a in here[v] for b in there[v])


def merged_records(read: dict[str, tuple[list[dict[str, Any]], list[dict[str, Any]]]]) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Every entry and link of both graphs as they are, and the links that say what the join says."""
    nodes = [n for d in SOURCES for n in read[d][0]]
    if len({n["id"] for n in nodes}) != len(nodes):
        raise ValueError("an identifier stands in both graphs")
    links = [x for d in SOURCES for x in read[d][1]]
    links += [{"id": f"{SAME}:{a}->{b}", "properties": {}, "source_id": a, "target_id": b, "type": SAME}
              for a, b in pairs({d: read[d][0] for d in SOURCES})]
    return nodes, links


def merged_catalog(attack: Catalog, capec: Catalog) -> Catalog:
    """The two cards as one: every kind, link, reading and property of both, and the link that stands for the join. A kind
    that both have (Mitigation) keeps both descriptions."""
    a, c = attack.model, capec.model
    if set(a.relations) & set(c.relations):
        raise ValueError("a link name stands on both cards")
    labels: dict[str, LabelModel] = {}
    for name in sorted({*a.labels, *c.labels}):
        both = [m.labels[name] for m in (a, c) if name in m.labels]
        props: dict[str, Any] = {}
        for x in both:
            props = {**x.properties, **props}
        labels[name] = LabelModel(name, " / ".join(dict.fromkeys(x.gloss for x in both if x.gloss)), both[0].key, dict(sorted(props.items())),
                                  [o for x in both for o in x.options])
    kinds = ("SubTechnique", "Technique")
    for k in kinds:
        labels["TaxonomyEntry"].options.append(RelationOption("TaxonomyEntry", SAME, "out", k, f"the {k} of ATT&CK that this taxonomy entry stands for; an AttackPattern reaches the taxonomy entry over MAPS_TO",
                                                              "study", False))
        labels[k].options.append(RelationOption(k, SAME, "in", "TaxonomyEntry", f"the CAPEC taxonomy entry that stands for this {k}", "study", False))
    for x in labels.values():
        x.options.sort(key=lambda o: (o.relation, o.direction, o.target))
    rels = {**a.relations, **{r: RelationModel(r, m.gloss, m.aliases, m.patterns, m.properties, r) for r, m in c.relations.items()},
            SAME: RelationModel(SAME, GLOSS, ("stands for", "same technique as"), tuple(("TaxonomyEntry", k) for k in kinds), {}, SAME)}
    return Catalog(CardModel(MERGED, a.source_format, "neo4j", labels, dict(sorted(rels.items())), max(a.max_depth, c.max_depth),
                             a.direction_source, None))


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    with path.open(encoding="utf-8") as fh:
        return [json.loads(x) for x in fh if x.strip()]


def as_one_entry(entries: Any, twins: list[tuple[str, str]]) -> Any:
    """For the scorer: a taxonomy entry and the technique it stands for are one entry, in whichever layout and whichever
    of the two a run cites."""
    to = dict(twins)
    entries.by_id = {k: to.get(v, v) for k, v in entries.by_id.items()}
    for index in (entries.by_name, entries.by_text):
        for k, held in index.items():
            index[k] = {to.get(i, i) for i in held}
    return entries


class Cross:
    """Both graphs in every layout: their cards, their open stores, and a session for one run."""

    name = MERGED

    def __init__(self, graphs: dict[str, Any], data: Path) -> None:
        """``graphs``: ``attack`` and ``capec`` as the runner opens them, and the merged one under :data:`MERGED`."""
        self.graphs, self.data = graphs, data
        self.catalogs = {**{d: graphs[d].catalogs for d in SOURCES},
                         MERGED: {"neo4j": merged_catalog(graphs["attack"].catalogs["neo4j"], graphs["capec"].catalogs["neo4j"])}}
        self.stores = self

    def backend(self, dataset: str, b: str) -> Any:
        from utils.agent.tools import backend_for

        return backend_for(self.catalogs[dataset][b], self.graphs[dataset].stores._client(b))

    def asked(self, way: str) -> Any:
        """The graphs a request of this layout names."""
        names = list(LAYOUTS[CROSS_WAYS[way]])
        return names if len(names) > 1 else names[0]

    def open(self, way: str, log_file: Path, rid: str, *, judge: Any, question: str) -> tuple[Any, Any, Any]:
        """``(session, tables, close)``: Ariadne's own sessions and settings, or a free way with the results of its queries."""
        from utils.agent.agent import open_graphs_session, open_session
        from utils.agent.handles import HandleStore

        at = LAYOUTS[CROSS_WAYS[way]]
        if way.startswith("free-"):
            from utils.study.ways import open_free_graphs, open_way

            if len(at) > 1:
                return open_free_graphs({d: self.catalogs[d][b] for d, b in at.items()}, {d: self.backend(d, b) for d, b in at.items()}, log_file, rid,
                                        judge=judge, question=question)
            handles = HandleStore(log_file, rid)
            session, tables = open_way("free-cypher", self.catalogs[MERGED]["neo4j"], self.backend(MERGED, "neo4j"), handles, judge=judge,
                                       question=question, lists=True)
            return session, tables, handles.close
        if len(at) > 1:
            session, _, close = open_graphs_session({d: self.catalogs[d][b] for d, b in at.items()}, {d: self.backend(d, b) for d, b in at.items()},
                                                    log_file, rid, judge=judge, question=question)
            return session, None, close
        handles = HandleStore(log_file, rid)
        session, _ = open_session(self.catalogs[MERGED]["neo4j"], self.backend(MERGED, "neo4j"), handles, judge=judge, question=question)
        return session, None, handles.close

    def counts(self) -> dict[str, int]:
        return {f"{d}.{b}": self.graphs[d].stores.count(b) for d, b in (("attack", "neo4j"), ("capec", "gremlin"), ("capec", "neo4j"), (MERGED, "neo4j"))}

    @staticmethod
    def same(n: dict[str, int]) -> bool:
        return bool(n["attack.neo4j"]) and n["capec.gremlin"] == n["capec.neo4j"] and n["attack.neo4j"] + n["capec.neo4j"] == n[f"{MERGED}.neo4j"]

    def close(self) -> None:
        for g in self.graphs.values():
            g.stores.close()


__all__ = ["CROSS_WAYS", "FOUR", "Cross", "LAYOUTS", "MERGED", "SAME", "as_one_entry", "merged_catalog", "merged_records", "pairs"]
