#!/usr/bin/env python3
"""The entity ladder: one policy for finding the entity a text names.

Era 2 Step 10, Phase D. The rules are ``docs/era-2-expansion/grounding-and-routing.md``
§ 3 (L1-L10); when this module and that text disagree, this module is wrong.

One function, :func:`ground`, serves both callers (L1): the rules-only fast path
(``scope="question"``) and the ``resolve_entity`` look-up (``scope="phrase"``).
It returns exactly one of five statuses (L2) and the evidence for it.

Nothing here names a graph, a label or a relation: it reads the name index, the
alias properties the graph stores, and the identifier ladder the resolver
already owns. Behind ``ARIADNE_GROUND_LADDER`` (off by default); a caller that
does not check the switch does not reach this module.
"""

from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass, field
from typing import Any, Callable, Iterable

from ..schema import namesearch as ns

FOUND, AMBIGUOUS, CANDIDATES, NONE, NOT_FOUND = "found", "ambiguous", "candidates", "none", "not_found"
STATUSES = (FOUND, AMBIGUOUS, CANDIDATES, NONE, NOT_FOUND)
SCOPES = ("question", "phrase")
#: L7: how many ranked candidates a status carries. Fixed, not fitted.
TOP_K = 8
_ARTICLES = frozenset({"a", "an", "the"})
#: L11: how many words of a question may stay unexplained beside a name. Fitted (§ 7 of the
#: rules document): the largest value with no wrong ``found`` on the fresh tuning half.
REST_MAX = 2
#: Closed-class words: they carry no description of an entity. Fixed, not fitted.
_FUNCTION_WORDS = frozenset("""
a an the this that these those some any all each every both either neither no not
i me my we us our you your he him his she her it its they them their one ones
who whom whose what which where when why how whatever whichever
is are was were be been being am do does did done doing have has had having
can could will would shall should may might must
of to in on for by with from at as about into onto over under above below between among through
during before after against without within across around near off out up down upward downward
and or but nor so if then than because while although though
there here also too very just only still even ever else other another such same own
please thing things something anything everything nothing someone anyone everyone
""".split())
_WORD_RE = re.compile(r"[a-z0-9]+")
_TRUTHY = {"1", "true", "yes", "on"}


def ladder_on() -> bool:
    """``ARIADNE_GROUND_LADDER``, read at call time. Default off. This is the pipeline's reading."""
    return os.environ.get("ARIADNE_GROUND_LADDER", "").strip().lower() in _TRUTHY


def loop_ladder_on() -> bool:
    """The agent loop's reading of ``ARIADNE_GROUND_LADDER``: on unless the switch is set to an off
    value (D-043). Unset means the ladder in the loop and today's look-up in the pipeline."""
    value = os.environ.get("ARIADNE_GROUND_LADDER", "").strip().lower()
    return value == "" or value in _TRUTHY


def none_rule() -> tuple[float, float] | None:
    """L8's fitted floor and gap, or ``None`` while § 7 holds no value (G4).

    Set only from the document's § 7: ``ARIADNE_GROUND_NONE="floor,gap"``.
    """
    raw = os.environ.get("ARIADNE_GROUND_NONE", "").strip()
    if not raw:
        return None
    try:
        floor, gap = (float(x) for x in raw.split(","))
    except ValueError:
        return None
    return floor, gap


@dataclass(frozen=True)
class Match:
    """One entity and the evidence that named it."""

    dataset: str
    entity_id: str
    label: str
    name: str
    how: str  # "id", "name", "alias", "ranked"
    text: str = ""  # the string that matched (the id, the name or the alias)
    score: float = 0.0
    contained: bool = False  # L5: an exact name that is only part of the phrase

    def to_dict(self) -> dict[str, Any]:
        out: dict[str, Any] = {"graph": self.dataset, "id": self.entity_id, "label": self.label,
                               "name": self.name, "how": self.how}
        if self.text and self.text != self.name:
            out["matched"] = self.text
        if self.how == "ranked":
            out["score"] = self.score
        if self.contained:
            out["contained"] = True
        return out


