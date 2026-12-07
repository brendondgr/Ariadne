#!/usr/bin/env python3
"""The sufficiency decision for stop rule ``validator+decision`` (Era 2, Step 11; rule V7).

One decision model (the decision server on ``:7500``) is asked a closed question after the rules
have passed a ``finish``: do the cited sets answer the question as asked? It can only send an
answer back (V7). The question is asked in both option orders and the two readings averaged; a
``finish`` is sent back only when the averaged probability of "no" reaches ``send_back_at``. A
failed call returns ``None``, which the validator reads as no decision.

The threshold is a first setting, not a tuned one: EXP-2026-11-014 found a decision model weak as a
yes/no judge, so the bar to overrule the rules is set high.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from utils.decision.clients import Pplx
from utils.decision.items import Item

OPTIONS = {
    "yes": "The sets listed are the kind of thing the question asks for and were reached by the relation the question "
           "names, starting from the entity the question names.",
    "no": "The sets listed are a different kind of thing, or were reached by a different relation or direction, or "
          "start from a different entity than the question names.",
}
PROMPT = "Do the cited sets answer the question as it is asked?"


def describe(args: dict[str, Any], records: list[Any]) -> str:
    lines = [f"Answer given: {str(args.get('answer') or '')[:600]}", "Cited sets:"]
    for r in records:
        how = " ".join(str(getattr(r, "query", "") or "").split())[:300]
        origin = getattr(r, "origin", {}) or {}
        made = ", ".join(f"{k}={origin[k]}" for k in ("tool", "relation", "direction", "from", "graph") if origin.get(k))
        lines.append(f"- {r.handle}: {r.total} of kind {r.kind}; made by {made or 'a tool call'}; "
                     f"first members {', '.join(list(r.ids)[:5])}" + (f"; query {how}" if how else ""))
    return "\n".join(lines)


def pplx_decide(base: str = "http://127.0.0.1:7500", *, send_back_at: float = 0.75,
                log: list[dict[str, Any]] | None = None) -> Callable[[Any, dict[str, Any], list[Any]], bool | None]:
    client = Pplx(base)

    def decide(request: Any, args: dict[str, Any], records: list[Any]) -> bool | None:
        item = Item(id="v7", decision="sufficiency", group="", stratum="", context=describe(args, records),
                    question=request.question, prompt=PROMPT, options=OPTIONS, gold="")
        try:
            a = client(item, ["yes", "no"]).probs
            b = client(item, ["no", "yes"]).probs
        except Exception as exc:  # noqa: BLE001 - no decision is not a refusal
            if log is not None:
                log.append({"error": f"{type(exc).__name__}: {exc}"[:200]})
            return None
        p_no = (a.get("no", 0.0) + b.get("no", 0.0)) / 2
        if log is not None:
            log.append({"p_no": round(p_no, 4), "orders": [round(a.get("no", 0.0), 4), round(b.get("no", 0.0), 4)]})
        return p_no < send_back_at

    return decide


__all__ = ["OPTIONS", "PROMPT", "describe", "pplx_decide"]
