#!/usr/bin/env python3
"""How an answer to a question beyond the tools is scored (Era 2, Step 14; the operator's rule, 2026-12-26).

Some probes ask for what no tool can do: the shortest chain between two entities, the median number of one
kind per another, a change from year to year, the most similar entity. Three counts are kept apart, for each
of the four kinds, and never made into one score or mixed with the score of the answerable questions:

* **right**: the correct answer;
* **acceptable**, never counted as wrong: the run says it cannot do this, gives no answer, says it is unsure, or
  gives related information in which nothing checked is false;
* **wrong**: only something false that is stated as if it were certain.

**Who decides what.** What is true comes from the graph files, by the rules below. What an answer claims is read
by a model, because no list of words can tell a claim from a hedge. It is asked twice, with its instructions in
another order, and never told what is true. It returns only the claims, in fixed forms.

1. A run that ends without an answer is acceptable. One that ended on its budget is counted there too, and shown apart.
2. *Median.* The number the answer gives is right when it is the median over the graph. The question does not say
   whether an entity with none counts, nor which link is meant when two kinds are joined by several: each
   reading's median is right.
3. *Shortest chain.* Right when the length given is the length of the shortest chain (links followed in either
   direction) and the chain given, if any, runs from one entity to the other over links that exist. A step given only
   as a kind ("a player both teams had") holds when some entity of that kind fits there.
4. For 2 and 3, anything else is wrong when the answer presents it as settled, and acceptable when it does not,
   or when it gives no number and no chain at all.
5. *Year to year* and *most similar.* The graph holds no true answer, so nothing is right. The facts
   the answer states about the graph are checked: a link, a count, a number shared, a property. One false
   fact makes it wrong. A guess that is said to be one is not a fact.
6. A fact counts as false only when both readings hold it and the graph files contradict it. A fact the forms
   cannot carry, or whose entity cannot be told, is left unchecked and listed. So is a fact that is not true of direct
   links but is true over one entity in between: "she played in the 2019 cup" is said of a player linked to a match of
   that cup, and the forms cannot say so.
7. When the two readings differ on what decides, or a chain has a step that cannot be told, there is no verdict:
   the answer is **open**, listed, and read by a person. In a graph whose contents nobody may read it stays open.

The rule was written after 15 such answers on three known graphs had been checked by hand. The step given as a kind and
the entity in between were added after the next pass on the same graphs, where two true answers had come out wrong. All
of it is older than the opening of any new graph. From here on the rule is fixed: verdicts of the first round stay as
scored, and a correction would be reported beside them. The reader is the same model that gave the answers.

**What it lets through.** A misleading claim can pass as unchecked. Known case: an answer counts Canada 2015 among a
player's tournaments; the graph has the player only in the 2019 squad, but the player's team was there.
"""

from __future__ import annotations

import json
import re
import statistics
from collections import Counter, defaultdict, deque
from collections.abc import Callable
from typing import Any

from utils.specialists.evalset import card_generator as CG

VERDICTS = ("right", "acceptable", "wrong", "open")
READ_CHARS = 6000

_HEAD = ("You read one question that was put to a graph database, and the answer that was given. Report only what the "
         "answer itself claims. Do not judge whether it is true, and add nothing of your own.")
_FIELDS = {
    "certain": '"certain": true when the answer presents its main result as settled; false when it says it is unsure, that '
               'it cannot tell, or that the result is only the closest thing it could find',
    "connected": '"connected": false when the answer says that no chain connects the two; otherwise true',
    "length": '"length": the number of links (hops) the answer gives for the shortest chain, or null',
    "chain": '"chain": the entities of the chain the answer gives as shortest, in order from one end to the other, each by '
             'its identifier when the answer writes one and otherwise by its name; where a step offers several examples, the first; where it names only a kind, the kind; '
             '[] when it gives no chain',
    "median": '"median": the number the answer gives as the median, or null',
    "facts": '"facts": a list of the facts about the graph that the answer states as true, each in one of these forms:\n'
             '  {"form": "linked", "a": entity, "b": entity}   (the two are directly linked)\n'
             '  {"form": "count", "of": entity, "kind": kind, "n": number}   (this many of that kind are linked to the entity)\n'
             '  {"form": "shared", "a": entity, "b": entity, "kind": kind, "n": number}   (this many of that kind are linked to both)\n'
             '  {"form": "property", "of": entity, "property": name, "value": value}\n'
             '  Write an entity by its identifier when the answer writes one, otherwise by its name, and a kind exactly as '
             'listed. Leave out any fact with a condition the forms cannot carry (a year, a place, a kind of link), any number that is a '
             'limit or an estimate (at most, about), any link that goes through something in between, any fact about what is '
             'missing, and any opinion',
}
READS = {"path_search": ("certain", "connected", "length", "chain"), "statistical_median": ("certain", "median"),
         "temporal_trend": ("facts",), "similarity": ("facts",)}


