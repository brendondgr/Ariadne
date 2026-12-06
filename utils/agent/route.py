#!/usr/bin/env python3
"""The route from the fast path into the agent loop (Era 2, Step 11).

The rules are ``docs/era-2-expansion/agent-loop.md`` § 6 (R1-R4). ``ARIADNE_AGENT_LOOP`` is off
by default, and off means today: the fast path's envelope is returned as it is and the loop is
never built or called.
"""

from __future__ import annotations

import os
from collections.abc import Callable

from utils.agent.contracts import AgentRequest, AnswerEnvelope

SWITCH = "ARIADNE_AGENT_LOOP"
_TRUTHY = {"1", "true", "yes", "on"}

Path = Callable[[AgentRequest], AnswerEnvelope]


def loop_on() -> bool:
    """``ARIADNE_AGENT_LOOP``, read at call time. Default off."""
    return os.environ.get(SWITCH, "").strip().lower() in _TRUTHY


def answered(envelope: AnswerEnvelope) -> bool:
    """Did this path give an answer (R3)?"""
    return envelope.status in ("answered", "partial")


def answer(request: AgentRequest, fast: Path, loop: Path) -> AnswerEnvelope:
    """R1-R4: which path answers. ``fast`` and ``loop`` each take the request and return an envelope."""
    if not loop_on():
        return fast(request)                                 # R1
    if request.mode == "thorough":
        return loop(request)                                 # R2
    first = fast(request)
    if request.mode == "fast" or answered(first):
        return first                                         # R2, R3
    return loop(request)


__all__ = ["SWITCH", "answer", "answered", "loop_on"]