@dataclass(frozen=True)
class Grounding:
    """The ladder's answer: one status and what it rests on (L2, G6)."""

    status: str
    scope: str
    matches: tuple[Match, ...] = ()
    #: L6: exact matches a rule set aside (a kind filter, or name over alias).
    settled: tuple[Match, ...] = ()
    rule: str = ""
    kind_mismatch: bool = False
    #: L3: identifiers written that no live graph holds.
    missing_ids: tuple[str, ...] = ()
    #: L3: identifiers the index could not check (kinds it does not cover).
    unchecked_ids: tuple[str, ...] = ()
    scores: tuple[float, ...] = field(default=())

    @property
    def entity(self) -> Match | None:
        return self.matches[0] if self.status == FOUND and self.matches else None

    @property
    def how(self) -> str:
        return self.matches[0].how if self.status == FOUND and self.matches else ""

    def to_dict(self) -> dict[str, Any]:
        out: dict[str, Any] = {"status": self.status, "scope": self.scope, "rule": self.rule,
                               "matches": [m.to_dict() for m in self.matches]}
        if self.settled:
            out["settled"] = [m.to_dict() for m in self.settled]
        if self.kind_mismatch:
            out["kind_mismatch"] = True
        if self.missing_ids:
            out["missing_ids"] = list(self.missing_ids)
        if self.unchecked_ids:
            out["unchecked_ids"] = list(self.unchecked_ids)
        if self.scores:
            out["scores"] = list(self.scores)
        return out


# --------------------------------------------------------------------------- #
# Exact strings: names and aliases
# --------------------------------------------------------------------------- #


def _alias_keys(props: dict[str, Any]) -> list[str]:
    """The alias properties of a node: ``aliases`` or any key ending in ``aliases``."""
    return sorted(k for k in props if k.lower() == "aliases" or k.lower().endswith("_aliases"))


def _alias_values(value: Any) -> list[str]:
    if isinstance(value, str):
        try:
            value = json.loads(value)
        except ValueError:
            value = [value]
    return [str(a).strip() for a in value or [] if isinstance(a, str) and str(a).strip()]


@dataclass(frozen=True)
class _Entry:
    entity_id: str
    label: str
    name: str
    text: str
    how: str
    words: tuple[str, ...]


class ExactIndex:
    """Every complete name and alias of one dataset, looked up by first word."""

    def __init__(self, entries: Iterable[_Entry]) -> None:
        self.entries = list(entries)
        self.first: dict[str, list[int]] = {}
        self.labels: set[str] = set()
        self.ids: dict[str, tuple[str, str, str]] = {}
        self.loose: dict[str, tuple[str, str, str] | None] = {}
        for i, e in enumerate(self.entries):
            if e.words:      # a name in another alphabet has none: the entity is found by its id only
                self.first.setdefault(e.words[0], []).append(i)
            self.labels.add(e.label)
            if e.how == "name":
                rec = (e.entity_id, e.label, e.name)
                self.ids[e.entity_id] = rec
                key = _id_key(e.entity_id)
                self.loose[key] = None if key in self.loose and self.loose[key] != rec else rec
        #: an id in capitals -> the id as stored
        self.upper = {k.upper(): k for k in self.ids}

    def alias_count(self) -> int:
        return sum(1 for e in self.entries if e.how == "alias")


def _id_key(value: str) -> str:
    return re.sub(r"[^0-9A-Z.]+", "", str(value).upper())