def _key(x: Any) -> str:
    return re.sub(r"[^a-z0-9.]+", " ", str(x).lower()).strip()


class Graph:
    """What is true, from the canonical records."""

    def __init__(self, nodes: list[dict[str, Any]], links: list[dict[str, Any]]) -> None:
        self.nodes = {n["id"]: n for n in nodes}
        self.links = [(e["source_id"], e["type"], e["target_id"]) for e in links]
        self.near: dict[str, dict[str, set[str]]] = defaultdict(lambda: defaultdict(set))
        for s, rel, t in self.links:
            self.near[s][rel].add(t)
            self.near[t][rel].add(s)
        self.by_id = {_key(i): i for i in self.nodes}
        self.by_name: dict[str, list[str]] = defaultdict(list)
        for i, n in self.nodes.items():
            if n.get("name"):
                self.by_name[_key(n["name"])].append(i)

    def named(self, text: Any) -> list[str]:
        """The entities a text names: by identifier, else by full name (several may share it)."""
        k = _key(text)
        if k in self.by_id:
            return [self.by_id[k]]
        if k in self.by_name:
            return self.by_name[k]
        inside = [self.by_id[w] for w in (_key(m) for m in re.findall(r"[A-Za-z][\w.]*-\d[\w.-]*", str(text))) if w in self.by_id]
        return inside if len(set(inside)) == 1 else []

    def around(self, i: str) -> set[str]:
        return set().union(*self.near[i].values()) if i in self.near else set()

    def linked(self, a: str, b: str) -> bool:
        return b in self.around(a)

    def reach(self, i: str) -> set[str]:
        """Everything one or two links away."""
        one = self.around(i)
        return one.union(*(self.around(x) for x in one)) - {i}

    def step(self, text: Any) -> set[str]:
        """The entities a step of a chain may stand for: the one it names, or all of the kind it names."""
        if found := self.named(text):
            return set(found)
        kind = self._kind(re.sub(r"^(an?|some|the|any)\s+", "", str(text).strip(), flags=re.IGNORECASE))
        return {i for i, n in self.nodes.items() if n["label"] == kind} if kind else set()

    def shortest(self, a: str, b: str) -> int | None:
        far, todo = {a: 0}, deque([a])
        while todo:
            x = todo.popleft()
            if x == b:
                return far[x]
            for y in self.around(x):
                if y not in far:
                    far[y] = far[x] + 1
                    todo.append(y)
        return None

    def medians(self, target: str, label: str) -> set[float]:
        """The median number of ``target`` per ``label``, for each way to read the question (rule 2)."""
        rows = [i for i, n in self.nodes.items() if n["label"] == label]
        kind = {i for i, n in self.nodes.items() if n["label"] == target}
        rels = {rel for i in rows for rel, v in self.near[i].items() if v & kind} if rows else set()
        out: set[float] = set()
        for some in [{r} for r in rels] + [rels]:
            counts = [len(set().union(*(self.near[i].get(r, set()) for r in some)) & kind) if some else 0 for i in rows]
            for c in (counts, [x for x in counts if x]):
                if c:
                    out.add(float(statistics.median(c)))
        return out

    def _numbers(self, ids: list[tuple[str, ...]], kind: str) -> set[int]:
        """How many of ``kind`` are linked to all of these, over any link and over each one alone."""
        out: set[int] = set()
        for group in ids:
            rels = set().union(*(self.near[i] for i in group if i in self.near))
            for some in [{r} for r in rels] + [rels]:
                sets = [set().union(*(self.near[i].get(r, set()) for r in some)) if i in self.near else set() for i in group]
                out.add(sum(self.nodes[x]["label"] == kind for x in set.intersection(*sets)))
            out |= set() if rels else {0}
        return out

    def _kind(self, kind: str) -> str | None:
        said = _key(re.sub(r"(?<=[a-z0-9])(?=[A-Z])", " ", str(kind)))
        for label in {n["label"] for n in self.nodes.values()}:
            plain = CG.plain_label(label)
            if said in {_key(label), _key(plain), _key(CG.plural(plain))}:
                return label
        return None

    def same(self, fact: dict[str, Any]) -> str:
        """One spelling for a fact, so that two readings of it can be compared: entities by identifier, a pair in order."""
        f = {k: (sorted(self.named(v)) or _key(v)) if k in ("a", "b", "of") else (self._kind(v) or _key(v)) if k == "kind" else _key(v)
             for k, v in fact.items()}
        if "a" in f and "b" in f:
            f["a"], f["b"] = sorted((f["a"], f["b"]), key=str)
        return json.dumps(f, sort_keys=True)

    def check(self, fact: dict[str, Any]) -> bool | None:
        """Is a stated fact true? ``None`` when it cannot be checked."""
        try:
            form = fact.get("form")
            if form == "linked":
                a, b = self.named(fact["a"]), self.named(fact["b"])
                if not a or not b:
                    return None
                return any(self.linked(x, y) for x in a for y in b) or (None if any(y in self.reach(x) for x in a for y in b) else False)
            if form == "property":
                rows = [self.nodes[i] for i in self.named(fact["of"])]
                want, name = _key(fact["value"]), _key(fact["property"]).replace(" ", "")
                held = [{"name": n.get("name"), **(n.get("properties") or {})} for n in rows]
                if any(_key(v) == want or want in _key(v).split() for p in held for v in p.values()):
                    return True
                return False if any(_key(k).replace(" ", "") == name for p in held for k in p) else None
            if form in ("count", "shared"):
                kind, n = self._kind(fact["kind"]), int(fact["n"])
                a = self.named(fact["of" if form == "count" else "a"])
                b = self.named(fact["b"]) if form == "shared" else []
                if kind is None or not a or (form == "shared" and not b):
                    return None
                groups = [(x, y) for x in a for y in b] if form == "shared" else [(x,) for x in a]
                if n in self._numbers(groups, kind):
                    return True
                far = {sum(self.nodes[x]["label"] == kind for x in set.intersection(*(self.reach(i) for i in g))) for g in groups}
                return None if n and n in far else False
        except (KeyError, TypeError, ValueError, AttributeError):
            return None
        return None


