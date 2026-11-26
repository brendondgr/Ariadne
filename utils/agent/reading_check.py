#!/usr/bin/env python3
"""Checking a reading against the question, before a fast answer is given.

Era 2 Step 10, Phase F. The rules are ``docs/era-2-expansion/grounding-and-routing.md``
§ 5 (C1-C6); when this module and that text disagree, this module is wrong.

A *reading* is an entity, an option (relation, direction, target kind) and a shape.
Two rules-only checks live here:

* :func:`kind_check` (C2): the kind the question asks for is the kind the reading returns;
* :func:`read_back` (C3): the reading, written as a sentence, scores above its siblings.

A check may stop a fast answer. It never changes the reading (C5). Which check is
on is decided by measurement (C6) and read from ``ARIADNE_READING_CHECK``.
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass
from typing import Any, Iterable

from utils.agent.catalog import Catalog, template_reading, words
from utils.agent.link_choice import asked_kinds

_WORD_RE = re.compile(r"[a-z0-9]+")
_TRUTHY = {"1", "true", "yes", "on"}
#: C6: the checks that passed their bar (§ 7 of the rules document). Read-back did not.
SHIPPED: tuple[str, ...] = ("kind",)
#: C3's fitted margin (§ 7). ``None``: not fitted, so read-back cannot fire (G4).
READ_BACK_MARGIN: float | None = None


def check_on() -> bool:
    """``ARIADNE_READING_CHECK``, read at call time. Default off."""
    return os.environ.get("ARIADNE_READING_CHECK", "").strip().lower() in _TRUTHY


@dataclass(frozen=True)
class Reading:
    """One way to read a question: start at an entity, follow one option."""

    dataset: str
    entity_id: str
    name: str
    label: str
    relation: str
    direction: str
    target: str
    description: str = ""

    def key(self) -> tuple[str, str, str, str]:
        return (self.entity_id.upper(), self.relation, self.direction, self.target)


def option_reading(catalog: Catalog, r: Reading) -> str:
    """The card's plain reading for the option, or the template one when the card lists none."""
    for o in catalog.model.labels[r.label].options if r.label in catalog.model.labels else ():
        if (o.relation, o.direction, o.target) == (r.relation, r.direction, r.target):
            return o.reading
    return template_reading(r.label, r.relation, r.direction, r.target)


def sentence(catalog: Catalog, r: Reading) -> str:
    """C3: the reading as one plain sentence, by template. No model."""
    return f"{option_reading(catalog, r)}: {r.name}"


def kind_check(question: str, catalog: Catalog, r: Reading, *, mentions: Iterable[str] = ()) -> bool | None:
    """C2: ``True`` passes, ``False`` fails, ``None`` when the question writes no kind (no evidence)."""
    asked = asked_kinds(question, catalog, mentions=list(mentions), own=[r.label])
    if not asked:
        return None
    return r.target in asked


@dataclass(frozen=True)
class ReadBack:
    rank: int
    score: float
    ratio: float  # this reading's score over the best sibling's
    best_sibling: tuple[str, str, str, str] | None

    def passes(self, margin: float) -> bool:
        return self.rank == 0 and self.ratio >= margin


def _toks(text: str) -> list[str]:
    return [w for w in _WORD_RE.findall(str(text).lower()) if len(w) >= 3]


