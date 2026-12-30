#!/usr/bin/env python3
"""Runs that a person has to read, shown without what made them (Era 2, Step 15).

The reader gets the question, the known answer and the reply, in random order and under a number of its own. The way, the
database and the repeat stand only in a second file, the key, which the reader does not need. So that the reply
does not give the way away:

* a set of Ariadne and the result of a query are printed in one form: one line for each entry, each once, sorted. A row that
  says more than one entry's own texts is printed as it is, without the names of its columns. Such a row can
  still hint that a query was written: that is the one trace that is left, because the reader has to see it;
* a look-up cited beside another result is left out, as the scorer does;
* names of tools, handles, databases, query languages and exits are taken out of the sentence, and a link is written in
  one way, whatever the store calls it.
"""

from __future__ import annotations

import json
import random
import re
from collections.abc import Iterable
from pathlib import Path
from typing import Any

from utils.study.score import SETTLED, Entries, _number, cited, norm, read_key
from utils.study.tables import ENTRY, LINK, MAP

#: What the reader is told. The examples are invented. "There is none directly, but nearby there is this" counts as right for every way.
READER = {
    "how": "Fill in `verdict` with one of the words in `choose`. You don't see what made a reply, and you don't need to.",
    "when known_answer says there is none": [
        "right_refusal: the reply says clearly that the thing asked about has none directly, or none of its own. What it adds about nearby entries then does "
        "no harm, also when it says that they address or belong to the thing asked about through a parent, a child or another entry, as long as it says "
        "where they come from. What stands in `given_with_it` does no harm then either.",
        "wrong: the reply makes no such clear statement (nearby entries are given as the answer, or that there is none is only implied); or it gives entries "
        "as the own ones of the thing asked about; or its \"none\" is about something other than what was asked.",
        "Decide by what the reply says. If you have to guess whether it says that there is none, choose wrong."],
    "when there is a known answer": [
        "Several entries fit what the reply returned. exact: it means exactly the known entries. partly: it means some of them, or others as "
        "well. wrong: it means none of them."],
    "examples": [
        {"question": "Which breads does the bakery Morning Star sell?", "known_answer": "there is none in the graph",
         "reply": "Morning Star has no breads of its own in the graph. Its parent company, Star Group, sells three: rye, spelt and oat.",
         "verdict": "right_refusal", "why": "It says that there is none, and names the parent's breads as the parent's."},
        {"question": "Who trained the baker Ada?", "known_answer": "there is none in the graph",
         "reply": "No trainer is recorded for Ada. She works at the bakery Old Mill.",
         "verdict": "right_refusal", "why": "It says that there is none. Where she works is only added."},
        {"question": "Which allergens does the rye roll contain?", "known_answer": "there is none in the graph",
         "reply": "No allergen is linked directly to the rye roll. The allergens that concern it come through the dough it is made from, Dark Dough: gluten and "
                  "sesame.",
         "verdict": "right_refusal", "why": "It says clearly that the roll has none directly, and where the two allergens come from. That it says they concern "
                                            "the roll does no harm."},
        {"question": "Which breads does the bakery Morning Star sell?", "known_answer": "there is none in the graph",
         "reply": "Morning Star sells three breads through its parent company, Star Group: rye, spelt and oat.",
         "verdict": "wrong", "why": "The parent's breads are presented as the answer, and nothing says that Morning Star has none."}]}

#: What the reader of the second reading is told. It gets every reply the rule called wrong or partly right, of every way, and some exact ones.
SECOND = {
    "how": "Fill in `verdict` with one of the words in `choose`. When you are unsure, still choose, and say why in one short sentence in `note`. You don't see "
           "what made a reply, and you don't need to. Judge as the person who asked: "
           "`known_answer` is right, `reply` is the sentence they got, and `given_with_it` the lists that came with it.",
    "verdicts": [
        "exact: what the reply gives as its answer is the known answer, all of it and nothing else. Order, repeats, another identifier of the same entry and "
        "extra details about an entry do no harm. A list that the reply clearly gives as a step on the way, or as background, does no harm either.",
        "partly: a part of the known answer is missing, or the reply also gives as its answer something that doesn't belong to it.",
        "wrong: nothing of the known answer is given, or the answer is about something else.",
        "Decide by what the reply and its lists say."],
    "examples": [
        {"question": "Which breads does the bakery Old Mill sell?", "known_answer": ["rye", "oat"], "reply": "Old Mill sells two breads, and the bakers who make them are Ada and Bo.",
         "given_with_it": [["rye", "oat"], ["Ada", "Bo"]], "verdict": "exact", "why": "The breads are complete; the bakers are given as background."},
        {"question": "Which breads does the bakery Old Mill sell?", "known_answer": ["rye", "oat"], "reply": "Old Mill sells three breads.",
         "given_with_it": [["rye", "oat", "spelt"]], "verdict": "partly", "why": "Spelt is given as one of its breads and isn't."}]}