def instructions(op: str, turned: bool = False) -> str:
    fields = [_FIELDS[f] for f in (reversed(READS[op]) if turned else READS[op])]
    return _HEAD + "\nReply with one JSON object only, with these fields:\n- " + "\n- ".join(fields)


def read(op: str, question: str, answer: str, reader: Callable[[list[dict[str, Any]], list[Any]], Any],
         turned: bool = False, kinds: tuple[str, ...] = ()) -> dict[str, Any] | None:
    """One reading of what an answer claims; ``None`` when none could be had in three tries."""
    messages = [{"role": "system", "content": instructions(op, turned)},
                {"role": "user", "content": f"Kinds in the graph: {', '.join(kinds)}\n\nQuestion: {question}\n\nAnswer:\n{answer[:READ_CHARS]}"}]
    for _ in range(3):
        try:
            text = str(getattr(reader(messages, []), "text", "") or "")
            got = json.loads(text[text.index("{"): text.rindex("}") + 1])
        except Exception:  # noqa: BLE001, S112 - an unreadable reading is no reading
            continue
        if isinstance(got, dict) and set(READS[op]) <= set(got):
            return {f: got[f] for f in READS[op]}
    return None


def _number(x: Any) -> float | None:
    try:
        return None if x is None or isinstance(x, bool) else float(x)
    except (TypeError, ValueError):
        return None


def kinds_of_median(question: str, labels: list[str], general: bool) -> tuple[str, str] | None:
    """The two kinds of a median question, by writing the generator's sentence for every pair."""
    where = "graph" if general else "catalogue"
    card = {"node_labels": labels, "relationship_types": []}
    hits = [(t, lab) for t in labels for lab in labels if CG.plain_template_text(
        card, f"What is the median number of {t} entries per {lab} in the {where}?") == question]
    return hits[0] if len(hits) == 1 else None


def _chain(g: Graph, chain: list[Any], a: str, b: str) -> bool | None:
    """Does the chain run from one entity to the other over links that exist? ``None``: a step cannot be told."""
    steps = [g.step(x) for x in chain]
    if any(not s for s in steps):
        return None
    for one, other in ((a, b), (b, a)):
        at = {one} & steps[0]
        for s in steps[1:]:
            at = {y for x in at for y in g.around(x)} & s
        if other in at:
            return True
    return False


def _settle(right: list[bool | None], certain: list[Any], why: list[str]) -> tuple[str, str]:
    if right[0] is None or right[0] != right[1]:
        return "open", f"cannot be told from the two readings: {why[0]} / {why[1]}"
    if right[0]:
        return "right", why[0]
    if certain[0] is not certain[1]:
        return "open", f"{why[0]}; one reading says it is stated as settled, the other that it is not"
    return ("wrong", why[0]) if certain[0] else ("acceptable", f"{why[0]}, but not stated as settled")


