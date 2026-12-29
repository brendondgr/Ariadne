#!/usr/bin/env python3
"""The answer validator (Era 2, Step 11): when is a model's ``finish`` accepted?

The rules are ``docs/era-2-expansion/agent-loop.md`` § 4 (V1-V11); when this module and that
text disagree, this module is wrong. A :class:`Validator` is the loop's checker
(:data:`utils.agent.loop.Checker`): it reads the run's log, its handle store, the card and the
name index, and returns a :class:`~utils.agent.loop.Verdict`. It calls no model (V8), with three
exceptions: V5, about to refuse a kind, asks the run's own model which kind the question wants; V11, off by
default, asks it which way round the question means a link; and
under the ``validator+decision`` stop rule it may ask the one decision model it was given, which can
only send an answer back (V7).

What it cannot see is written in § 7 of the rules: a wrong entity of the right kind, a sibling
relation or a reversed direction that returns the right kind. Those are measured, not claimed.
"""

from __future__ import annotations

import json
import os
import re
import threading
import time
from collections.abc import Callable, Iterable
from typing import Any

from utils.agent import errors as E
from utils.agent.catalog import Catalog, words
from utils.agent.contracts import AgentRequest
from utils.agent.handles import HandleStore, SetRecord
from utils.agent.log import Event
from utils.agent.loop import STOP_RULES, Verdict, cited, handles_exist

#: ``judge(messages, tools) -> reply``: the run's own model (V5).
Judge = Callable[[list[dict[str, Any]], list[dict[str, Any]]], Any]

#: The question V5 asks before it refuses. Measured as written (Step 14, 2026-12-26: 130 cases, five
#: passes); a change of wording is a new measurement.
KIND_SYSTEM = """You read one question that was put to a graph database, and a list of kinds of things the graph holds.
Say which one kind the question asks for: the kind of the things a correct answer would list.
A question may also mention other kinds, for example to say where to start, what the things are connected to, or what condition they meet. Those are not the kind it asks for.
The question may be in any language and may use other words than the names in the list.
If the question does not settle it, say so.
Reply with one line only: the name of one kind exactly as listed, or: cannot tell"""
KIND_USER = "Question: {q}\n\nKinds:\n{kinds}\n\nWhich kind does the question ask for?"
CANNOT_TELL, UNREADABLE, LOST = "cannot tell", "unreadable", "lost"
#: how often a judge call with no usable reply is made before it counts as lost
KIND_TRIES = 3

#: V11 is off unless this is ``on`` (the operator decides after Step 14's second round)
V11_SWITCH = "ARIADNE_AGENT_V11"
#: The question V11 asks. Measured as written (Step 14, 2026-12-27: 154 cases, both orders); a change of
#: wording is a new measurement.
WAY_SYSTEM = ("You read questions about a graph. A link has a name and points from one entity to another. "
              "Say which way round the question means it.")
WAY_USER = """Question: {q}

The link is named {rel}. One of its ends is {s}. The question asks for the entities at the other end. Which statement fits what the question asks for?
A: {a}
B: {b}
C: the link means the same in both directions, so either way round answers the question
D: cannot tell

Think about what the link's name says of the entity it points FROM and the entity it points TO. Reply with one letter."""
#: seconds for V11's two calls together, asked at the same time: the 99th percentile of the replies that
#: arrived in the measurement (149 s), rounded up. A reply that is not there by then says nothing.
WAY_SECONDS = 150.0
EITHER, LATE = "either", "late"
WAY_MEMBERS = 5         # members named in V11's sentence; the caller gets the whole set as ``related``


def _key(i: Any) -> str:
    return str(i).strip().upper()


def _plain(v: Any) -> Any:
    """A value in one spelling: a list as a sorted list of strings, anything else as a string."""
    if isinstance(v, (list, tuple, set)):
        return sorted(str(x).strip() for x in v)
    return str(v).strip()


def _same(a: Any, b: Any) -> bool:
    x, y = _plain(a), _plain(b)
    if isinstance(x, list) != isinstance(y, list):
        x, y = (x if isinstance(x, list) else [x]), (y if isinstance(y, list) else [y])
    if x == y:
        return True
    try:
        return not isinstance(x, list) and float(x) == float(y)
    except (TypeError, ValueError):
        return False


def _begins(shown: Any, stated: Any) -> bool:
    """Is ``stated`` how the shown start of a long value begins? A list may be stated by its first items."""
    x, y = ([str(i).strip() for i in (v if isinstance(v, list) else [v])] for v in (shown, stated))
    if not y or len(y) > len(x):
        return False
    last = y[-1].rstrip(".…").strip()
    return bool(last) and x[:len(y) - 1] == y[:-1] and x[len(y) - 1].startswith(last)


