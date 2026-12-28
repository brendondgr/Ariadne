#!/usr/bin/env python3
"""Does a question that describes its entity instead of naming it say enough to tell which one is meant?

On a graph without descriptions the writer rewords a bare name with what it knows of the world. Some of
these questions are fair, others fit many entities ("the South American nation", for one team of several).
A model is shown the question and the true entity among the 40 others of its kind that are most similar to
it (the whole kind when it has no more), twice, the second time in reverse. The question is kept only if
both replies name the true entity and nothing else.

**Measured as written** (Step 14, 2026-12-26, twice with the same decisions): of 23 questions judged by hand,
13 of 14 fair ones were kept and 0 of 9 others. The check was designed on those 23. A change of the wording,
the list or the rule is a new measurement. For a large kind the list is a small part of it. The same model
writes the question, makes this check and later answers.
"""

from __future__ import annotations

import math
import random
import re
from collections import Counter, defaultdict
from collections.abc import Callable
from typing import Any

SEED = 20261226
OTHERS = 40
TRIES = 3
MANY, NONE, LOST = "many", "none", "lost"
SYSTEM = """You read one question that was put to a graph database, and a numbered list of entries of one kind. The question describes one entry of that kind without naming it.
Say which entries of the list the description could mean. Use the list and what you know of the world.
Name every entry that the description fits, not only the one that fits best. If it fits many, name all of them. If it does not say enough to tell the entries apart, reply: many. If it fits none, reply: none.
Reply with one line only: the numbers, separated by commas, or: many, or: none"""
USER = ("Question: {q}\n\nThe described entry is of the kind: {kind}\n\nEntries:\n{entries}\n\n"
        "Which entries could the description mean?")
_EMPTY = (None, "", "NULL")
_NUMBERS = re.compile(r"\d+(\s*,\s*\d+)*")


def show(n: dict[str, Any]) -> str:
    """An entry of the list: its name and its short property values, nothing about its links."""
    vals = [f"{k}: {', '.join(map(str, v)) if isinstance(v, list) else v}" for k, v in sorted(n["properties"].items())
            if v not in _EMPTY and v != n["name"] and len(str(v)) <= 60]
    return str(n["name"]) + (f" ({'; '.join(vals[:10])})" if vals else "")


class Entities:
    """The graph's entities, and which of a kind are most alike."""

    def __init__(self, nodes: list[dict[str, Any]], links: list[dict[str, Any]]) -> None:
        self.nodes = {n["id"]: n for n in nodes}
        self._has: dict[str, set[Any]] = defaultdict(set)
        self._kind: dict[str, list[str]] = defaultdict(list)
        self._df: dict[str, Counter[Any]] = {}
        for n in nodes:
            self._kind[n["label"]].append(n["id"])
            for k, v in n["properties"].items():
                self._has[n["id"]] |= {(k, str(x)) for x in (v if isinstance(v, list) else [v]) if x not in _EMPTY}
        for e in links:
            self._has[e["source_id"]].add((e["type"], "out", e["target_id"]))
            self._has[e["target_id"]].add((e["type"], "in", e["source_id"]))

    def similar(self, one: str) -> tuple[list[str], int]:
        """The :data:`OTHERS` most similar of its kind, and the size of the kind. Two entities are alike by what
        they share (a property value, a linked entity), a rarer thing counting for more; ties go by id."""
        label = self.nodes[one]["label"]
        kind = self._kind[label]
        df = self._df.get(label) or self._df.setdefault(label, Counter(x for i in kind for x in self._has[i]))
        mine = self._has[one]
        like = {i: sum(sorted(math.log(len(kind) / df[x]) for x in self._has[i] & mine)) for i in kind if i != one}
        return sorted(like, key=lambda i: (-like[i], i))[:OTHERS], len(kind)


def _said(text: str, ids: list[str]) -> list[str] | str | None:
    """The entries a reply's last line names, or ``None`` when it cannot be read."""
    lines = [x for x in text.splitlines() if x.strip()]
    last = lines[-1].strip().strip("*`.\"").lower() if lines else ""
    if last in (MANY, NONE):
        return last
    if _NUMBERS.fullmatch(last) and all(1 <= int(x) <= len(ids) for x in last.split(",")):
        return sorted({ids[int(x) - 1] for x in last.split(",")})
    return None


def not_told_apart(question: str, one: str, entities: Entities,
                   reader: Callable[[list[dict[str, Any]], list[Any]], Any]) -> tuple[str | None, dict[str, int]]:
    """Why a question does not say which entity it means, or ``None``; and how much of the kind was shown."""
    others, size = entities.similar(one)
    ids = [one, *others]
    random.Random(f"{SEED}|{one}").shuffle(ids)
    replies: list[list[str] | str] = []
    for order in (ids, ids[::-1]):
        user = USER.format(q=question, kind=entities.nodes[one]["label"],
                           entries="\n".join(f"{k}. {show(entities.nodes[i])}" for k, i in enumerate(order, 1)))
        messages = [{"role": "system", "content": SYSTEM}, {"role": "user", "content": user}]
        said: list[str] | str | None = None
        for _ in range(TRIES):
            try:
                said = _said(str(getattr(reader(messages, []), "text", "") or ""), order)
            except Exception:  # noqa: BLE001, S112 - a lost call is asked again
                continue
            if said is not None:
                break
        replies.append(LOST if said is None else said)
    shown = {"shown": len(ids), "of_kind": size}
    if replies == [[one], [one]]:
        return None, shown
    words = [r if isinstance(r, str) else "it alone" if r == [one] else
             f"{len(r)} entries, {'it among them' if one in r else 'not it'}" for r in replies]
    return f"does not say which entity it means: read as {words[0]} and {words[1]}", shown


__all__ = ["Entities", "OTHERS", "SYSTEM", "USER", "not_told_apart", "show"]