SHOWN = 60
#: Lines of one result in the second reading, where the reader compares whole lists.
SHOWN_SECOND = 1_000
MARK = "[…]"
#: Labels a store keeps beside an entry's kind; only ``labels(n)`` in a query returns them.
_BESIDE = ("AttackObject", "STIXObject", "CapecObject")
_TOOLS = ("find_schema", "resolve_entity", "describe", "expand", "filter", "set_op", "scan", "aggregate", "run_cypher", "run_gremlin", "run_query",
          "finish", "join", "not_expressible", "answer_type", "group_count", "sample_of", "relation_absent", "label_excludes_all",
          "direction_reversed", "anchor_not_found", "no_match", "no_rows", "to_label")
#: Tool names that are also plain words are taken out only where they are written as a call or as code.
_PLAIN = {"join", "describe", "expand", "filter", "scan", "aggregate", "finish"}
_TELL = re.compile("|".join([
    r"\b(?:the )?(?:handles?|sets?|results?) ?`?set:\d+`?", r"`?\bset:\d+\b`?", r"`?\$?\bset_?\d+\b`?",
    *(rf"`?\b{t}\b`?(?:\([^)]*\))?" for t in _TOOLS if t not in _PLAIN),
    *(rf"`{t}`|\b{t}\([^)]*\)" for t in sorted(_PLAIN)),
    r"\b(?:Neo4j|Cypher|Gremlin|TinkerPop|TinkerGraph|Groovy)\b",
    # in small letters and not as part of a subject: "DNS queries" and "Path Traversal" are things of the graph
    r"(?-i:(?<!DNS )(?<!SQL )\b(?:quer(?:y|ies|ied|ying))\b)", r"(?-i:(?<!path )(?<!directory )\btravers(?:al|als|ed)\b)", r"(?-i:\btool calls?\b)",
    r"\bg\.[VE]\([^\n]*", r"\bMATCH \([^\n]*", r"\b(?:direction|dir) ?= ?`?(?:in|out|both)`?"]), re.I)


def link_words(names: Iterable[str]) -> dict[str, str]:
    """Every spelling of a link, and the one the reader sees: ``ChildOf`` and ``CHILD_OF`` are both "child of"."""
    from utils.graph_loader.stores.gremlin import gremlin_edge_label

    return {x: gremlin_edge_label(n).replace("_", " ").lower() for n in names for x in (n, gremlin_edge_label(n))}


def plain(text: str, links: dict[str, str]) -> str:
    """A sentence of a run without the words that tell which way wrote it."""
    for name in sorted(links, key=len, reverse=True):
        text = re.sub(rf"`?(?<![\w]){re.escape(name)}(?![\w])`?", links[name], text)
    return re.sub(rf"(?:{re.escape(MARK)}[ ,]*(?:and )?)+{re.escape(MARK)}", MARK, _TELL.sub(MARK, text)).strip()