def read_back(question: str, catalog: Catalog, reading: Reading, siblings: Iterable[Reading]) -> ReadBack:
    """C3: score the reading's sentence and its siblings' against the question.

    The scoring is the name index's own (BM25) over the sentences. Each sentence is
    the option's plain reading, the entity's name and the first sentence of its
    description, so a description of the entity counts as much as its name.
    """
    from utils.specialists.schema.namesearch import NameIndex

    all_ = [reading] + [s for s in siblings if s.key() != reading.key()]
    seen: set[tuple[str, str, str, str]] = set()
    uniq: list[Reading] = []
    for r in all_:
        if r.key() not in seen:
            seen.add(r.key())
            uniq.append(r)
    docs = []
    for i, r in enumerate(uniq):
        toks = _toks(option_reading(catalog, r)) * 2 + _toks(words(r.target)) + _toks(r.name) * 3 + _toks(r.description)
        docs.append((str(i), "reading", r.name, toks or ["x"]))
    index = NameIndex(docs)
    scores = {int(h.entity_id): float(h.score) for h in index.search(question, top_k=len(docs))}
    mine = scores.get(0, 0.0)
    others = sorted(((s, i) for i, s in scores.items() if i != 0), reverse=True)
    best = others[0] if others else (0.0, None)
    rank = sum(1 for s, _ in others if s > mine)
    ratio = (mine / best[0]) if best[0] else (99.0 if mine else 0.0)
    return ReadBack(rank, mine, ratio, uniq[best[1]].key() if best[1] is not None else None)


def siblings_of(catalog: Catalog, reading: Reading, other_entities: Iterable[Reading] = ()) -> list[Reading]:
    """C3's siblings: the entity's other options, the option reversed, and the option on other entities."""
    out: list[Reading] = []
    lab = catalog.model.labels.get(reading.label)
    for o in lab.options if lab else ():
        out.append(Reading(reading.dataset, reading.entity_id, reading.name, reading.label, o.relation,
                           o.direction, o.target, reading.description))
    flipped = "in" if reading.direction == "out" else "out"
    out.append(Reading(reading.dataset, reading.entity_id, reading.name, reading.label, reading.relation,
                       flipped, reading.target, reading.description))
    for e in other_entities:
        out.append(Reading(e.dataset, e.entity_id, e.name, e.label, reading.relation, reading.direction,
                           reading.target, e.description))
    return [s for s in out if s.key() != reading.key()]


def check(question: str, catalog: Catalog, reading: Reading, *, mentions: Iterable[str] = (),
          other_entities: Iterable[Reading] = (), shipped: Iterable[str] | None = None) -> dict[str, Any]:
    """Run the shipped checks (C6). ``{"ok": bool, "failed": [...], ...}``; never changes the reading (C5)."""
    which = tuple(SHIPPED if shipped is None else shipped)
    failed: list[str] = []
    detail: dict[str, Any] = {}
    if "kind" in which:
        verdict = kind_check(question, catalog, reading, mentions=mentions)
        detail["kind"] = verdict
        if verdict is False:
            failed.append("C2")
    if "read_back" in which and READ_BACK_MARGIN is not None:
        rb = read_back(question, catalog, reading, siblings_of(catalog, reading, other_entities))
        detail["read_back"] = {"rank": rb.rank, "ratio": round(rb.ratio, 3)}
        if not rb.passes(READ_BACK_MARGIN):
            failed.append("C3")
    return {"ok": not failed, "failed": failed, "checks": list(which), **detail}


def choice_question(question: str, catalog: Catalog, reading: Reading, siblings: Iterable[Reading]) -> list[dict[str, Any]]:
    """C4: the decision-model check as a choice question, in two option orders (G5).

    Each entry is ``{"question", "options", "own"}``: the options are the reading's sentence,
    its siblings' sentences and "none of these". Never a yes/no question. The reading passes
    when the averaged pick is ``own``. Building the question calls no model.
    """
    sents = [sentence(catalog, reading)] + [sentence(catalog, s) for s in siblings]
    sents = list(dict.fromkeys(sents))
    orders = [sents, list(reversed(sents))]
    out = []
    for order in orders:
        options = order + ["none of these"]
        out.append({"question": f"Which of these does the question ask for? Question: {question}",
                    "options": options, "own": options.index(sents[0])})
    return out


__all__ = ["choice_question", "READ_BACK_MARGIN", "ReadBack", "Reading", "SHIPPED", "check", "check_on", "kind_check",
           "option_reading", "read_back", "sentence", "siblings_of"]