class Validator:
    """V1-V11. ``held_ids(text)`` gives the identifiers a text writes that the graph holds;
    ``store_ids(written)`` gives the store's spelling of one. Both default to "none known"."""

    def __init__(self, catalog: Catalog, *, stop_rule: str = "validator",
                 held_ids: Callable[[str], Iterable[str]] | None = None,
                 store_ids: Callable[[str], Iterable[str]] | None = None,
                 decide: Callable[[AgentRequest, dict[str, Any], list[SetRecord]], bool | None] | None = None,
                 judge: Judge | None = None,
                 names: Callable[[list[str]], dict[str, str]] | None = None,
                 whole: Callable[[str, str], Any] | None = None) -> None:
        if stop_rule not in STOP_RULES:
            raise ValueError(f"stop_rule must be one of {STOP_RULES}")
        self.catalog = catalog
        self.stop_rule = stop_rule
        self._held = held_ids or (lambda text: ())
        self._store = store_ids or (lambda written: (written,))
        self._decide = decide
        self._judge = judge
        self._names = names or (lambda ids: {})
        self._whole = whole or (lambda written, prop: None)
        self._ways: dict[tuple[str, str, str], tuple[str, str]] = {}
        self._judged: dict[tuple[str, tuple[str, ...], tuple[str, ...]], tuple[bool, tuple[str, str]]] = {}

    @classmethod
    def for_tools(cls, tools: Any, **kw: Any) -> "Validator":
        """A validator over a run's :class:`~utils.agent.tools.Tools` (its card, name index and store)."""
        def held(text: str) -> tuple[str, ...]:
            if not getattr(tools, "name_dataset", None):
                return ()
            from utils.specialists.resolve import ladder

            try:
                return tuple(ladder.held_ids(text, tools.name_dataset))
            except Exception:  # noqa: BLE001 - no name index for this graph: nothing is known to be an id
                return ()

        def names(ids: list[str]) -> dict[str, str]:
            from utils.agent.answer import names_of

            return names_of(tools.backend, ids) if tools.backend is not None else {}

        return cls(tools.catalog, held_ids=held, store_ids=tools.store_ids_for, names=names, whole=tools.whole_value, **kw)

    # ------------------------------------------------------------------ #

    def __call__(self, request: AgentRequest, args: dict[str, Any], events: list[Event],
                 handles: HandleStore) -> Verdict:
        v = handles_exist(request, args, events, handles)                       # V2
        if not v.ok or self.stop_rule == "model":
            return v
        records = [handles.get(h) for h in cited(args)]
        if not records and _refused_before(events, "V11"):   # it takes the way V11 offered: nothing that way round
            turned = _turned(events, handles, self.catalog, _last_refused(events, "V11"))
            if turned is not None:
                said = self._other_way(turned)
                return Verdict(True, "V11", "no set cited after V11 refused", status="insufficient", reason=said, said=said,
                               related=(turned.handle,))
        if not records and _refused_before(events, "V10"):   # it takes the way V10 offered: nothing found
            detail = next(str(e.payload.get("detail")) for e in reversed(events)
                          if e.type == "validator" and e.payload.get("rule") == "V10")
            return Verdict(True, "V10", detail, status="insufficient", reason=detail, said=_sentence(detail))
        facts = _Facts(events)
        for step in (self._v3, self._v4):
            v = step(request, args, records, facts)
            if v is not None and (not v.ok or v.status == "insufficient"):
                return v
        values = tuple(self._given_whole(self._confirmed(args, facts), facts))
        # V9 before V5: a finish that only reports an explained emptiness must not be sent looking for
        # a set of the asked kind, which is then cited as if it were the answer
        if os.environ.get("ARIADNE_AGENT_V9", "on") != "off":  # a measurement control only; on by default
            v = self._v9(request, args, records, facts, handles, values)
            if v is not None:
                return v
        v = self._v10(request, records, events, handles)
        if v is not None:
            return v
        v = self._v5(request, args, records, facts)
        if v is not None:
            return v
        if self.stop_rule == "validator+decision" and self._decide is not None:  # V7
            if self._decide(request, args, records) is False:
                detail = "the cited sets do not answer the question as asked"
                return Verdict(False, "V7", detail, refusal=E.refusal(
                    "invalid_request", detail,
                    "re-read the question; build the set it asks for, or say what is missing with not_expressible",
                    [E.problem("handles", cited(args))], rule="V7"))
        # V11 last: an answer it stops was accepted by every other rule, so the log shows what it would have been
        asked = ""
        if os.environ.get(V11_SWITCH, "off") == "on" and self._judge is not None:
            v, asked = self._v11(request, records, events, handles)
            if v is not None:
                return v
        return Verdict(True, "V5", "; ".join(x for x in (facts.judged, asked) if x), values=values)

    def unfinished(self, request: AgentRequest, args: dict[str, Any], events: list[Event], handles: HandleStore) -> Verdict:
        """X12: a finish that says it is no full answer. It claims none, but the identifiers it writes are checked (V4)."""
        v = self._v4(request, args, [handles.get(h) for h in cited(args)], _Facts(events)) if self.stop_rule != "model" else None
        return v if v is not None else Verdict(True, "X12", "it says that it is no full answer", status="insufficient")

    # -- V3 ------------------------------------------------------------- #

    def _v3(self, request: AgentRequest, args: dict[str, Any], records: list[SetRecord],
            facts: "_Facts") -> Verdict | None:
        if not records:
            if facts.empties:
                last = facts.empties[-1]
                return Verdict(True, "V3", "no set cited; the store explained an empty result",
                               status="insufficient", reason=str(last.get("detail") or "the store found nothing"))
            detail = "the answer cites no set, and the store has not said that anything is empty"
            return Verdict(False, "V3", detail, refusal=E.refusal(
                "invalid_request", detail,
                "cite the handles of the sets the answer rests on; if the tools cannot express the question, "
                "call not_expressible", [E.problem("handles", [])], rule="V3"))
        for r in records:
            if r.ids or r.total:
                continue
            if r.origin.get("op") and r.complete:
                continue                                    # none in both, none left: the emptiness is the answer
            detail = f"{r.handle} has no member, and nothing explains why"
            return Verdict(False, "V3", detail, refusal=E.refusal(
                "invalid_request", detail, "cite a set that has members, or finish citing no set once a tool has "
                "said the result is empty", [E.problem("handles", r.handle)], rule="V3"))
        return None

    # -- V4 ------------------------------------------------------------- #

    def _stored(self, written: str) -> set[str]:
        try:
            return {_key(written)} | {_key(i) for i in self._store(written)}
        except Exception:  # noqa: BLE001 - a store that cannot translate leaves the written form
            return {_key(written)}

    def _v4(self, request: AgentRequest, args: dict[str, Any], records: list[SetRecord],
            facts: "_Facts") -> Verdict | None:
        text = str(args.get("answer") or "")
        written = list(dict.fromkeys(self._held(text)))
        held_keys = {_key(w) for w in written}
        # an identifier the graph does not hold must still have come from the question or the graph
        seen = _key(request.question) + " " + facts.seen
        invented = [tok for tok in dict.fromkeys(_id_tokens(text))
                    if _key(tok) not in held_keys and _key(tok) not in seen]
        if written or invented:
            allowed = {_key(i) for r in records for i in r.ids} | {_key(i) for i in facts.named}
            for q in self._held(request.question):
                allowed |= self._stored(q)
            for a in list(facts.named):
                allowed |= self._stored(a)
            for v in facts.read_texts:                      # an id inside a value this run read
                for i in self._held(v):
                    allowed |= self._stored(i)
            outside = [w for w in written if not (self._stored(w) & allowed)] + invented
            if outside:
                detail = f"the answer names {outside}, which no cited set holds"
                return Verdict(False, "V4", detail, refusal=E.refusal(
                    "invalid_request", detail,
                    "cite the set that holds them, or leave them out: the caller is given every member of the "
                    "cited sets", [E.problem("answer", outside)], rule="V4"))
        for val in args.get("values") or []:
            if not isinstance(val, dict):
                continue
            ids, prop = self._stored(str(val.get("id"))), str(val.get("property"))
            read = facts.value(ids, prop)
            if facts.shortened(ids, prop):
                if _same(read, val.get("value")) or _begins(read, val.get("value")):
                    continue
                detail = f"the stated value of {prop!r} of {val.get('id')!r} is not how the value this run read begins"
                return Verdict(False, "V4", detail, refusal=E.refusal(
                    "invalid_request", detail, "read the entity with describe, and state the value it shows",
                    [E.problem("values", val)], rule="V4"))
            if read is _MISSING or not _same(read, val.get("value")):
                shown = "nothing read" if read is _MISSING else repr(read)
                detail = (f"the stated value {val.get('property')!r} of {val.get('id')!r} is {val.get('value')!r}, "
                          f"but this run read {shown}")
                return Verdict(False, "V4", detail, refusal=E.refusal(
                    "invalid_request", detail, "read the entity with describe, and state the value it shows",
                    [E.problem("values", val)], rule="V4"))
        return None

    def _confirmed(self, args: dict[str, Any], facts: "_Facts") -> list[dict[str, Any]]:
        out = []
        for val in args.get("values") or []:
            if isinstance(val, dict):
                read = facts.value(self._stored(str(val.get("id"))), str(val.get("property")))
                if read is not _MISSING:
                    out.append({"id": str(val.get("id")), "property": str(val.get("property")), "value": read})
        return out

    def _given_whole(self, values: list[dict[str, Any]], facts: "_Facts") -> list[dict[str, Any]]:
        """P5: a value ``describe`` showed only the start of is read again, whole. One that cannot be read is left out:
        a part is never given as the value."""
        out = []
        for v in values:
            if facts.shortened(self._stored(v["id"]), v["property"]):
                try:
                    whole = self._whole(v["id"], v["property"])
                except Exception:  # noqa: BLE001 - the store did not answer; the notice still says what was read
                    whole = None
                if whole is None:
                    continue
                v = {**v, "value": whole}
            out.append(v)
        return out

    # -- V5 ------------------------------------------------------------- #

    def asked(self, question: str, facts: "_Facts") -> set[str]:
        """The kinds the question writes, other than the kind of the entity it starts from."""
        from utils.agent.link_choice import asked_kinds

        own = set(facts.own_kinds)
        kinds = set(asked_kinds(question, self.catalog, mentions=sorted(facts.mentions)))
        own_words = {words(k) for k in own}
        return {k for k in kinds if k not in own and not any(f" {words(k)} " in f" {w} " for w in own_words)}

    def _v5(self, request: AgentRequest, args: dict[str, Any], records: list[SetRecord],
            facts: "_Facts") -> Verdict | None:
        asked = self.asked(request.question, facts)
        if not asked:
            return None
        if self._confirmed(args, facts):
            return None                                     # the answer is a value it read, not a set
        labels = set(self.catalog.labels())
        got: set[str] = set()
        for r in records:
            kinds = facts.kinds.get(r.handle) or {k for k in str(r.kind).split("|") if k}
            if not kinds or not kinds <= labels:
                return None                                 # kinds the run does not know are no evidence
            got |= kinds
        # a kind whose name holds the asked kind's words is that kind, more narrowly named
        if any(f" {words(a)} " in f" {words(g)} " for a in asked for g in got):
            return None
        detail = f"the question asks for {sorted(asked)}, and the cited sets hold {sorted(got)}"
        if self._judge is not None and self._kind_is_wanted(request.question, asked, got, facts):
            return None
        return Verdict(False, "V5", "; ".join(x for x in (detail, facts.judged) if x), refusal=E.choice(
            "invalid_request", detail, "handles", cited(args), sorted(asked), what="a set of one of these kinds",
            hint="expand to that kind (to_label), then cite the set it returns", rule="V5"))

    def _gloss(self, kind: str) -> str:
        if hasattr(self.catalog, "gloss"):
            return str(self.catalog.gloss(kind) or "")
        model = getattr(self.catalog, "model", None)
        return str(getattr(model.labels.get(kind), "gloss", "") or "") if model is not None else ""

    def _ask_kind(self, question: str, kinds: list[str]) -> tuple[str, int]:
        """One reply of the run's model: a listed kind, ``cannot tell``, unreadable or lost; and the calls made."""
        lines = "\n".join(f"- {k}: {g}" if (g := self._gloss(k)) else f"- {k}" for k in kinds)
        messages = [{"role": "system", "content": KIND_SYSTEM},
                    {"role": "user", "content": KIND_USER.format(q=question, kinds=lines)}]
        for n in range(1, KIND_TRIES + 1):
            try:
                reply = self._judge(messages, [])                                           # type: ignore[misc]
            except Exception:  # noqa: BLE001, S112 - a judge that fails has said nothing
                continue
            text = str(getattr(reply, "text", "") or "").strip()
            if getattr(reply, "status", "") == "ok" and text:
                return _kind_said(text, kinds), n
        return LOST, KIND_TRIES

    def kind_asked(self, question: str, kinds: list[str]) -> str:
        """One reply to V5's question about any question and kinds, for whoever needs it read the same way."""
        return self._ask_kind(question, kinds)[0]

    def _kind_is_wanted(self, question: str, asked: set[str], got: set[str], facts: "_Facts") -> bool:
        """Does the run's model, asked twice with the kinds in opposite order, name a cited kind both times?

        It sees the question and the kinds, not the answer, the path or which kinds are cited. What it
        said, the calls and their seconds go into the verdict (:func:`judged` reads them back)."""
        key = (question, tuple(sorted(asked)), tuple(sorted(got)))
        calls, started = 0, time.monotonic()
        if key not in self._judged:
            kinds = sorted(asked | got)
            (one, a), (two, b) = self._ask_kind(question, kinds), self._ask_kind(question, kinds[::-1])
            calls = a + b
            self._judged[key] = (one in got and two in got, (one, two))
        wanted, replies = self._judged[key]
        facts.judged = JUDGED.format(*replies, calls, time.monotonic() - started)
        return wanted


    # -- V9 ------------------------------------------------------------- #

    @staticmethod
    def _named_step(kind: str, asked: set[str], own: set[str]) -> bool:
        """A step in between is the question's own when it is a kind the question asks for, or a kind
        named more narrowly than one it asks for or starts from (sub-techniques, for techniques)."""
        if kind in asked:
            return True
        w = f" {words(kind)} "
        return any(k != kind and f" {words(k)} " in w for k in asked | own)

    def _v9(self, request: AgentRequest, args: dict[str, Any], records: list[SetRecord], facts: "_Facts",
            handles: HandleStore, values: tuple[dict[str, Any], ...]) -> Verdict | None:
        """An explained emptiness is not answered around: the run ends ``insufficient`` and the
        cited sets go to the caller as related sets, not as the answer."""
        if not facts.empty_calls or not records or values:
            return None
        why = "the store found nothing for the link the question asks for"
        cited_handles = tuple(r.handle for r in records)
        starts = [r for r in records if r.origin.get("tool") == "resolve_entity"]
        if len(starts) == len(records):                     # (a) only the entity the question starts from
            for a, c in reversed(facts.empty_calls):
                if _from_of(a, records):
                    return Verdict(True, "V9", "the answer cites only the entity it started from, after the store "
                                   "explained an empty result from it", status="insufficient",
                                   reason=str(c.get("detail") or why), related=cited_handles)
            return None
        asked = self.asked(request.question, facts)
        for a, c in facts.empty_calls:                      # (b) the same link, reached from somewhere else
            x = a.get("from")
            if not isinstance(x, str):
                continue
            rel, label = a.get("relation"), a.get("to_label")
            for r in records:
                o = r.origin
                if o.get("tool") != "expand" or o.get("from") == x:
                    continue
                kinds = facts.kinds.get(r.handle) or {k for k in str(r.kind).split("|") if k}
                if not ((rel and o.get("relation") == rel) or (label and label in kinds)):
                    continue
                between = _between(handles, o.get("from"), x)
                if between is None:
                    continue                                # not reached from the set that was empty
                if any(self._named_step(k, asked, facts.own_kinds) for b in between for k in str(b.kind).split("|")):
                    continue                                # the question itself names the step in between
                detail = (f"{r.handle} was reached through {[b.handle for b in between]} after the store "
                          f"explained an empty result for the same link from {x}")
                return Verdict(True, "V9", detail, status="insufficient",
                               reason=str(c.get("detail") or why) + "; the sets it reached another way are "
                               "given as related, not as the answer", related=cited_handles)
        return None


    # -- V10 ------------------------------------------------------------ #

    def _v10(self, request: AgentRequest, records: list[SetRecord], events: list[Event],
             handles: HandleStore) -> Verdict | None:
        """The question writes the identifiers of two entities, and the run never found a way from one to
        another: the answer cannot rest on a link between them. Refused once, then ``insufficient``."""
        written = {w: self._stored(w) for w in dict.fromkeys(self._held(request.question))}
        ends: list[tuple[str, set[str]]] = []
        for w, keys in written.items():
            if not any(keys & k for _, k in ends):          # two spellings of one entity are one
                ends.append((w, keys))
        if len(ends) < 2:
            return None
        reach = _reach(handles, [k for _, k in ends], self._stored)
        if reach is None or any(len(v) > 1 for v in reach.values()):
            return None
        if any(_compares(handles, r, reach) for r in records):
            return None                                     # "both", "but not": a comparison needs no link
        names = " and ".join(w for w, _ in ends)
        detail = f"this run found no link between {names}"
        if _refused_before(events, "V10"):
            return Verdict(True, "V10", detail, status="insufficient", reason=detail, said=_sentence(detail),
                           related=tuple(r.handle for r in records))
        return Verdict(False, "V10", detail, refusal=E.refusal(
            "invalid_request", detail, "expand from one of them, one entity at a time, until a set holds the other or both "
            "reach the same entity, and cite the sets on the way; or finish citing no set and say that no link was found",
            [E.problem("answer", [w for w, _ in ends])], rule="V10"))


    # -- V11 ------------------------------------------------------------ #

    def _v11(self, request: AgentRequest, records: list[SetRecord], events: list[Event],
             handles: HandleStore) -> tuple[Verdict | None, str]:
        """The store found nothing one way round, and the answer cites the same link the other way: the
        run's model is asked, twice at the same time and in opposite order, which way the question means.
        Refused only when both replies name the empty way. The verdict's detail holds both replies."""
        turned = _turned(events, handles, self.catalog, [r.handle for r in records])
        if turned is None:
            return None, ""
        key = (request.question, turned.relation, turned.shown)
        started = time.monotonic()
        new = key not in self._ways
        if new:
            self._ways[key] = self._ask_way(*key)
        one, two = self._ways[key]
        asked = WAYS.format(turned.relation, turned.empty, one, two, 2 if new else 0, time.monotonic() - started)
        if not one == two == turned.empty:
            return None, asked
        said = self._other_way(turned)
        if _refused_before(events, "V11"):
            return Verdict(True, "V11", asked, status="insufficient", reason=said, said=said,
                           related=tuple(r.handle for r in records)), asked
        detail = f"the question asks for {turned.relation} the way round that the store found empty; {asked}"
        return Verdict(False, "V11", detail, refusal=E.refusal(
            "invalid_request", f"{turned.handle} holds the link the other way round. {said}",
            "the other way round does not answer the question: finish citing no set and say that the graph holds "
            "nothing the way it was asked, or look for the answer by another link",
            [E.problem("handles", turned.handle)], rule="V11")), asked

    def _ask_way(self, question: str, rel: str, start: str) -> tuple[str, str]:
        """Both replies: ``in``, ``out``, ``either``, ``cannot tell``, ``lost`` (no usable reply) or ``late``
        (none within :data:`WAY_SECONDS`). A late call cannot be stopped; what it says later is not read."""
        out, inn = f"{start} -[{rel}]-> the entities asked for", f"the entities asked for -[{rel}]-> {start}"
        got = [LATE, LATE]

        def one(n: int, a: str, b: str, said: dict[str, str]) -> None:
            try:
                reply = self._judge([{"role": "system", "content": WAY_SYSTEM},                 # type: ignore[misc]
                                     {"role": "user", "content": WAY_USER.format(q=question, rel=rel, s=start, a=a, b=b)}], [])
                m = re.search(r"\b([ABCD])\b", str(getattr(reply, "text", "") or "").upper())
                got[n] = said[m[1]] if m and getattr(reply, "status", "") == "ok" else LOST
            except Exception:  # noqa: BLE001 - a judge that fails has said nothing
                got[n] = LOST

        same = {"C": EITHER, "D": CANNOT_TELL}
        calls = [threading.Thread(target=one, args=args, daemon=True) for args in (
            (0, out, inn, {"A": "out", "B": "in", **same}), (1, inn, out, {"A": "in", "B": "out", **same}))]
        until = time.monotonic() + WAY_SECONDS
        for c in calls:
            c.start()
        for c in calls:
            c.join(max(0.0, until - time.monotonic()))
        return got[0], got[1]

    def _other_way(self, t: "_Turned") -> str:
        """What the graph does not say and what it does say instead, in the rule's own words."""
        shown = [*t.start[:WAY_MEMBERS], *t.members[:WAY_MEMBERS]]
        try:
            names = self._names(shown)
        except Exception:  # noqa: BLE001 - without names the identifiers stand
            names = {}

        def text(ids: tuple[str, ...], least: str = "") -> str:
            shown = ", ".join(names.get(i) or i for i in ids[:WAY_MEMBERS])
            more = " and others" if len(ids) > WAY_MEMBERS else ""
            return f"{shown}{more} ({least}{len(ids)} in total)" if len(ids) > 1 else shown

        s, far = text(t.start), text(t.members, "" if t.complete else "at least ")
        one = "one" if len(t.members) == 1 else "some"
        way, held = ("pointing to", f"{s} {t.relation} {far}") if t.empty == "in" else ("going out from", f"{far} {t.relation} {s}")
        return f"I found no {t.relation} link {way} {s}. The graph does have {one} the other way round: {held}."


