#!/usr/bin/env python3
"""The rules-only router: answer now, go on to the model path, or ask / decline.

Era 2 Step 10, Phase G. The rules are ``docs/era-2-expansion/grounding-and-routing.md``
§ 6 (R1-R11); when this module and that text disagree, this module is wrong.

:func:`route` is a pure function of facts other parts already established: the
ladder's status, whether a relation was accepted, the validator's verdict, the
reading check's verdict and whether an empty result is explained. It has no
threshold of its own (R11) and calls nothing, so the same facts always give the
same outcome. Behind ``ARIADNE_FAST_ROUTER`` (off by default).
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from typing import Any

ANSWER_NOW, GO_ON, ASK_OR_DECLINE = "answer_now", "go_on", "ask_or_decline"
OUTCOMES = (ANSWER_NOW, GO_ON, ASK_OR_DECLINE)
MODES = ("auto", "fast", "thorough")
_TRUTHY = {"1", "true", "yes", "on"}
#: The ladder's statuses, by name (kept as strings so this module imports nothing).
FOUND, AMBIGUOUS, CANDIDATES, NONE, NOT_FOUND = "found", "ambiguous", "candidates", "none", "not_found"


def router_on() -> bool:
    """``ARIADNE_FAST_ROUTER``, read at call time. Default off."""
    return os.environ.get("ARIADNE_FAST_ROUTER", "").strip().lower() in _TRUTHY


@dataclass(frozen=True)
class Facts:
    """What the router reads. Every field was decided elsewhere (R11)."""

    #: R3: the rules read the question as a scan over one kind; no entity is needed.
    scan: bool = False
    #: The ladder's status and evidence (``Grounding.to_dict()``), or ``None`` when it did not run.
    grounding: dict[str, Any] | None = None
    #: K1: does the shape need a relation at all (a describe does not)?
    needs_relation: bool = True
    #: K3, K6 or an equal-result K7 accepted a relation; ``relation_rule`` says which.
    relation_accepted: bool = False
    relation_rule: str = ""
    #: The link choice's record (``LinkChoice.to_dict()``), for the hint.
    link: dict[str, Any] | None = None
    #: ``None`` until known. The validator's verdict on the compiled query.
    validator_ok: bool | None = None
    #: The reading check's record (``reading_check.check``), or ``None`` when none shipped.
    check: dict[str, Any] | None = None
    #: ``None`` until the query ran. R6: an empty result and whether the store explains it.
    result_empty: bool | None = None
    empty_explained: bool | None = None
    #: Handles of results already computed, for the hint.
    handles: tuple[str, ...] = ()


@dataclass(frozen=True)
class Route:
    """R1: exactly one outcome, the rule that fired, and the typed hint (R9)."""

    outcome: str
    rule: str
    reason: str
    say: str = ""  # for a decline: "not found" or "not enough to answer"
    ask: tuple[dict[str, Any], ...] = ()  # for an ask: the choices
    hint: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        out: dict[str, Any] = {"outcome": self.outcome, "rule": self.rule, "reason": self.reason}
        if self.say:
            out["say"] = self.say
        if self.ask:
            out["ask"] = list(self.ask)
        if self.hint:
            out["hint"] = self.hint
        return out


def hint_of(facts: Facts, stopped_by: str) -> dict[str, Any]:
    """R9: typed data only. Statuses, evidence, options with scores, the rule, and handles."""
    hint: dict[str, Any] = {"stopped_by": stopped_by}
    if facts.grounding is not None:
        hint["entity"] = facts.grounding
    if facts.link is not None:
        hint["relation"] = facts.link
    if facts.check is not None:
        hint["check"] = facts.check
    if facts.handles:
        hint["handles"] = list(facts.handles)
    return hint


def _stop(facts: Facts, mode: str, rule: str, reason: str) -> Route:
    """R8: everything that is not an answer and not a status-level decline."""
    hint = hint_of(facts, rule)
    if mode == "fast":
        return Route(ASK_OR_DECLINE, rule, reason, say="not enough to answer", hint=hint)
    return Route(GO_ON, rule, reason, hint=hint)


def route(facts: Facts, *, mode: str = "auto", interactive: bool = False) -> Route:
    """The outcome for one request (R1-R11). Pure: no look-up, no threshold, no clock."""
    if mode not in MODES:
        raise ValueError(f"mode must be one of {MODES}, not {mode!r}")
    decided = _decide(facts, mode, interactive)
    if mode == "thorough" and decided.outcome == ANSWER_NOW:
        # R10: thorough always goes on; the fast path's result is its hint.
        return Route(GO_ON, "R10", "mode thorough: the fast result is the hint",
                     hint={**hint_of(facts, "R10"), "fast_result": decided.rule})
    return decided


def _decide(facts: Facts, mode: str, interactive: bool) -> Route:
    g = facts.grounding or {}
    status = g.get("status")

    # -- R3: a scan needs no entity and is answered as today.
    if facts.scan:
        return _finish(facts, mode, "R3", "a scan over one kind: answered as today")

    # -- R4, R5: the graph does not hold it, or nothing is strong enough.
    if status == NOT_FOUND:
        return Route(ASK_OR_DECLINE, "R4", "the identifier is not in the graph", say="not found",
                     hint=hint_of(facts, "R4"))
    if status == NONE:
        return Route(ASK_OR_DECLINE, "R5", "no candidate is strong enough", say="not found",
                     hint=hint_of(facts, "R5"))

    # -- R7: several exact matches, or a ranked list.
    if status in (AMBIGUOUS, CANDIDATES):
        choices = tuple(g.get("matches") or ())
        if interactive:
            return Route(ASK_OR_DECLINE, "R7.ask", f"the entity is {status}", ask=choices, hint=hint_of(facts, "R7"))
        if mode == "fast":
            return Route(ASK_OR_DECLINE, "R7.decline", f"the entity is {status}", say="not enough to answer",
                         ask=choices, hint=hint_of(facts, "R7"))
        return Route(GO_ON, "R7.go_on", f"the entity is {status}", hint=hint_of(facts, "R7"))

    # -- R2.1: every entity found, and none of a kind the relation does not allow.
    if status != FOUND:
        return _stop(facts, mode, "R2.1", "no entity was found by exact evidence")
    if g.get("kind_mismatch"):
        return _stop(facts, mode, "R2.1", "the entity's kind does not carry the relation")
    # -- R2.2: a relation, when the shape needs one.
    if facts.needs_relation and not facts.relation_accepted:
        return _stop(facts, mode, "R8", "the entity is found and no relation was accepted")
    return _finish(facts, mode, "R2", "found entity" + (", accepted relation" if facts.needs_relation else ""))


def _finish(facts: Facts, mode: str, rule: str, reason: str) -> Route:
    """R2.3-R2.5: the validator, the reading check and the result, when they are known."""
    if facts.validator_ok is False:
        return _stop(facts, mode, "R2.3", "the compiled query failed the validator")
    if facts.check is not None and not facts.check.get("ok", True):
        return _stop(facts, mode, "R2.4", "the reading check failed: " + ",".join(facts.check.get("failed") or []))
    if facts.result_empty:
        if facts.empty_explained:
            return Route(ANSWER_NOW, "R6", "the entity exists and has no such edge: an empty answer")
        return _stop(facts, mode, "R2.5", "the result is empty and the store does not explain it")
    return Route(ANSWER_NOW, rule, reason)


__all__ = ["ANSWER_NOW", "ASK_OR_DECLINE", "Facts", "GO_ON", "MODES", "OUTCOMES", "Route", "hint_of", "route",
           "router_on"]