@ns.built_once(maxsize=8)
def exact_index(dataset: str) -> ExactIndex:
    """Names from the shipped name index, aliases from the same snapshot (L4)."""
    entries: list[_Entry] = []
    names: dict[str, str] = {}
    for eid, label, name, _toks in ns.index_for(dataset)._docs:  # noqa: SLF001 - same package
        words = tuple(_WORD_RE.findall(name.lower()))
        if words:
            entries.append(_Entry(eid, label, name, name, "name", words))
            names[eid] = name
    path = ns.REPO / "data" / "graphs" / dataset / "canonical" / "nodes.jsonl"
    labels = {e.entity_id: e.label for e in entries}
    if path.exists():
        for line in path.read_text().splitlines():
            if not line.strip():
                continue
            node = json.loads(line)
            props = node.get("properties") or {}
            raw_id = str(props.get("attack_id") or node.get("id") or "")
            m = re.match(r"^capec:[a-z-]+:(\d+)$", raw_id, re.IGNORECASE)
            eid = f"CAPEC-{m.group(1)}" if m else raw_id
            if eid not in names:
                name = str(node.get("name") or "").strip()
                if not name or ":" in eid:
                    continue
                # The ranked index leaves out an entity with no word it can rank ("DC-9"); it still
                # has an id and a name (L4, amendment 10).
                names[eid], labels[eid] = name, str(node.get("label") or "")
                entries.append(_Entry(eid, labels[eid], name, name, "name", tuple(_WORD_RE.findall(name.lower()))))
            seen = {names[eid].strip().lower()}
            for key in _alias_keys({**node, **props}):
                for alias in _alias_values(props.get(key) or node.get(key)):
                    words = tuple(_WORD_RE.findall(alias.lower()))
                    if not words or alias.lower() in seen:
                        continue  # L4: an alias equal to its own entity's name is ignored
                    seen.add(alias.lower())
                    entries.append(_Entry(eid, labels[eid], names[eid], alias, "alias", words))
    return ExactIndex(entries)


def _exact(dataset: str, text: str, *, schema_words: set[str] | None = None,
           proper_nouns: Iterable[str] | None = None, whole: bool = False) -> list[Match]:
    """Every name and alias of ``dataset`` that ``text`` writes as whole words (L4).

    ``whole``: ``text`` is a phrase given as the name of something, so a one-word name of any length
    matches when it is all of it ("At"). In a sentence such a word is never taken for a name.
    """
    index = exact_index(dataset)
    words = _WORD_RE.findall((text or "").lower())
    low = " " + " ".join(words) + " "
    skip = schema_words or set()
    nouns = set(proper_nouns) if proper_nouns is not None else None
    out: list[Match] = []
    for w in set(words):
        for i in index.first.get(w, ()):
            e = index.entries[i]
            if f" {' '.join(e.words)} " not in low:
                continue
            if e.text.strip().lower() in skip:
                continue  # a schema word of this graph is not a name
            if len(e.words) == 1 and not (whole and len(e.words[0]) < 3 and tuple(words) == e.words):
                written = (e.text.strip() in nouns) if nouns is not None else \
                    ns._standalone_proper_noun(e.text.strip(), text)  # noqa: SLF001
                if not written:
                    continue
            out.append(Match(dataset, e.entity_id, e.label, e.name, e.how, e.text, float(len(e.words))))
    return out


def _drop_nested(matches: list[Match]) -> list[Match]:
    """L4: a match strictly inside a longer match is not a separate mention."""
    def key(m: Match) -> str:
        return " ".join(_WORD_RE.findall(m.text.lower()))

    ordered = sorted(matches, key=lambda m: (-len(key(m)), m.dataset, m.entity_id, m.how != "name"))
    kept: list[Match] = []
    for m in ordered:
        k = key(m)
        if any(len(k) < len(key(o)) and f" {k} " in f" {key(o)} " for o in kept):
            continue
        kept.append(m)
    return kept


def _one_per_entity(matches: list[Match]) -> list[Match]:
    """One match per entity; a name outranks an alias as that entity's evidence."""
    best: dict[tuple[str, str], Match] = {}
    for m in matches:
        k = (m.dataset, m.entity_id)
        if k not in best or (best[k].how != "name" and m.how == "name"):
            best[k] = m
    return sorted(best.values(), key=lambda m: (m.dataset, m.entity_id))


