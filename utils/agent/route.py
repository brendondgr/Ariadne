#!/usr/bin/env python3
"""The route from the fast path into the agent loop (Era 2, Step 11).

The rules are ``docs/era-2-expansion/agent-loop.md`` § 6 (R1-R4). ``ARIADNE_AGENT_LOOP`` is on
by default (D-043): a request in mode ``auto`` goes to the loop. Set to an off value it means the
pipeline alone: the fast path's envelope is returned as it is and the loop is never built or
called. Set to ``fallback`` it is the route as first built and measured: the fast path first, the
loop when the fast path gives no answer.
"""

from __future__ import annotations

import os
from collections.abc import Callable

from utils.agent.contracts import AgentRequest, AnswerEnvelope

SWITCH = "ARIADNE_AGENT_LOOP"
_TRUTHY = {"1", "true", "yes", "on"}
FALLBACK = "fallback"

Path = Callable[[AgentRequest], AnswerEnvelope]


def _value() -> str:
    return os.environ.get(SWITCH, "").strip().lower()


def loop_on() -> bool:
    """``ARIADNE_AGENT_LOOP``, read at call time. Default on; any value but an on one or ``fallback`` is off."""
    value = _value()
    return value == "" or value in _TRUTHY or value == FALLBACK


def fast_first() -> bool:
    """Is the switch set to ``fallback`` (the fast path first, then the loop)?"""
    return _value() == FALLBACK


def answered(envelope: AnswerEnvelope) -> bool:
    """Did this path give an answer (R3)?"""
    return envelope.status in ("answered", "partial")


def answer(request: AgentRequest, fast: Path, loop: Path) -> AnswerEnvelope:
    """R1-R4: which path answers. ``fast`` and ``loop`` each take the request and return an envelope."""
    if not loop_on():
        return fast(request)                                 # R1
    if request.mode == "fast":
        return fast(request)                                 # R2
    if request.mode == "thorough" or not fast_first():
        return loop(request)                                 # R2
    first = fast(request)
    if answered(first):
        return first                                         # R3
    return loop(request)


__all__ = ["FALLBACK", "SWITCH", "answer", "answered", "fast_first", "loop_on"]
