#!/usr/bin/env python3
"""The rules-only fast path under the router: one question in, one routed answer out.

Era 2 Step 10, Phase G. This is where the rules of
``docs/era-2-expansion/grounding-and-routing.md`` meet the existing pipeline. It
wraps a pipeline call (``capture(question) -> row``) and decides, by the router's
rules, whether its answer may be given now.

The work, in sequence (amendment 8):

1. the ladder's status for the question (§ 3). Anything but ``found`` ends here (R4-R7);
2. today's rules answer first (pass A). Their answer stands when it returns something
   beyond the entity itself and passes the kind check (C2);
3. otherwise the relation chosen among the card's options (§ 4) is executed as one
   typed step (pass B), when a card word decided it (K3);
4. the router gives the outcome (§ 6). Without ``answer_now`` the row carries no answer.

Nothing here calls a model. Behind ``ARIADNE_FAST_ROUTER`` (off by default).
"""

from __future__ import annotations

import contextvars
import json
from typing import Any, Callable

from utils.agent import link_choice as K
from utils.agent import router as R

#: True while this module is running the pipeline itself, so the harness does not re-enter.
INSIDE: contextvars.ContextVar[bool] = contextvars.ContextVar("ariadne_fast_path_inside", default=False)
_CARDS: dict[str, Any] = {}
#: Amendment 8: how many unexplained words a question may hold for the entity alone to be its
#: answer. The same value as L11's (§ 7). 1 was tried on the tuning data: 4 fewer wrong answers on
#: the fresh half, 9 more controls lost on the reworded bank; not adopted.
ALONE_MAX = 2


def strict() -> bool:
    """``ARIADNE_FAST_STRICT``: also withhold an answer of today's rules that fails the kind check
    or is the entity alone for a question about its links. Default off (amendment 9)."""
    import os

    return os.environ.get("ARIADNE_FAST_STRICT", "").strip().lower() in {"1", "true", "yes", "on"}


def _cards() -> dict[str, Any]:
    if not _CARDS:
        from utils.planner.cards import load_source_cards

        _CARDS.update(load_source_cards())
    return _CARDS


def grounding_of(question: str, cards: dict[str, Any]) -> dict[str, Any]:
    """The ladder's status for a whole question, over every live card (L1-L11)."""
    from utils.planner.canonical import _ids_in
    from utils.specialists.resolve import _schema_word_set
    from utils.specialists.resolve import ladder as L

    live = tuple(cards)
    ids = {ds: tuple(dict.fromkeys(_ids_in(question, ds) + L.held_ids(question, ds))) for ds in live}
    vocab = L.live_vocabulary(cards)
    g = L.ground(question, scope="question", datasets=live, ids={d: v for d, v in ids.items() if v} or None,
                 schema_words={d: _schema_word_set(cards[d]) for d in live},
                 card_words={d: vocab for d in live})
    return g.to_dict()


def _kinds_of(ids: list[str], cards: dict[str, Any]) -> set[str]:
    """Kinds of the returned entities the name index knows. Unknown ids say nothing."""
    from utils.specialists.resolve import ladder as L

    out: set[str] = set()
    for i in ids:
        for ds in cards:
            rec = L.lookup_id(ds, str(i))
            if rec:
                out.add(rec[1])
    return out


def kind_check_answer(question: str, ids: list[str], anchors: set[str], mentions: list[str],
                      cards: dict[str, Any], own: set[str] = frozenset()) -> tuple[bool | None, bool | None]:
    """C2 on an answer whose reading is not known, as ``(holds, only)``.

    ``holds``: the answer holds an entity of an asked kind. ``only``: every returned
    entity whose kind is known is of an asked kind. ``None`` for both when the question
    writes no kind other than the entity's own, or no returned entity's kind is known.
    """
    from utils.planner.canonical import _link_catalog

    asked: set[str] = set()
    for ds, card in cards.items():
        asked.update(K.asked_kinds(question, _link_catalog(ds, card), mentions=mentions))
    # the entity's own kind is not an asked kind, nor is a shorter word for it
    # ("technique" beside an entity whose kind is a narrower technique)
    from utils.agent.catalog import words as _words

    own_words = {_words(k) for k in own}
    asked = {k for k in asked if k not in own and not any(f" {_words(k)} " in f" {w} " for w in own_words)}
    if not asked:
        return None, None
    beyond = [i for i in ids if str(i).upper() not in anchors]
    kinds = _kinds_of(beyond, cards)
    if not kinds:
        return None, None
    return bool(kinds & asked), kinds <= asked


def _asked_other(question: str, mentions: list[str], cards: dict[str, Any], own: set[str]) -> set[str]:
    """Kinds the question writes other than the entity's own (or a shorter word for it)."""
    from utils.agent.catalog import words as _words
    from utils.planner.canonical import _link_catalog

    asked: set[str] = set()
    for ds, card in cards.items():
        asked.update(K.asked_kinds(question, _link_catalog(ds, card), mentions=mentions))
    own_words = {_words(k) for k in own}
    return {k for k in asked if k not in own and not any(f" {_words(k)} " in f" {w} " for w in own_words)}


def describes(question: str, mentions: list[str], cards: dict[str, Any]) -> bool:
    """May an answer that is the entity alone stand (amendment 8)?

    Only when the question leaves at most ``ALONE_MAX`` words unexplained beside the entity
    (L11's measure): "Look up <id>" does, "What write-ups back up <id>?" does not.
    """
    from utils.specialists.resolve import ladder as L

    return len(L.unexplained(question, mentions, L.live_vocabulary(cards))) <= ALONE_MAX


