#!/usr/bin/env python3
"""Taking another reading of a shared name after the answer (Era 2, Step 12).

The rule is ``docs/era-2-expansion/agent-loop.md`` § 2, A10. Every reading's result was stored when
the run was reviewed (A3), so switching reads no graph and calls no model. The first run is never
changed: the other reading becomes a run of its own, linked to it.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any, Literal

from utils.agent.contracts import (
    AgentRequest,
    Answer,
    AnswerEnvelope,
    AnswerSet,
    CitationRef,
    Interpretation,
    ReadingRef,
    Trace,
)
from utils.agent.handles import HandleStore, SetRecord
from utils.agent.log import RunLog, new_run_id
from utils.agent.readings import counted

Code = Literal["unknown_run", "not_finished", "no_reading", "several_names"]
#: ``compose(request, sentence, sets) -> text``: the loop's own answer writer (P4).
Compose = Callable[[AgentRequest, str, list[SetRecord]], str]


class SwitchError(ValueError):
    """A switch that was not made. ``code`` says why; nothing was written."""

    def __init__(self, code: Code, detail: str) -> None:
        super().__init__(f"{code}: {detail}")
        self.code: Code = code
        self.detail = detail


def _refs(env: AnswerEnvelope, name: str) -> dict[str, ReadingRef]:
    """The readings of ``name`` as the envelope described them."""
    out = {r.id: r.model_copy(update={"handles": []}) for i in env.interpretations if i.name == name for r in [*([i.chosen] if i.chosen else []), *i.others]}
    for a in env.alternatives:
        if a.id:
            out.setdefault(a.id, ReadingRef(id=a.id, label=a.label, detail=a.detail, total=a.set.total))
    return out


def switch(log: RunLog, run_id: str, reading: str, compose: Compose | None = None) -> AnswerEnvelope:
    """The answer for another reading, as a new run linked to ``run_id``. Raises :class:`SwitchError`."""
    try:
        request = log.request(run_id)
    except KeyError:
        raise SwitchError("unknown_run", f"no run {run_id!r} in this log") from None
    events = log.events(run_id)
    last = next((e for e in reversed(events) if e.type == "envelope"), None)
    env = AnswerEnvelope.model_validate(last.payload) if last else None
    if last is None or env is None or env.status == "needs_clarification":
        raise SwitchError("not_finished", f"run {run_id} has no answer yet")
    rows = [e.payload for e in events if e.type == "clarification" and e.payload.get("phase") == "reading"
            and e.payload.get("outcome") in ("decided", "unanswered")]
    if len(rows) > 1:       # a reading was run with the others as they then stood, so its result is not the answer
        raise SwitchError("several_names", "the answer rests on more than one shared name; ask again with the "
                                           "identifiers you mean")
    row = rows[0] if rows else {}
    wanted = next((r for r in row.get("readings") or [] if r["id"].casefold() == reading.strip().casefold()), None)
    if wanted is None:
        known = ", ".join(r["id"] for r in row.get("readings") or [])
        raise SwitchError("no_reading", f"run {run_id} has no reading {reading!r}" + (f"; it has {known}" if known else ""))

    refs = _refs(env, row["name"])
    ref = {r["id"]: refs.get(r["id"]) or ReadingRef(id=r["id"], label=f"{row['name']} ({r['id']})", total=r["total"])
           for r in row["readings"]}
    chosen = ref[wanted["id"]]
    shown = Interpretation(name=row["name"], chosen=chosen, by="caller", reason="you chose it",
                           others=[v for k, v in ref.items() if k != wanted["id"]])
    rid = new_run_id()
    old, new = HandleStore(log.path, run_id), HandleStore(log.path, rid)
    try:
        copied: dict[str, SetRecord] = {}
        for h in dict.fromkeys(h for r in row["readings"] for h in r["sets"]):
            s = old.get(h)
            copied[h] = new.put(s.kind, s.ids, total=s.total, complete=s.complete, query=s.query, origin=dict(s.origin))
        records = [copied[h] for h in wanted["sets"]]
    finally:
        old.close()
        new.close()
    if records:
        text = f"{chosen.label}: {' and '.join(counted(r) for r in records)}."
        if compose is not None:
            text = compose(request, text, records)
        sets = [AnswerSet(handle=r.handle, kind=r.kind, total=r.total, complete=r.complete, ids=list(r.ids)) for r in records]
        out = AnswerEnvelope(
            run_id=rid, status="answered" if all(s.complete for s in sets) else "partial", path="loop",
            answer=Answer(text=text, sets=sets), interpretations=[shown], trace=Trace(),
            citations=[CitationRef(id=i, source=request.graphs[0]) for i in dict.fromkeys(i for s in sets for i in s.ids)])
    else:
        out = AnswerEnvelope(run_id=rid, status="insufficient", path="loop", trace=Trace(), interpretations=[shown],
                             reason=f"nothing was found for {chosen.label}, the reading you chose")
    log.create_run(request, run_id=rid, parent_id=run_id, fork_seq=last.seq)
    log.append_together(rid, [
        ("request", request.model_dump(mode="json")),
        ("clarification", {**row, "outcome": "decided", "chosen": wanted["id"], "by": "caller", "reason": "you chose it",
                           "switched_from": run_id,
                           "readings": [{**r, "sets": [copied[h].handle for h in r["sets"]]} for r in row["readings"]]}),
        *([("answer", {"text": out.answer.text, "handles": [r.handle for r in records]})] if out.answer else []),
        ("envelope", out.model_dump(mode="json")),
        ("state", {"state": "done", "why": f"another reading of {run_id}"}),
    ], check=_unused, state="done")
    return out


def _unused(events: list[Any]) -> None:
    if events:
        raise RuntimeError("the new run already has events")


__all__ = ["SwitchError", "switch"]