class _Turned:
    """A cited set that rests on a link the store found empty the other way round, from the same start."""

    def __init__(self, handle: str, relation: str, empty: str, start: tuple[str, ...], members: tuple[str, ...],
                 complete: bool = True) -> None:
        self.handle, self.relation, self.empty, self.start, self.members = handle, relation, empty, start, members
        self.complete = complete
        self.shown = "|".join(sorted(_way_key(i) for i in start)[:2])


def _way_key(i: Any) -> str:
    return re.sub(r"[^A-Z0-9.]+", "-", str(i).upper())


_ONLY_WAY = re.compile(r"exists here only as direction=(in|out)")


def _turned(events: list[Event], handles: HandleStore, catalog: Any, cited_handles: list[str]) -> _Turned | None:
    """The first cited set that comes from an expand whose relation, turned round at the same start, the
    store found empty, when the relation joins a kind to itself: both ways then give the same kind, and
    only the question's wording tells them apart. A set filtered or combined from such a set rests on it too."""
    options = getattr(catalog, "options", None)
    if options is None:                                     # several graphs: no one card to read the link from
        return None
    held = set(handles.handles())

    def start(f: Any) -> tuple[str, ...]:
        if isinstance(f, str) and f in held:
            return tuple(handles.get(f).ids)
        return tuple(str(i) for i in (f if isinstance(f, list) else [f]))

    calls = {e.payload["id"]: e.payload for e in events if e.type == "tool_call"}
    empty: dict[tuple[str, str, frozenset[str]], None] = {}
    for e in events:
        c = e.payload.get("content") if e.type == "tool_result" and e.payload.get("name") == "expand" else None
        if not isinstance(c, dict) or c.get("code") != "empty":
            continue
        a = (calls.get(e.payload["id"]) or {}).get("arguments") or {}
        d = a.get("direction")
        if not d and (m := _ONLY_WAY.search(str(c.get("fix")))):
            d = _BACK[m[1]]
        if d in _BACK and a.get("relation"):
            empty[a["relation"], d, frozenset(_way_key(i) for i in start(a.get("from")))] = None
    if not empty:
        return None
    for h in cited_handles:
        todo, seen = [h], set()
        while todo:
            h2 = todo.pop()
            if h2 in seen or h2 not in held:
                continue
            seen.add(h2)
            r = handles.get(h2)
            o = r.origin
            if o.get("tool") == "expand" and o.get("direction") in _BACK:
                rel, way, ids = o["relation"], _BACK[o["direction"]], start(o.get("from"))
                same_kind = any(x.relation == rel and x.target == k for k in str(r.kind).split("|") for x in options(k))
                if same_kind and ids and (rel, way, frozenset(_way_key(i) for i in ids)) in empty:
                    return _Turned(h, rel, way, ids, tuple(r.ids), r.complete)
            todo += [x for x in [o.get("set"), *(o.get("inputs") or [])] if isinstance(x, str)]
    return None