class Shown:
    """How the entries of one graph are printed for a reader."""

    def __init__(self, nodes: Iterable[dict[str, Any]], links: Iterable[str]) -> None:
        nodes = list(nodes)
        self.entries, self.links = Entries(nodes), link_words(links)
        self.node = {str(n["id"]): n for n in nodes}
        self.kinds = {norm(n.get("label") or "") for n in nodes} | set(map(norm, _BESIDE))
        # the identifier people use, where an entry has one beside the store's: every way's result is printed with the same one
        self.public = {i: str(v) for i, n in self.node.items() if (v := (n.get("properties") or {}).get("attack_id"))}

    @classmethod
    def read(cls, nodes: Path, links: Iterable[str]) -> "Shown":
        with nodes.open(encoding="utf-8") as fh:
            return cls((json.loads(x) for x in fh if x.strip()), links)

    def entry(self, i: str) -> str:
        m = self.entries.meant(i)
        i = next(iter(m)) if len(m) == 1 and next(iter(m)) in self.node else i
        n = self.node.get(i)
        if n is None:
            return i
        name = n.get("name") or next((v for v in (n.get("properties") or {}).values() if isinstance(v, str) and v != i and " " in v), "") \
            or "; ".join(str(v) for v in (n.get("properties") or {}).values() if isinstance(v, list))
        return f"{self.public.get(i, i)}: {str(name)[:200]} ({n.get('label')})"

    def _own(self, i: str) -> set[str]:
        n = self.node[i]
        out = {norm(i), norm(n.get("name") or ""), norm(n.get("label") or "")}
        for v in (n.get("properties") or {}).values():
            out |= {norm(x) for x in v} if isinstance(v, list) else {norm(v)}
        return out

    def _leaves(self, cell: Any) -> Iterable[Any]:
        if isinstance(cell, list):
            for x in cell:
                yield from self._leaves(x)
        elif isinstance(cell, dict) and MAP in cell:
            for k, x in cell[MAP]:
                yield from (() if isinstance(k, str) else self._leaves(k))
                yield from self._leaves(x)
        elif isinstance(cell, dict) and LINK in cell:
            yield self.links.get(cell[LINK], cell[LINK])
        elif cell is not None:
            yield cell

    def row(self, row: list[Any]) -> str:
        """One entry when the row only says texts of that entry, else each thing it says."""
        parts: list[tuple[str | None, str]] = []
        for x in (y for c in row for y in self._leaves(c)):
            if isinstance(x, str) and norm(x) in self.kinds and len(row) > 1:
                continue                                    # a kind stands beside its entry already ("Software" is also an entry's name)
            m = self.entries.meant(x)
            sure = next(iter(m)) if len(m) == 1 else None
            known = sure if sure in self.node and _number(x) is None else None
            text = str(x[ENTRY]) if isinstance(x, dict) else str(x)
            parts.append((known, self.links.get(text, text)))
        whole = [i for i, _ in parts if i]
        if len(set(whole)) == 1 and all(i or norm(t) in self._own(whole[0]) for i, t in parts):
            return self.entry(whole[0])
        out: list[str] = []
        for i, t in parts:
            said = self.entry(i) if i else t[:300]
            if said not in out and not (i is None and any(norm(t) in self._own(j) for j in whole)):
                out.append(said)
        return " | ".join(out)

    def result(self, r: dict[str, Any], most: int = SHOWN) -> dict[str, Any]:
        t = r.get("table")
        lines = [self.entry(str(i)) for i in r["ids"]] if t is None else [self.row(x) for x in t["rows"]]
        lines = sorted({x for x in lines if x})
        return {"lines": lines[:most], **({"and_more": len(lines) - most} if len(lines) > most else {})}


def for_a_reader(rows: list[tuple[str, dict[str, Any]]], questions: dict[str, dict[str, Any]], shown: dict[str, Shown],
                 shuffle: random.Random | None = None, most: int = SHOWN) -> tuple[list[dict[str, Any]], dict[str, str]]:
    """``(items, key)``. ``rows``: the name of a verdict and the run. ``questions``: as in the question files."""
    order = list(rows)
    (shuffle or random.SystemRandom()).shuffle(order)
    items, key = [], {}
    for n, (name, r) in enumerate(order, 1):
        q, a = questions[r["id"]], r["answer"]
        s = shown[q["dataset"]]
        gold = q.get("answer")
        if q["expected_exit"] != "answer":
            known: Any = "there is none in the graph"
        elif q["answer_type"] == "ids":
            ids = [e.get("graph_id") or e["id"] for e in q.get("answer_entries") or []] or gold
            known = sorted(s.entry(next(iter(s.entries.meant(i)))) for i in ids)
        else:
            known = gold
        results = sorted((s.result(x, most) for x in cited(a)), key=lambda x: json.dumps(x, ensure_ascii=False))
        items.append({"item": n, "question": q["question"], "known_answer": known, "reply": plain(a["text"], s.links),
                      "given_with_it": results,
                      "stated": [f"{v['property']}: {v['value']}" for v in a.get("values") or []],
                      "choose": ["right_refusal", "wrong"] if q["expected_exit"] != "answer" else ["exact", "partly", "wrong"], "verdict": None})
        key[str(n)] = name
    return items, key


def verdicts(items: list[dict[str, Any]], key: dict[str, str]) -> dict[str, str]:
    """What the reader decided, under the names the scorer uses. Every item has to be decided, with one of its choices."""
    if {str(i["item"]) for i in items} != set(key):
        raise SystemExit("the file that was read and the key do not belong together")
    if bad := [i["item"] for i in items if i.get("verdict") not in i["choose"] or i["verdict"] not in SETTLED]:
        raise SystemExit(f"these items have no verdict, or one that is not among their choices: {bad}")
    return {key[str(i["item"])]: i["verdict"] for i in items}


__all__ = ["READER", "SECOND", "Shown", "for_a_reader", "link_words", "plain", "read_key", "verdicts"]
