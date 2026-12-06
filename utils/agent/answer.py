#!/usr/bin/env python3
"""What the caller reads, and what the model is shown (Era 2, Step 11).

The rules are ``docs/era-2-expansion/agent-loop.md`` § 5 (P4-P6).

* :func:`composer_for` writes the answer text from the full sets (P4): the model's sentence,
  then every member, read from the handle store and named by the store. No member passes
  through the model.
* :func:`rows_form` is the measurement side (P6): instead of a handle and a view, the model is
  shown the first members only (``rows``), or the first members and a line saying how many were
  left out (``rows_labelled``). The run can then cite only what it was shown.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from typing import Any

from utils.agent import errors as E
from utils.agent.contracts import AgentRequest
from utils.agent.handles import HandleStore, SetRecord
from utils.agent.log import Event
from utils.agent.loop import RESULT_FORMS, Verdict
from utils.synthesis.composer import compose_from_sets

#: How many ids one name query carries.
CHUNK = 2000
#: § 8 of the rules: members shown under ``rows`` and ``rows_labelled`` (the view's sample size).
ROWS = 10


def names_of(backend: Any, ids: list[str], name_prop: str = "name") -> dict[str, str]:
    """``{id: name}`` from the store, for every id it holds."""
    out: dict[str, str] = {}
    if backend is None:
        return out
    for i in range(0, len(ids), CHUNK):
        for d in backend.describe_ids(ids[i:i + CHUNK], (name_prop,)):
            out[str(d["id"])] = str(d.get(name_prop) or "")
    return out


def composer_for(backend: Any) -> Callable[[AgentRequest, str, list[SetRecord]], str]:
    """P4: the loop's ``compose`` hook over one store, or over ``{graph: store}`` in a run over several
    (a set is then named by the store of the graph it belongs to)."""
    def compose(request: AgentRequest, sentence: str, records: list[SetRecord]) -> str:
        sets = []
        for r in records:
            be = backend.get(r.origin.get("graph")) if isinstance(backend, dict) else backend
            names = names_of(be, list(r.ids))
            sets.append({"kind": r.kind, "total": r.total, "complete": r.complete,
                         "members": [(i, names.get(i, "")) for i in r.ids]})
        return compose_from_sets(sentence, sets)

    return compose


# --------------------------------------------------------------------------- #
# P6: rows instead of views
# --------------------------------------------------------------------------- #

ROWS_FINISH_SPEC = {"type": "function", "function": {
    "name": "finish",
    "description": "End the run with the answer. List the id of every entity that is part of the answer.",
    "parameters": {"type": "object", "properties": {
        "answer": {"type": "string"}, "ids": {"type": "array", "items": {"type": "string"}}},
        "required": ["answer", "ids"]}}}


def rows_form(form: str) -> Callable[[dict[str, Any]], dict[str, Any]]:
    """The ``shape`` hook for ``rows`` or ``rows_labelled``: a set result becomes its first rows."""
    if form not in RESULT_FORMS or form == "views":
        raise ValueError("form must be 'rows' or 'rows_labelled'")

    def shape(content: dict[str, Any]) -> dict[str, Any]:
        if not (isinstance(content, dict) and isinstance(content.get("handle"), str) and "total" in content):
            return content
        rows = list(content.get("sample") or [])[:ROWS]
        out: dict[str, Any] = {"ok": True, "kind": content.get("kind"), "rows": rows}
        left = int(content.get("total") or 0) - len(rows)
        if form == "rows_labelled" and left > 0:
            out["note"] = f"{left} more rows were left out; only the first {len(rows)} are shown"
        return out

    return shape


def shown_ids(events: list[Event]) -> set[str]:
    """Every id a rows-form result showed the model in this run."""
    out: set[str] = set()
    for e in events:
        c = e.payload.get("content") if e.type == "tool_result" else None
        if isinstance(c, dict) and isinstance(c.get("rows"), list):
            out |= {str(r).split(" ", 1)[0] for r in c["rows"]}
        if isinstance(c, dict) and c.get("status") == "found":
            out |= {str(i) for i in c.get("ids") or []}
    return out


def rows_check(request: AgentRequest, args: dict[str, Any], events: list[Event], handles: HandleStore) -> Verdict:
    """The checker of a rows-form run: the answer is the ids the model lists, of those it was shown."""
    listed = [str(i) for i in (args.get("ids") or [])]
    listed += [t for t in re.findall(r"\S+", str(args.get("answer") or "")) if t.strip(".,;:()") in shown_ids(events)]
    shown = shown_ids(events)
    ids = tuple(dict.fromkeys(i.strip(".,;:()") for i in listed if i.strip(".,;:()") in shown))
    if not ids:
        detail = "the answer lists no id that a tool showed"
        return Verdict(False, "P6", detail, refusal=E.refusal(
            "invalid_request", detail, "list the ids of the entities that are the answer, as the tools showed them",
            [E.problem("ids", listed)], rule="P6"))
    cut = any(isinstance(e.payload.get("content"), dict) and e.payload["content"].get("note")
              for e in events if e.type == "tool_result")
    return Verdict(True, "P6", ids=ids, complete=not cut)


__all__ = ["CHUNK", "ROWS", "ROWS_FINISH_SPEC", "composer_for", "names_of", "rows_check", "rows_form", "shown_ids"]