def answer(question: str, capture: Callable[[str], dict[str, Any]], *, mode: str = "fast",
           interactive: bool = False, cards: dict[str, Any] | None = None) -> dict[str, Any]:
    """Route one question. Returns a harness row; ``row["rewrite"]["route"]`` holds the outcome (R1)."""
    from utils.planner.canonical import SLOT_RELATION, MODE_DESCRIBE, deterministic_fill
    from utils.planner.intent import asks_for_bulk_scan

    cards = cards or _cards()
    token = INSIDE.set(True)
    try:
        scan = bool(asks_for_bulk_scan(question))
        g = None if scan else grounding_of(question, cards)
        # what the relation choice says, without applying it
        forced = K.TAKEOVER_OVERRIDE.set("card_word")
        try:
            form = deterministic_fill(question, cards, anchor_first=True)
        finally:
            K.TAKEOVER_OVERRIDE.reset(forced)
        if g is not None and g.get("status") == R.AMBIGUOUS and "ladder" in form.sources:
            # amendment 1: the sources the router selected are asked first; when the first
            # one with exact evidence gives one entity, that is the question's entity
            first = json.loads(form.sources["ladder"])
            if first.get("status") == R.FOUND:
                g = {**first, "settled": g.get("matches"), "rule": "L6.router"}
        status = (g or {}).get("status")
        if not scan and status != R.FOUND:
            route = R.route(R.Facts(grounding=g), mode=mode, interactive=interactive)
            return _no_answer(route)
        link = json.loads(form.sources["link"]) if "link" in form.sources else None
        k3 = str(form.sources.get(SLOT_RELATION) or "").startswith("link:K3")
        needs_relation = form.mode != MODE_DESCRIBE and not scan
        anchors = {str(m.get("id") or "").upper() for m in (g or {}).get("matches") or []}
        own = {str(m.get("label") or "") for m in (g or {}).get("matches") or []} - {""}
        mentions = [str(m.get("matched") or m.get("name") or "") for m in (g or {}).get("matches") or []]
        mentions = [m for m in mentions if m] + sorted(anchors)

        # -- pass A: today's rules, the relation choice recorded but not applied
        forced = K.TAKEOVER_OVERRIDE.set("off")
        try:
            row = capture(question)
        finally:
            K.TAKEOVER_OVERRIDE.reset(forced)
        if "error" in row:
            return row
        ids = [str(i) for i in row.get("entity_ids") or []]
        beyond = [i for i in ids if i.upper() not in anchors]
        used = "today"
        check = None
        if not scan:
            holds, only = kind_check_answer(question, ids, anchors, mentions, cards, own)
            check = {"ok": holds is not False, "failed": [] if holds is not False else ["C2"],
                     "checks": ["kind"], "kind": holds, "only_asked_kinds": only}
            weak = not beyond or holds is False
            if weak and k3:
                # -- pass B: the chosen option, as one typed step
                forced = K.TAKEOVER_OVERRIDE.set("card_word")
                try:
                    alt = capture(question)
                finally:
                    K.TAKEOVER_OVERRIDE.reset(forced)
                if "error" not in alt:
                    row, used = alt, "link"
                    ids = [str(i) for i in row.get("entity_ids") or []]
                    beyond = [i for i in ids if i.upper() not in anchors]
                    check = {"ok": True, "failed": [], "checks": ["kind"], "kind": True}
        holds_now = (check or {}).get("kind")
        asks_other_kind = holds_now is not None or bool(_asked_other(question, mentions, cards, own))
        alone_ok = describes(question, mentions, cards) and not asks_other_kind
        if not strict() and used == "today":
            # Amendment 9: by default no answer today's rules give for a found entity is
            # withheld. The kind check and the entity-alone rule then only decide whether the
            # chosen option is tried instead; they are recorded, not enforced.
            alone_ok = True
            if check is not None and not check["ok"]:
                check = {**check, "ok": True, "failed": [], "advisory": ["C2"]}
        accepted = used == "link" or bool(beyond) or alone_ok
        empty = (not beyond and not alone_ok) if used != "link" else not ids
        facts = R.Facts(scan=scan, grounding=g, needs_relation=not alone_ok or bool(beyond),
                        relation_accepted=accepted, relation_rule="K3" if used == "link" else "today", link=link,
                        validator_ok=True, check=check,
                        result_empty=bool(empty or (row.get("abstentions") and not ids)),
                        empty_explained=bool(used == "link" and not row.get("abstentions") and ids))
        route = R.route(facts, mode=mode, interactive=interactive)
        if route.outcome != R.ANSWER_NOW:
            return _no_answer(route, suppressed=row)
        row.setdefault("rewrite", {})
        row["rewrite"] = {**row["rewrite"], "route": {**route.to_dict(), "path": "fast", "by": used}}
        return row
    finally:
        INSIDE.reset(token)


def _no_answer(route: R.Route, suppressed: dict[str, Any] | None = None) -> dict[str, Any]:
    """A row with no answer: the router's outcome, and what was withheld (ids only)."""
    out: dict[str, Any] = {"entity_ids": [], "entity_ids_by_source": {}, "queries": [], "sources": [],
                           "record_count": 0, "claims": [],
                           "abstentions": [f"fast path: {route.outcome} ({route.rule}): {route.reason}"],
                           "unsupported": 0, "rewrite": {"route": route.to_dict()}}
    if suppressed is not None:
        out["rewrite"]["withheld_ids"] = list(suppressed.get("entity_ids") or [])[:50]
    return out


__all__ = ["INSIDE", "answer", "describes", "grounding_of", "kind_check_answer", "strict"]
