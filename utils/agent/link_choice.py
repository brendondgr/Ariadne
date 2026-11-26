#!/usr/bin/env python3
"""Choosing the relation by meaning, for the rules-only fast path.

Era 2 Step 10, Phase E. The rules are ``docs/era-2-expansion/grounding-and-routing.md``
§ 4 (K1-K11); when this module and that text disagree, this module is wrong.

:func:`choose` takes a question, the words that named the entity, and the kinds
that entity may be. It returns one of four verdicts over the card's own options
for those kinds (K2):

* ``accepted``: one option, by a card word (K3) or by score and margin (K6);
* ``tie``: exactly two options inside the margin (K7), for the caller to run;
* ``refused``: options were scored and none is clear;
* ``none``: nothing in the question matches any allowed option.

Nothing here names a graph, a kind or a relation. Behind
``ARIADNE_LINK_BY_MEANING`` (off by default).
"""

from __future__ import annotations

import contextvars
import os
import re
from dataclasses import dataclass
from typing import Any, Iterable

from utils.agent.catalog import Catalog, RelationOption, words

ACCEPTED, TIE, REFUSED, NO_MATCH = "accepted", "tie", "refused", "none"
_TRUTHY = {"1", "true", "yes", "on"}
_WORD_RE = re.compile(r"[a-z0-9]+")
#: K8: an alias is a verb phrase when it has two or more words and ends in one of these.
_PARTICLES = frozenset(
    "of to in on for by with from at as about into onto over under against after before "
    "through between within across around off out up down".split())
ALIAS_MODES = ("verbs", "all", "none")


def link_on() -> bool:
    """``ARIADNE_LINK_BY_MEANING``, read at call time. Default off."""
    return os.environ.get("ARIADNE_LINK_BY_MEANING", "").strip().lower() in _TRUTHY


def takeover() -> str:
    """When the choice replaces what today's rules bound: ``unbound`` (only when they bound nothing)
    or ``card_word`` (also when a card word, rule K3, decides the option). § 7 records which ships."""
    forced = TAKEOVER_OVERRIDE.get()
    if forced is not None:
        return forced
    raw = os.environ.get("ARIADNE_LINK_TAKEOVER", "").strip().lower()
    return raw if raw in ("unbound", "card_word", "off") else TAKEOVER


def fitted() -> tuple[float, float] | None:
    """K6's floor and margin from § 7, as ``ARIADNE_LINK_MARGIN="floor,margin"``; else the default.

    The default is the value § 7 of the rules document records. ``None`` means no
    value is fitted and K6 accepts nothing (G4).
    """
    raw = os.environ.get("ARIADNE_LINK_MARGIN", "").strip()
    if raw:
        try:
            floor, margin = (float(x) for x in raw.split(","))
            return floor, margin
        except ValueError:
            return None
    return FITTED


#: § 7 of the rules document. ``None`` until Phase E writes the fitted value there.
FITTED: tuple[float, float] | None = None
#: Set by the fast path for one call: ``off`` (record the choice, apply nothing) or ``card_word``.
TAKEOVER_OVERRIDE: contextvars.ContextVar[str | None] = contextvars.ContextVar("ariadne_link_takeover", default=None)
#: When the choice replaces today's binding (see :func:`takeover`).
TAKEOVER = "unbound"
#: K8: which paraphrases the index reads. Fixed in § 7 with the fit.
ALIASES = "verbs"


def verb_phrase(alias: str) -> bool:
    """K8: is this paraphrase a verb phrase? Two or more words, ending in a preposition or particle.

    The rule reads only the entry's own words. "protect against" and "lead to" pass;
    "tool", "countermeasure" and "defensive measure" do not.
    """
    ws = _WORD_RE.findall(alias.lower())
    return len(ws) >= 2 and ws[-1] in _PARTICLES


def _toks(text: str) -> list[str]:
    return [w for w in _WORD_RE.findall(str(text).lower()) if len(w) >= 3]


@dataclass(frozen=True)
class Scored:
    option: RelationOption
    score: float

    def to_dict(self) -> dict[str, Any]:
        o = self.option
        return {"label": o.label, "relation": o.relation, "direction": o.direction, "target": o.target,
                "score": round(self.score, 4)}


@dataclass(frozen=True)
class LinkChoice:
    """K6-K7's verdict and everything it rests on (G6)."""

    status: str
    rule: str
    accepted: tuple[RelationOption, ...] = ()
    options: tuple[Scored, ...] = ()
    asked_kinds: tuple[str, ...] = ()
    query: str = ""

    def to_dict(self) -> dict[str, Any]:
        def one(o: RelationOption) -> dict[str, str]:
            return {"label": o.label, "relation": o.relation, "direction": o.direction, "target": o.target}

        return {"status": self.status, "rule": self.rule, "accepted": [one(o) for o in self.accepted],
                "options": [s.to_dict() for s in self.options[:6]], "asked_kinds": list(self.asked_kinds),
                "query": self.query}