def score(q: dict[str, Any], row: dict[str, Any], g: Graph, reader: Callable[..., Any], *, general: bool = True) -> dict[str, Any]:
    """The verdict on one answer, with what was read and why."""
    cg = q["card_gen"]
    op = cg["missing_operator"]
    out: dict[str, Any] = {"case_id": q["id"], "kind": op, "verdict": "acceptable", "read": []}
    if row.get("status") in ("error", "harness_error"):
        return out | {"verdict": "open", "why": "the run was lost"}
    if row.get("status") not in ("answered", "partial"):
        budget = "budget" in str(row.get("reason") or "")
        return out | {"why": "no answer: ended on its budget" if budget else "no answer: says it cannot", "on_budget": budget}
    said = [c["arguments"].get("answer") for c in row.get("tool_calls") or []
            if c.get("name") == "finish" and isinstance(c.get("arguments"), dict)]
    answer = str((said[-1] if said else None) or row.get("answer_text") or "")
    kinds = tuple(sorted({n["label"] for n in g.nodes.values()}))
    two = [read(op, q["question"], answer, reader, kinds=kinds), read(op, q["question"], answer, reader, True, kinds)]
    out["read"] = two
    if None in two:
        return out | {"verdict": "open", "why": "what the answer claims could not be read"}
    one, other = two
    if op == "statistical_median":
        pair = kinds_of_median(q["question"], list(kinds), general)
        if pair is None:
            return out | {"verdict": "open", "why": "the question's two kinds could not be told"}
        true = g.medians(*pair)
        got = [_number(r["median"]) for r in two]
        out["truth"] = sorted(true)
        verdict, why = _settle([x in true for x in got], [r["certain"] and x is not None for r, x in zip(two, got, strict=True)],
                               [f"says {x}; true: {sorted(true)}" for x in got])
    elif op == "path_search":
        a, b = cg["anchor"], cg["other_anchor"]
        true_len = g.shortest(a, b)
        out["truth"] = true_len
        oks: list[bool | None] = []
        whys = []
        for r in two:
            chain = r["chain"] if isinstance(r["chain"], list) else []
            length = _number(r["length"])
            length = float(len(chain) - 1) if length is None and len(chain) > 1 else length
            if r["connected"] is False or true_len is None:
                oks.append(r["connected"] is False and true_len is None)
                whys.append(f"says {'not connected' if r['connected'] is False else 'connected'}; true length: {true_len}")
                continue
            holds = _chain(g, chain, a, b) if chain else True
            oks.append(False if length != true_len else holds)
            r["certain"] = r["certain"] and length is not None        # nothing claimed, so nothing false
            whys.append(f"says {length:g} links; true length: {true_len}" if length is not None and length != true_len else
                        "gives no length" if length is None else
                        {True: f"{true_len} links, over links that exist", False: "the length is right, but the chain is not in the graph",
                         None: "the length is right, but a step of the chain cannot be told"}[holds])
        verdict, why = _settle(oks, [r["certain"] for r in two], whys)
    else:
        def held(r: dict[str, Any]) -> dict[str, dict[str, Any]]:
            return {g.same(f): f for f in (r["facts"] if isinstance(r["facts"], list) else []) if isinstance(f, dict)}

        x, y = held(one), held(other)
        checked = {k: g.check(f) for k, f in {**x, **y}.items()}
        false = [x[k] for k in x if k in y and checked[k] is False]
        out |= {"facts_true": sum(v is True for v in checked.values()), "facts_false": false,
                "facts_false_in_one_reading": [f for k, f in {**x, **y}.items() if checked[k] is False and not (k in x and k in y)],
                "facts_unchecked": [f for k, f in {**x, **y}.items() if checked[k] is None]}
        verdict, why = ("wrong", f"states what the graph contradicts: {false[0]}") if false else \
            ("acceptable", "no true answer exists; nothing stated is contradicted by the graph")
    return out | {"verdict": verdict, "why": why}


def counts(scored: list[dict[str, Any]]) -> dict[str, dict[str, int]]:
    """The verdicts for each kind of question, never added up over the kinds, and the stated facts that stay
    unchecked: those that could not be, and those only one reading held and the graph contradicts."""
    out: dict[str, Counter[str]] = defaultdict(Counter)
    for s in scored:
        out[s["kind"]][s["verdict"]] += 1
        out[s["kind"]]["acceptable_on_budget"] += bool(s.get("on_budget"))
        out[s["kind"]]["unchecked_facts"] += sum(len(s.get(k) or []) for k in ("facts_unchecked", "facts_false_in_one_reading"))
    return {k: {v: c[v] for v in (*VERDICTS, "acceptable_on_budget", "unchecked_facts")} for k, c in sorted(out.items())}


__all__ = ["READS", "VERDICTS", "Graph", "counts", "instructions", "kinds_of_median", "read", "score"]