def _covers(match: Match, text: str, kind_words: set[str]) -> bool:
    """L5: does the name equal the phrase, less articles and one kind word at either end?"""
    as_written = _WORD_RE.findall((text or "").lower())
    name = _WORD_RE.findall(match.text.lower())
    words = as_written
    while words and words[0] in _ARTICLES:
        words = words[1:]
    # The phrase as written comes first: the article may be the name's own ("The Matrix").
    for words in (as_written, words):
        if words == name:
            return True
        for n in range(1, 4):  # a kind word may be several words ("attack pattern")
            if len(words) > n and " ".join(words[-n:]) in kind_words and words[:-n] == name:
                return True
            if len(words) > n and " ".join(words[:n]) in kind_words and words[n:] == name:
                return True
    return False


def stem(word: str) -> str:
    """A crude stem, enough to match "mitigations" with "mitigate" loosely: drops common endings."""
    for suffix in ("ing", "ed", "es", "s"):
        if word.endswith(suffix) and len(word) - len(suffix) >= 3:
            return word[: -len(suffix)]
    return word


_VOCAB: dict[str, frozenset[str]] = {}


def card_vocabulary(dataset: str, card: Any) -> frozenset[str]:
    """The stems of every word the card uses: kinds, properties, relations, readings, glosses, aliases."""
    if dataset not in _VOCAB:
        from utils.agent.catalog import catalog_for

        words: set[str] = set()
        for doc in catalog_for(card).search_documents():
            words.update(_WORD_RE.findall(f"{doc['name']} {doc['text']}".lower()))
        _VOCAB[dataset] = frozenset(stem(w) for w in words)
    return _VOCAB[dataset]


def source_words(cards: dict[str, Any]) -> frozenset[str]:
    """Stems of the words that name a live graph: its dataset key and its source name (L11)."""
    out: set[str] = set()
    for ds, card in cards.items():
        name = str((getattr(card, "provenance", None) or {}).get("source_name") or "")
        out.update(_WORD_RE.findall(f"{ds} {name}".lower()))
    return frozenset(stem(w) for w in out)


def live_vocabulary(cards: dict[str, Any]) -> frozenset[str]:
    """L11's explained words: every word of every live card, and the words that name a live graph."""
    out: set[str] = set(source_words(cards))
    for ds, card in cards.items():
        out |= card_vocabulary(ds, card)
    return frozenset(out)


def unexplained(text: str, mentions: Iterable[str], vocabulary: Iterable[str]) -> list[str]:
    """L11: the words of ``text`` that are not a mention, a function word, a number or a card word."""
    words = _WORD_RE.findall((text or "").lower())
    for mention in sorted(mentions, key=len, reverse=True):
        m = _WORD_RE.findall(mention.lower())
        for i in range(len(words) - len(m) + 1):
            if m and words[i:i + len(m)] == m:
                words = words[:i] + words[i + len(m):]
                break
    vocab = set(vocabulary)
    return [w for w in words if w not in _FUNCTION_WORDS and not w.isdigit() and stem(w) not in vocab]


def kind_words(label: str) -> set[str]:
    """A label's own words, singular and plural (``AttackPattern`` -> "attack pattern(s)")."""
    base = " ".join(w.lower() for w in re.findall(r"[A-Z]+(?![a-z])|[A-Z]?[a-z0-9]+", label or ""))
    if not base:
        return set()
    plural = base[:-1] + "ies" if base.endswith("y") else base + ("es" if base.endswith("s") else "s")
    return {base, plural}


# --------------------------------------------------------------------------- #
# The ladder
# --------------------------------------------------------------------------- #