# --------------------------------------------------------------------------- #
# The index (K5): one document per option, the words find_schema indexes
# --------------------------------------------------------------------------- #

_INDEX: dict[tuple[str, str], tuple[Any, list[RelationOption]]] = {}


def option_index(catalog: Catalog, aliases: str = ALIASES) -> tuple[Any, list[RelationOption]]:
    """``(BM25 index, options)`` over every option of the card, cached per card and alias mode."""
    key = (catalog.model.name, aliases)
    if key not in _INDEX:
        from utils.specialists.schema.namesearch import NameIndex

        options: list[RelationOption] = []
        docs = []
        for lab in catalog.labels():
            for o in catalog.model.labels[lab].options:
                rel = catalog.model.relations[o.relation]
                al = () if aliases == "none" else tuple(a for a in rel.aliases if aliases == "all" or verb_phrase(a))
                name_toks = _toks(words(o.relation))
                text = " ".join([o.reading, rel.gloss, " ".join(al), words(o.target)])
                docs.append((str(len(options)), "relation", words(o.relation), name_toks * 3 + _toks(text)))
                options.append(o)
        _INDEX[key] = (NameIndex(docs), options)
    return _INDEX[key]


def _plural(base: str) -> str:
    return base[:-1] + "ies" if base.endswith("y") else base + ("es" if base.endswith("s") else "s")


def _kind_forms(label: str) -> set[str]:
    """How a kind is written: ``TwoWords`` -> "two words", "twowords", and their plurals."""
    base = words(label)
    joined = base.replace(" ", "")
    return {base, _plural(base), joined, _plural(joined)}


def asked_kinds(question: str, catalog: Catalog, *, mentions: Iterable[str] = (),
                own: Iterable[str] = ()) -> tuple[str, ...]:
    """K4: the kinds the question writes, longest first, nested ones dropped.

    The found entity's own kind is not an asked kind when another kind is also
    written ("Which mitigations address the technique X?").
    """
    low = " " + " ".join(_WORD_RE.findall(_strip(question, mentions).lower())) + " "
    forms = sorted(((form, lab) for lab in catalog.labels() for form in _kind_forms(lab)),
                   key=lambda fl: (-len(fl[0]), fl[1]))
    kept: list[tuple[str, str]] = []
    for form, lab in forms:
        # longest written form first, and its words are then used up: "sub techniques"
        # is not also "techniques", but a separate "technique" elsewhere still counts
        if f" {form} " in low:
            low = low.replace(f" {form} ", "  ")
            if lab not in [l for _, l in kept]:
                kept.append((form, lab))
    kinds = [lab for _, lab in kept]
    mine = set(own)
    others = [k for k in kinds if k not in mine]
    return tuple(others or kinds)


def _strip(question: str, mentions: Iterable[str]) -> str:
    """K5: the question with the entity's mention removed."""
    out = question
    for m in sorted((m for m in mentions if m), key=len, reverse=True):
        out = re.sub(r"(?<![A-Za-z0-9])" + re.escape(m) + r"(?![A-Za-z0-9])", " ", out, flags=re.IGNORECASE)
    return out


_NAME_FILLERS = frozenset("has have is are can also be of to in on by with for".split())


def vstem(word: str) -> str:
    """A verb-tolerant stem: "uses", "used", "using" and "use" agree; so do "mitigate(s)"."""
    for suffix in ("ing", "ed", "es", "s", "d"):
        if word.endswith(suffix) and len(word) - len(suffix) >= 2:
            word = word[: -len(suffix)]
            break
    return word[:-1] if word.endswith("e") and len(word) > 2 else word


def relation_verbs(catalog: Catalog) -> dict[str, frozenset[str]]:
    """Per relation, the stems of its name's own words: not a kind word, not a filler ("has", "of")."""
    kinds = {vstem(w) for lab in catalog.labels() for w in words(lab).split()}
    out: dict[str, frozenset[str]] = {}
    for rel in catalog.relations():
        ws = [w for w in words(rel).split() if w not in _NAME_FILLERS]
        out[rel] = frozenset(vstem(w) for w in ws if vstem(w) not in kinds and len(w) >= 3)
    return out


def conflicting_relations(query: str, catalog: Catalog, option: RelationOption) -> list[str]:
    """Relations other than the option's whose own verb the question writes."""
    verbs = relation_verbs(catalog)
    written = {vstem(w) for w in _WORD_RE.findall(query.lower()) if len(w) >= 3}
    mine = verbs.get(option.relation, frozenset())
    return sorted(rel for rel, vs in verbs.items()
                  if rel != option.relation and vs and (vs & written) and not (vs & mine))