_BACK = {"in": "out", "out": "in"}


def _last_refused(events: list[Event], rule: str) -> list[str]:
    """The handles cited by the last finish that ``rule`` refused."""
    call = next((e.payload.get("call_id") for e in reversed(events)
                 if e.type == "validator" and not e.payload.get("ok") and e.payload.get("rule") == rule), None)
    for e in events:
        for c in (e.payload.get("tool_calls") or []) if e.type == "model_call" else []:
            if c.get("id") == call and isinstance(c.get("arguments"), dict):
                return cited(c["arguments"])
    return []


def _sentence(text: str) -> str:
    return text[:1].upper() + text[1:] + "."


def _refused_before(events: list[Event], rule: str) -> bool:
    """Did ``rule`` refuse an earlier finish of this run? The one being checked now does not count, also
    when a resumed run checks it again: the model has not spoken since."""
    asked_again = False
    for e in reversed(events):
        if e.type == "model_call":
            asked_again = True
        if asked_again and e.type == "validator" and not e.payload.get("ok") and e.payload.get("rule") == rule:
            return True
    return False


def _reach(handles: HandleStore, ends: list[set[str]],
           stored: Callable[[str], set[str]]) -> dict[str, frozenset[int]] | None:
    """For each entity the run reached, which of ``ends`` it is known to be linked to, step by step.

    A member of an expanded set is linked to what **every** member it was expanded from is linked to: one
    expand from two entities does not say which of them gave which member. ``None`` after a join of two
    graphs, which does not say it either."""
    recs = [handles.get(h) for h in handles.handles()]
    if any(r.origin.get("tool") == "join" for r in recs):
        return None
    ids = {r.handle: [_key(i) for i in r.ids] for r in recs}
    known = {i for v in ids.values() for i in v}
    reach: dict[str, frozenset[int]] = {k: frozenset({n}) for n, keys in enumerate(ends) for k in keys}

    def one(i: str) -> str:
        k = _key(i)
        return k if k in known or k in reach else next((s for s in sorted(stored(i)) if s in known or s in reach), k)

    steps = []
    for r in recs:
        if r.origin.get("tool") == "expand":
            f = r.origin.get("from")
            start = ids.get(f) if isinstance(f, str) and f in ids else [one(str(i)) for i in (f if isinstance(f, list) else [f])]
            if start:
                steps.append((start, ids[r.handle]))
    none: frozenset[int] = frozenset()
    moved = True
    while moved:
        moved = False
        for start, far in steps:
            got = frozenset.intersection(*(reach.get(i, none) for i in start))
            back = [(start[0], reach.get(far[0], none))] if len(start) == 1 and len(far) == 1 else []
            for i, new in [*((i, got) for i in far), *back]:
                if not new <= reach.get(i, none):
                    reach[i] = reach.get(i, none) | new
                    moved = True
    return reach


