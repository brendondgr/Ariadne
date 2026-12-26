#!/usr/bin/env python3
"""Probe questions for one graph: 60 with known answers, from the half of the graph kept for probes.

The generator is Step 6's (:mod:`utils.specialists.evalset.card_generator`), unchanged. This module
chooses what it may use and which of its questions are kept:

* **only the ``tuning`` half** of the nodes is ever an anchor. The other half is Step 15's: it is
  passed to the generator as excluded, so no question about it is written;
* link kinds are drawn evenly, one link type after another;
* a question that names its entity, or rewords its name, is kept only if the entity has a name of its own
  (not its id) and, for the exact name, no other node has it.
"""

from __future__ import annotations

import random
import re
from collections import Counter, defaultdict
from collections.abc import Callable
from typing import Any

from utils.kg_builder.source.property_graph import FROM_LINK, OBJECT_LABEL, OBJECT_TYPE, TO_LINK
from utils.specialists.evalset import card_generator as CG

SEED = 20261226
PER_TIER = 8
TIERS = ("identifier", "name", "reworded_name", "synonym_relation", "paraphrased_schema")
EXITS = {"insufficient": 8, "out_of_coverage": 6, "ambiguous": 6}
#: Drawn before the per-tier choice, so a dropped wording leaves something to choose from.
DRAWS = 2 * PER_TIER
_WORD = re.compile(r"[a-z0-9]+")


class _Drawn:
    """A schema registry that offers only the drawn link kinds."""

    def __init__(self, registry: Any, slots: set[tuple[str, str, str, str]]) -> None:
        self._registry, self._slots = registry, slots

    def label_facets(self, label: str, dataset: str | None = None) -> list[Any]:
        return [f for f in self._registry.label_facets(label, dataset=dataset)
                if (label, f.rel_type, f.direction, f.neighbour_label) in self._slots]


def draw_slots(card: dict[str, Any], registry: Any, n: int = DRAWS, seed: int = SEED) -> list[CG.Slot]:
    """``n`` link kinds, taken one link type after another so that no type crowds out the rest."""
    rng = random.Random(f"{seed}|{card['dataset']}|slots")
    by: dict[str, list[CG.Slot]] = defaultdict(list)
    for s in CG.card_slots(card, registry):
        by[s.rel].append(s)
    for v in by.values():
        rng.shuffle(v)
    order = sorted(by)
    rng.shuffle(order)
    out: list[CG.Slot] = []
    while len(out) < n and any(by.values()):
        for r in order:
            if by[r] and len(out) < n:
                out.append(by[r].pop())
    return out


def rare_words(names: list[str]) -> Callable[[str], bool]:
    """Is a word in at most 1% of the graph's names (and at least allowed to be in one)?"""
    df = Counter(w for n in names for w in set(_WORD.findall(n.lower())))
    top = max(1.0, 0.01 * len(names))
    return lambda w: df.get(w.lower(), 0) <= top