def _decide(exact: list[Match], scope: str, kinds: set[str] | None) -> Grounding:
    """L6: one entity, else the kind filter, else name over alias, else ambiguous."""
    if len(exact) == 1:
        only = exact[0]
        mismatch = bool(kinds) and only.label not in kinds  # L9: never removes the only match
        return Grounding(FOUND, scope, (only,), rule="L4", kind_mismatch=mismatch)
    if kinds:
        allowed = [m for m in exact if m.label in kinds]
        if len(allowed) == 1:
            rest = tuple(m for m in exact if m is not allowed[0])
            return Grounding(FOUND, scope, (allowed[0],), settled=rest, rule="L6.2")
        if len(allowed) > 1:
            exact_rest = tuple(m for m in exact if m not in allowed)
            by_name = [m for m in allowed if m.how == "name"]
            if len(by_name) == 1 and len(allowed) - 1 == sum(1 for m in allowed if m.how == "alias"):
                rest = tuple(m for m in allowed if m is not by_name[0]) + exact_rest
                return Grounding(FOUND, scope, (by_name[0],), settled=rest, rule="L6.3")
            return Grounding(AMBIGUOUS, scope, tuple(allowed), settled=exact_rest, rule="L6.4")
    by_name = [m for m in exact if m.how == "name"]
    if len(by_name) == 1 and len(exact) - 1 == sum(1 for m in exact if m.how == "alias"):
        rest = tuple(m for m in exact if m is not by_name[0])
        return Grounding(FOUND, scope, (by_name[0],), settled=rest, rule="L6.3")
    return Grounding(AMBIGUOUS, scope, tuple(exact), rule="L6.4")