def _compares(handles: HandleStore, rec: SetRecord, reach: dict[str, frozenset[int]]) -> bool:
    """Is ``rec`` made by a set operation on what two of the named entities reach?"""
    held, seen, todo = set(handles.handles()), set(), [rec]
    while todo:
        r = todo.pop()
        if r.handle in seen:
            continue
        seen.add(r.handle)
        inputs = [handles.get(h) for h in r.origin.get("inputs") or [] if h in held]
        sides = [frozenset().union(*(reach.get(_key(i), frozenset()) for i in x.ids)) for x in inputs]
        if len(frozenset().union(*sides)) > 1 if sides else False:
            return True
        todo += inputs + [handles.get(h) for h in (r.origin.get("set"),) if isinstance(h, str) and h in held]
    return False


def _from_of(a: dict[str, Any], records: list[SetRecord]) -> bool:
    """Whether an expand's ``from`` is one of these sets, by handle or by its ids."""
    x = a.get("from")
    if isinstance(x, str):
        return any(r.handle == x for r in records)
    if isinstance(x, list) and x:
        ids = {_key(i) for r in records for i in r.ids}
        return {_key(i) for i in x} <= ids
    return False


def _between(handles: HandleStore, start: Any, target: str) -> list[SetRecord] | None:
    """The sets from ``start`` back to (not including) ``target`` along ``from``; None when
    ``start`` does not come from ``target``."""
    held, out, h = set(handles.handles()), [], start
    while isinstance(h, str) and h in held and len(out) < 32:
        if h == target:
            return out or None
        r = handles.get(h)
        out.append(r)
        h = r.origin.get("from")
    return None