def make(card: dict[str, Any], registry: Any, backend: Any, writer: CG.Writer, nodes: list[dict[str, Any]], *,
         split_as: str | None = None, workers: int = 16) -> dict[str, Any]:
    """The probes of one graph, and what could not be made."""
    ds = card["dataset"]
    reserved = frozenset(n["id"] for n in nodes if CG.split_of(split_as or ds, n["id"]) == "heldout")
    names = Counter(str(n["name"]).strip().lower() for n in nodes if n.get("name"))
    name_of = {n["id"]: str(n.get("name") or "").strip().lower() for n in nodes}
    slots = draw_slots(card, registry)
    if not slots:
        raise ValueError(f"{ds} has no links to ask about")
    cfg = CG.GenConfig(seed=SEED, anchors_per_slot=max(1, -(-DRAWS // len(slots))), exclude=reserved, workers=workers,
                       **{k: 2 * v for k, v in EXITS.items()})
    drawn = {(s.label, s.rel, s.direction, s.target) for s in slots}
    got = CG.generate(card, _Drawn(registry, drawn), backend, writer, cfg, rare=rare_words(list(names)))

    pools: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for q in got.questions:
        cg = q["card_gen"]
        if CG.anchors_of(q) & reserved:
            raise RuntimeError(f"{q['id']} uses a node kept for Step 15")
        if cg["kind"] != "answerable":
            pools[cg["kind"]].append(q)
        elif cg["tier"] in ("name", "reworded_name") and name_of[cg["anchor"]] == cg["anchor"].lower():
            continue
        elif cg["tier"] != "name" or names[name_of[cg["anchor"]]] == 1:
            pools[cg["tier"]].append(q)
    rng = random.Random(f"{SEED}|{ds}|choice")
    want = {**{t: PER_TIER for t in TIERS}, **EXITS}
    kept: list[dict[str, Any]] = []
    for kind, n in want.items():
        pool = sorted(pools[kind], key=lambda q: q["id"])
        rng.shuffle(pool)
        kept += pool[:n]
    made = Counter(q["card_gen"]["tier"] if q["card_gen"]["kind"] == "answerable" else q["card_gen"]["kind"]
                   for q in kept)
    return {"questions": kept, "made": dict(made), "short": {k: n - made[k] for k, n in want.items() if made[k] < n},
            "answerable": sum(made[t] for t in TIERS), "reserved_nodes": len(reserved), "dropped": dict(got.dropped),
            "notes": got.notes, "link_kinds": [s.key() for s in slots]}


def items_of(questions: list[dict[str, Any]], dataset: str) -> list[dict[str, Any]]:
    """The questions as the rows Step 11's runner and scorer take."""
    from scripts.era2_step11 import norm

    out = []
    for q in questions:
        cg = q["card_gen"]
        gold = sorted({norm(g) for g in cg["gold_ids"]})
        part = f"answerable:{cg['tier']}" if cg["kind"] == "answerable" else f"exit:{cg['kind']}"
        out.append({"id": q["id"], "part": part, "d_tier": part, "question": q["question"], "graphs": [dataset],
                    "gold_kind": "set", "expected": gold, "gold_cov": gold, "anchor_id": cg.get("anchor"),
                    "property_read": False, "exit_kind": None if cg["kind"] == "answerable" else cg["kind"]})
    return out


def known_answers_again(questions: list[dict[str, Any]], backend: Any) -> list[str]:
    """P5: fetch each known answer a second way (paged by id). Returns the ids that disagree."""
    from utils.agent.exact import SetSpec, fetch

    bad = []
    for q in questions:
        cg = q["card_gen"]
        if cg["kind"] not in ("answerable", "insufficient"):
            continue
        s = cg["slot"]
        got = fetch(backend, SetSpec((cg["anchor_storage"],), s["rel"], s["direction"], s["target"], s["label"]),
                    mode="keyset", page_size=50)
        if got.ids != sorted(cg["gold_ids"]):
            bad.append(q["id"])
    return bad


def hops(slot: dict[str, Any], as_objects: frozenset[str]) -> list[tuple[str, dict[str, Any]]]:
    """The calls that follow one link. A link type in ``as_objects`` is a node of its own in this graph:
    go to those nodes, keep the ones of that type, and go on to the other end."""
    if slot["rel"] not in as_objects:
        return [("expand", {"relation": slot["rel"], "direction": slot["direction"], "to_label": slot["target"]})]
    near, far = (FROM_LINK, TO_LINK) if slot["direction"] == "out" else (TO_LINK, FROM_LINK)
    return [("expand", {"relation": near, "direction": "in", "to_label": OBJECT_LABEL}),
            ("filter", {"property": OBJECT_TYPE, "op": "=", "value": slot["rel"]}),
            ("expand", {"relation": far, "direction": "out", "to_label": slot["target"]})]


def scripted(questions: list[dict[str, Any]], catalog: Any, backend: Any, log_path: Any, *,
             as_objects: frozenset[str] = frozenset()) -> dict[str, list[str]]:
    """P6: each answerable probe through the real tools, with no model: find the entity, follow the link.

    Returns ``{question id: ids}``; a refused call gives ``["refused: ..."]``, which never equals an answer.
    """
    from utils.agent.handles import HandleStore
    from utils.agent.tools import Tools

    out: dict[str, list[str]] = {}
    for q in questions:
        cg = q["card_gen"]
        if cg["kind"] != "answerable":
            continue
        store = HandleStore(log_path, q["id"])
        try:
            tools = Tools(catalog, backend, store, for_loop=True)
            res = tools.call("resolve_entity", {"text": cg["anchor"]})
            for name, args in hops(cg["slot"], as_objects):
                if not res.get("handle"):
                    break
                res = tools.call(name, {("from" if name == "expand" else "set"): res["handle"], **args})
            out[q["id"]] = sorted(store.get(res["handle"]).ids) if res.get("handle") else \
                [f"refused: {res.get('code')}: {res.get('detail')}"]
        finally:
            store.close()
    return out


__all__ = ["DRAWS", "EXITS", "PER_TIER", "SEED", "TIERS", "draw_slots", "hops", "items_of", "known_answers_again", "make",
           "rare_words", "scripted"]