def ground(
    text: str,
    *,
    scope: str,
    datasets: Iterable[str],
    kinds: Iterable[str] | None = None,
    ids: dict[str, tuple[str, ...]] | None = None,
    id_exists: Callable[[str, str], bool | None] | None = None,
    schema_words: dict[str, set[str]] | None = None,
    proper_nouns: Iterable[str] | None = None,
    card_words: dict[str, Iterable[str]] | None = None,
    top_k: int = TOP_K,
) -> Grounding:
    """The status of the entity ``text`` names (L1-L9).

    ``ids`` maps a dataset to the identifiers the caller read out of the text
    with that dataset's own identifier ladder (the ladder does not parse ids
    itself). ``id_exists(dataset, id)`` answers ``True``, ``False`` or ``None``
    (cannot tell); the default asks the name index and cannot tell for a kind
    the index does not hold. ``kinds`` are the allowed kinds of L9: only from
    the caller's explicit kind or an accepted relation.
    """
    if scope not in SCOPES:
        raise ValueError(f"scope must be one of {SCOPES}, not {scope!r}")
    datasets = tuple(datasets)
    keep = {k for k in (kinds or ()) if k} or None

    # -- L3: a written identifier is an identifier, never a name.
    written = {ds: tuple(v) for ds, v in (ids or {}).items() if v}
    if scope == "phrase" and (whole := [m for ds in datasets if (m := _whole_id(ds, text))]):
        # The phrase is an id from end to end. Another entity that has it as its name or alias is not
        # hidden: both are exact evidence, and L6 decides (a kind settles it, else ambiguous).
        said = {(m.dataset, m.entity_id) for m in whole}
        named = [m for ds in datasets
                 for m in _exact(ds, text, schema_words=(schema_words or {}).get(ds), proper_nouns=proper_nouns, whole=True)
                 if (m.dataset, m.entity_id) not in said and _covers(m, text, kind_words(m.label))]
        both = _one_per_entity(whole + named)
        if len(both) > 1 and (named or not written):
            return _decide(both, scope, keep)
        if not written:
            return Grounding(FOUND, scope, (both[0],), rule="L3", kind_mismatch=bool(keep) and both[0].label not in keep)
    if written:
        exists = id_exists or default_id_exists
        found: list[Match] = []
        missing: list[str] = []
        unchecked: list[str] = []
        verdicts: dict[str, dict[str, bool | None]] = {}
        for ds, values in sorted(written.items()):
            for value in values:
                verdicts.setdefault(value, {})[ds] = exists(ds, value)
        for value, per in verdicts.items():
            held = [ds for ds, v in per.items() if v is True]
            if held:
                for ds in held:
                    eid, lab, name = lookup_id(ds, value) or (value, "", "")
                    found.append(Match(ds, eid, lab, name, "id", value))
                continue
            if any(v is False for v in per.values()):
                # the graph whose scheme this is does not hold it; another live graph may (L3)
                other = next(((d, lookup_id(d, value)) for d in datasets if lookup_id(d, value)), None)
                if other:
                    d, (eid, lab, name) = other
                    found.append(Match(d, eid, lab, name, "id", value))
                else:
                    missing.append(value)
                continue
            unchecked.append(value)  # no index can tell: the store decides
            for ds in per:
                found.append(Match(ds, value, "", "", "id", value))
        found = _one_per_entity(found)
        if not found:
            return Grounding(NOT_FOUND, scope, rule="L3", missing_ids=tuple(missing))
        return Grounding(FOUND, scope, tuple(found), rule="L3", missing_ids=tuple(missing),
                         unchecked_ids=tuple(dict.fromkeys(unchecked)),
                         kind_mismatch=bool(keep) and any(m.label and m.label not in keep for m in found))

    # -- L4: complete names and aliases, over every dataset, nested ones dropped.
    exact: list[Match] = []
    for ds in datasets:
        exact.extend(_exact(ds, text, schema_words=(schema_words or {}).get(ds), proper_nouns=proper_nouns,
                            whole=scope == "phrase"))
    exact = _one_per_entity(_drop_nested(exact))
    contained: list[Match] = []
    if scope == "phrase":
        # -- L5: only a name that covers the phrase is exact evidence.
        covering = [m for m in exact if _covers(m, text, kind_words(m.label))]
        contained = [m for m in exact if m not in covering]
        exact = covering
    elif card_words is not None and exact:
        # -- L11: the rest of the question must be accounted for, or the name is
        #    only part of a description of something else.
        mentions = [m.text for m in exact]
        kept = [m for m in exact
                if len(unexplained(text, mentions, card_words.get(m.dataset) or ())) <= REST_MAX]
        contained = [m for m in exact if m not in kept]
        exact = kept
    if exact:
        return _decide(exact, scope, keep)

    # -- L7: ranked search gives candidates, never ``found``.
    ranked: list[Match] = []
    for ds in datasets:
        for c in ns.search_in(ds, text, top_k=top_k, labels=sorted(keep) if keep else None):
            ranked.append(Match(ds, c.entity_id, c.label, c.name, "ranked", "", float(c.score)))
    ranked.sort(key=lambda m: (-m.score, m.dataset, m.entity_id))
    head = [Match(m.dataset, m.entity_id, m.label, m.name, m.how, m.text, m.score, True)
            for m in contained if not keep or m.label in keep]
    seen = {(m.dataset, m.entity_id) for m in head}
    cands = (head + [m for m in ranked if (m.dataset, m.entity_id) not in seen])[:top_k]
    scores = tuple(m.score for m in ranked[:2])
    # -- L8: nothing, or (only once § 7 holds a fitted value) nothing strong enough.
    if not cands:
        return Grounding(NONE, scope, rule="L8", scores=scores)
    fitted = none_rule()
    if fitted is not None and not head and ranked:
        floor, gap = fitted
        top = ranked[0].score
        second = ranked[1].score if len(ranked) > 1 else 0.0
        if top < floor or (gap > 0 and second > 0 and top / second < gap and top < floor * 2):
            return Grounding(NONE, scope, tuple(cands), rule="L8.fitted", scores=scores)
    rule = "L7" if not head else ("L5" if scope == "phrase" else "L11")
    return Grounding(CANDIDATES, scope, tuple(cands), rule=rule, scores=scores)


def _whole_id(dataset: str, text: str) -> Match | None:
    """The entity whose id is all of ``text``, whatever the id looks like: letters only, or digits only.
    Case is ignored as for any written id, and the exact spelling wins; separators are not ignored."""
    index, said = exact_index(dataset), (text or "").strip()
    key = said if said in index.ids else index.upper.get(said.upper())
    return Match(dataset, *index.ids[key], "id", key) if key is not None else None


def lookup_id(dataset: str, value: str) -> tuple[str, str, str] | None:
    """``(id as stored, label, name)`` when the name index holds ``value`` (case and separators ignored)."""
    index = exact_index(dataset)
    if value in index.ids:
        return index.ids[value]
    return index.loose.get(_id_key(value))