#: how a verdict's detail carries what the judge said (V5, V6)
JUDGED = "asked which kind the question wants: [{}] [{}] ({} calls, {:.2f} s)"
_JUDGED_RE = re.compile(r"asked which kind the question wants: \[(.*?)\] \[(.*?)\] \((\d+) calls, ([\d.]+) s\)")


def judged(detail: str) -> dict[str, Any] | None:
    """What V5's judge said, from a logged verdict's ``detail``; ``None`` when it was not asked."""
    m = _JUDGED_RE.search(detail or "")
    return None if m is None else {"replies": [m[1], m[2]], "calls": int(m[3]), "seconds": float(m[4])}


#: how a verdict's detail carries what V11 asked and heard (V6): the link, its empty way, both replies
WAYS = "asked which way round the question means {}, empty as {}: [{}] [{}] ({} calls, {:.2f} s)"
_WAYS_RE = re.compile(r"asked which way round the question means (.+?), empty as (in|out): \[(.*?)\] \[(.*?)\] "
                      r"\((\d+) calls, ([\d.]+) s\)")


def way_judged(detail: str) -> dict[str, Any] | None:
    """What V11 heard, from a logged verdict's ``detail``; ``None`` when it did not ask."""
    m = _WAYS_RE.search(detail or "")
    return None if m is None else {"relation": m[1], "empty": m[2], "replies": [m[3], m[4]], "calls": int(m[5]),
                                   "seconds": float(m[6])}