def choose(question: str, *, mentions: Iterable[str], kinds: Iterable[str], catalog: Catalog,
           aliases: str | None = None, values: tuple[float, float] | None | str = "default",
           other_catalogs: Iterable[Catalog] = ()) -> LinkChoice:
    """The relation ``question`` asks for, among the card's options for ``kinds`` (K2-K7)."""
    kinds = [k for k in kinds if k in catalog.model.labels]
    mentions = list(mentions)
    allowed = [o for k in kinds for o in catalog.model.labels[k].options]
    if not allowed:
        return LinkChoice(NO_MATCH, "K2")
    query = _strip(question, mentions)
    asked = asked_kinds(question, catalog, mentions=mentions, own=kinds)
    low = " " + " ".join(_WORD_RE.findall(query.lower())) + " "

    # -- K4 (amendment 6): a kind only another live card has means the question asks for
    #    more than one option of this card can return. That is not this rule's to answer.
    mine = set(catalog.labels())
    for other in other_catalogs:
        foreign = [k for k in asked_kinds(question, other, mentions=mentions) if k not in mine]
        if foreign:
            return LinkChoice(REFUSED, "K4.foreign", asked_kinds=tuple(asked) + tuple(foreign), query=query)

    # -- K4: the asked answer kind narrows the choices (when it leaves any).
    narrowed = [o for o in allowed if o.target in asked] if asked else []
    pool = narrowed or allowed

    # -- K3: a card word is exact evidence.
    named = [o for o in pool if f" {words(o.relation)} " in low]
    if len({(o.relation, o.direction, o.target) for o in named}) == 1 and len(named) == 1:
        return LinkChoice(ACCEPTED, "K3.relation", (named[0],), asked_kinds=asked, query=query)
    if narrowed and len(narrowed) == 1:
        clash = conflicting_relations(query, catalog, narrowed[0])
        if clash:
            # Amendment 7: the kind word points at one option, and the question's own verb is
            # another relation's name ("Which techniques does <a tool> mitigate?").
            return LinkChoice(REFUSED, "K3.conflict", options=(Scored(narrowed[0], 0.0),), asked_kinds=asked,
                              query=query + " | writes " + ",".join(clash))
        return LinkChoice(ACCEPTED, "K3.kind", (narrowed[0],), asked_kinds=asked, query=query)

    # -- K5: score every allowed option by meaning.
    index, options = option_index(catalog, aliases or ALIASES)
    keep = {(o.label, o.relation, o.direction, o.target) for o in pool}
    scored: list[Scored] = []
    for hit in index.search(query, top_k=len(options)):
        o = options[int(hit.entity_id)]
        if (o.label, o.relation, o.direction, o.target) in keep:
            scored.append(Scored(o, float(hit.score)))
    scored.sort(key=lambda s: (-s.score, s.option.label, s.option.relation, s.option.direction, s.option.target))
    if not scored:
        return LinkChoice(NO_MATCH, "K5", asked_kinds=asked, query=query)

    # -- K6 / K7: floor and margin, only once § 7 holds them (G4).
    fit = fitted() if values == "default" else values
    if fit is None:
        return LinkChoice(REFUSED, "G4", options=tuple(scored), asked_kinds=asked, query=query)
    floor, margin = fit
    top = scored[0]
    if top.score < floor:
        return LinkChoice(REFUSED, "K6.floor", options=tuple(scored), asked_kinds=asked, query=query)
    near = [s for s in scored[1:] if s.score >= floor and top.score / s.score < margin]
    if not near:
        return LinkChoice(ACCEPTED, "K6", (top.option,), tuple(scored), asked, query)
    if len(near) == 1:
        return LinkChoice(TIE, "K7", (top.option, near[0].option), tuple(scored), asked, query)
    return LinkChoice(REFUSED, "K7.many", options=tuple(scored), asked_kinds=asked, query=query)


def settle(choice: LinkChoice, run: Any) -> LinkChoice:
    """K7: run both options of a near-tie. Equal results: accepted. Different: no fast answer.

    ``run(option)`` returns the set of entity ids that option reaches from the found entity.
    """
    if choice.status != TIE:
        return choice
    first, second = (frozenset(run(o)) for o in choice.accepted)
    if first == second:
        return LinkChoice(ACCEPTED, "K7.equal", choice.accepted, choice.options, choice.asked_kinds, choice.query)
    return LinkChoice(REFUSED, "K7.differ", (), choice.options, choice.asked_kinds, choice.query)


def reorder(choice: LinkChoice, order: Iterable[tuple[str, str, str]]) -> LinkChoice:
    """K11: the second opinion orders the options in the hint and accepts nothing."""
    rank = {key: i for i, key in enumerate(order)}
    opts = sorted(choice.options, key=lambda s: (rank.get((s.option.relation, s.option.direction, s.option.target),
                                                          len(rank)), choice.options.index(s)))
    return LinkChoice(choice.status, choice.rule, choice.accepted, tuple(opts), choice.asked_kinds, choice.query)


__all__ = ["ACCEPTED", "ALIASES", "ALIAS_MODES", "FITTED", "LinkChoice", "NO_MATCH", "REFUSED", "Scored", "TIE",
           "asked_kinds", "choose", "fitted", "link_on", "option_index", "conflicting_relations", "relation_verbs", "reorder", "settle", "takeover", "verb_phrase", "vstem"]