_ID_TOKEN_RE = re.compile(r"(?<![A-Za-z0-9])[A-Za-z][A-Za-z\-_.]*\d[A-Za-z0-9\-_.]*(?![A-Za-z0-9])")


def held_ids(text: str, dataset: str) -> tuple[str, ...]:
    """Tokens of ``text`` that are, exactly, the id of an entity the name index holds (L3).

    The resolver's identifier ladder reads the families it was written for. An id of
    any other scheme (a learned one) is still an id when the graph holds it.
    """
    upper = exact_index(dataset).upper
    out: list[str] = []
    for tok in _ID_TOKEN_RE.findall(text or ""):
        tok = tok.rstrip(".-_")
        if tok.upper() in upper and upper[tok.upper()] not in out:
            out.append(upper[tok.upper()])
    return tuple(out)


def default_id_exists(dataset: str, value: str) -> bool | None:
    """Does the graph hold ``value``? ``None`` when the name index cannot tell.

    The index holds the entities a person names. It cannot speak for a kind it
    does not hold (CAPEC's weaknesses and taxonomy entries, for one), so an id
    whose scheme belongs to such a kind is left to the store.
    """
    if lookup_id(dataset, value) is not None:
        return True
    try:
        from utils.specialists.resolve.resolver import infer_label
        from utils.specialists.schema import get_registry

        labels = set(get_registry().labels_for_id(value, dataset=dataset) or ())
        inferred = infer_label(value, dataset)
        if inferred:
            labels.add(inferred)
    except Exception:  # noqa: BLE001 - no registry: cannot tell
        return None
    covered = exact_index(dataset).labels
    if labels and labels <= covered:
        return False
    return None


def longer_names(question: str, match: Match) -> tuple[Match, ...]:
    """L12: the entities whose longer names ``question`` writes wherever it writes the matched one.

    Empty when the question does not write the matched name, writes it on its own somewhere, or writes it
    inside a longer name of the same entity: the match then stands.
    """
    index = exact_index(match.dataset)
    words = tuple(_WORD_RE.findall((question or "").lower()))
    name = tuple(_WORD_RE.findall((match.text or match.name).lower()))
    size = len(name)
    places = [i for i in range(len(words) - size + 1) if words[i:i + size] == name] if name else []
    out: dict[str, Match] = {}
    for i in places:
        over = [e for start in range(i + 1) for n in index.first.get(words[start], ())
                if len((e := index.entries[n]).words) > size and start + len(e.words) >= i + size
                and words[start:start + len(e.words)] == e.words]
        if not over or any(e.entity_id == match.entity_id for e in over):
            return ()
        longest = max(len(e.words) for e in over)
        for e in over:
            if len(e.words) == longest and (e.entity_id not in out or e.how == "name"):
                out[e.entity_id] = Match(match.dataset, e.entity_id, e.label, e.name, e.how, e.text, float(longest))
    return tuple(sorted(out.values(), key=lambda m: m.entity_id))


def reorder(g: Grounding, order: Iterable[str]) -> Grounding:
    """L10: the second opinion reorders candidates and changes nothing else."""
    if g.status != CANDIDATES:
        return g
    rank = {eid: i for i, eid in enumerate(order)}
    ms = sorted(g.matches, key=lambda m: (rank.get(m.entity_id, len(rank)), g.matches.index(m)))
    return Grounding(g.status, g.scope, tuple(ms), g.settled, g.rule, g.kind_mismatch, g.missing_ids,
                     g.unchecked_ids, g.scores)


__all__ = ["AMBIGUOUS", "CANDIDATES", "FOUND", "Grounding", "Match", "NONE", "NOT_FOUND", "SCOPES",
           "REST_MAX", "STATUSES", "TOP_K", "card_vocabulary", "default_id_exists", "exact_index", "ground", "held_ids", "kind_words", "ladder_on", "loop_ladder_on",
           "live_vocabulary", "longer_names", "lookup_id", "none_rule", "reorder", "source_words", "stem", "unexplained"]