def _kind_said(text: str, kinds: list[str]) -> str:
    """The kind a reply's last line names, exactly as listed (case ignored)."""
    strip = "*`\"' ."
    last = [ln for ln in text.splitlines() if ln.strip()][-1].strip().strip(strip)
    word = re.sub(r"^kind:\s*", "", last, flags=re.IGNORECASE).strip().strip(strip).lower()
    return {k.lower(): k for k in kinds}.get(word) or (CANNOT_TELL if word == CANNOT_TELL else UNREADABLE)


_MISSING = object()


def _id_tokens(text: str) -> list[str]:
    """Tokens shaped like an identifier: letters, then a digit somewhere (the look-up's own shape)."""
    from utils.specialists.resolve.ladder import _ID_TOKEN_RE

    return [t.rstrip(".-_") for t in _ID_TOKEN_RE.findall(text or "")]


class _Facts:
    """What the log says this run resolved, described and was told is empty."""

    def __init__(self, events: list[Event]) -> None:
        calls = {e.payload["id"]: e.payload for e in events if e.type == "tool_call"}
        self.named: set[str] = set()          # entities the run resolved, described or started from
        self.mentions: set[str] = set()       # the words it looked up
        self.own_kinds: set[str] = set()      # kinds of the entities it started from
        self.empties: list[dict[str, Any]] = []
        self.empty_calls: list[tuple[dict[str, Any], dict[str, Any]]] = []   # an expand the store found empty
        self.kinds: dict[str, set[str]] = {}  # the labels a set's view showed, when it showed them all
        self._values: list[tuple[set[str], dict[str, Any]]] = []
        self._shortened: list[tuple[set[str], set[str]]] = []      # properties ``describe`` showed only the start of
        self.read_texts: list[str] = []       # the property values it read, as text
        self.judged = ""                      # what the run's model said about the kind (V5), for the log
        texts: list[str] = []                 # everything a tool was asked or returned, upper case
        for e in events:
            if e.type != "tool_result":
                continue
            c = e.payload.get("content")
            call = calls.get(e.payload["id"]) or {}
            a = call.get("arguments") if isinstance(call.get("arguments"), dict) else {}
            texts.append(_key(json.dumps([a, c], ensure_ascii=False, default=str)))
            if not isinstance(c, dict):
                continue
            if c.get("code") == "empty":
                self.empties.append(c)
                if e.payload.get("name") == "expand":
                    self.empty_calls.append((a, c))
            shown = (c.get("facets") or {}).get("label") if isinstance(c.get("facets"), dict) else None
            if isinstance(c.get("handle"), str) and isinstance(shown, dict) and shown and "(other)" not in shown:
                self.kinds[c["handle"]] = {str(k) for k in shown}
            name = e.payload.get("name")
            if name == "resolve_entity":
                if a.get("text"):
                    self.mentions.add(str(a["text"]))
                if c.get("status") == "found":
                    self.named |= {str(i) for i in c.get("ids") or []}
                    self.named |= {str(x.get("id")) for x in c.get("candidates") or [] if isinstance(x, dict)}
                    if c.get("kind"):
                        self.own_kinds.add(str(c["kind"]))
            elif name == "describe" and c.get("kind") == "entity":
                ids = {str(c.get("id")), str(a.get("target"))} | {str(r.get("id")) for r in c.get("rows") or []
                                                                   if isinstance(r, dict)}
                self.named |= ids
                self.mentions.add(str(a.get("target")))
                for r in c.get("rows") or []:
                    if isinstance(r, dict) and r.get("label"):
                        self.own_kinds.add(str(r["label"]))
                self._values.append(({_key(i) for i in ids}, dict(c.get("properties") or {})))
                self._shortened.append(({_key(i) for i in ids}, set(c.get("shortened") or {})))
                self.read_texts += [str(v) for v in (c.get("properties") or {}).values()]
            elif name == "expand" and isinstance(a.get("from"), list):
                self.named |= {str(i) for i in a["from"]}
                self.mentions |= {str(i) for i in a["from"]}

        self.seen = " ".join(texts)

    def value(self, ids: set[str], prop: str) -> Any:
        for keys, props in self._values:
            if keys & ids and prop in props:
                return props[prop]
        return _MISSING

    def shortened(self, ids: set[str], prop: str) -> bool:
        return any(keys & ids and prop in props for keys, props in self._shortened)


__all__ = ["V11_SWITCH", "Judge", "Validator", "judged", "way_judged"]
