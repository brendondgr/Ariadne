#!/usr/bin/env python3
"""Pausing for the caller and taking the answer (Era 2, Step 12).

The rules are ``docs/era-2-expansion/agent-loop.md`` § 2 (C1-C7); when this module and that text
disagree, this module is wrong. A paused run is only its log. :func:`waiting` says what a run asks;
:func:`accept` records the caller's answer and leaves the run ready to be driven, for instance with
``ask(log.request(run_id), ..., run_id=run_id)``. Nothing here opens a store or calls a model.
"""

from __future__ import annotations

from collections.abc import Iterable
from typing import Any, Literal

from pydantic import ValidationError

from utils.agent.contracts import AnswerEnvelope, Clarification, ClarifyAnswer, ClarifyQuestion
from utils.agent.log import Event, RunLog

#: The choice that asks for every reading. No option may carry this label (C5).
ALL_LABEL = "All of them, listed separately"
#: C6, § 8 of the rules: what an answered run has left, at least.
CALLS_AFTER_ANSWER = 4
SECONDS_AFTER_ANSWER = 60.0

Code = Literal["unknown_run", "not_waiting", "bad_answer", "already_answered"]


class ResumeError(ValueError):
    """An answer that was not recorded. ``code`` says why; the log is unchanged."""

    def __init__(self, code: Code, detail: str) -> None:
        super().__init__(f"{code}: {detail}")
        self.code: Code = code
        self.detail = detail


def _key(text: str) -> str:
    return " ".join(text.split()).casefold()


def distinct_labels(questions: list[ClarifyQuestion]) -> list[ClarifyQuestion]:
    """C5: the same questions with every label of a question different from the others."""
    out = []
    for q in questions:
        taken = {_key(ALL_LABEL)}
        own = {_key(o.label) for o in q.options}
        options = []
        for o in q.options:
            label, n = o.label, 1
            while _key(label) in taken or (n > 1 and _key(label) in own):
                n += 1
                label = f"{o.label} ({n})"
            taken.add(_key(label))
            options.append(o.model_copy(update={"label": label}))
        out.append(q.model_copy(update={"options": options}))
    return out


def answered_at(events: list[Event]) -> Event | None:
    """The event that recorded the caller's answer, if this run has one."""
    return next((e for e in events if e.type == "clarification" and e.payload.get("phase") == "answered"), None)


def _open_question(events: list[Event]) -> tuple[dict[str, Any], Clarification] | None:
    """C1: the event that asked and what it asked, when the run is waiting."""
    last = next((e for e in reversed(events) if e.type != "state"), None)
    if last is None or last.type != "envelope":
        return None
    env = AnswerEnvelope.model_validate(last.payload)
    if env.clarification is None:
        return None
    asked = [e for e in events if e.type == "clarification" and e.payload.get("phase") == "asked"]
    return (asked[-1].payload, env.clarification) if asked else None


def _known(log: RunLog, run_id: str) -> None:
    try:
        log.run(run_id)
    except KeyError:
        raise ResumeError("unknown_run", f"no run {run_id!r} in this log") from None


def waiting(log: RunLog, run_id: str) -> Clarification | None:
    """What a run is waiting to be told, or ``None`` when it is not waiting."""
    _known(log, run_id)
    found = _open_question(log.events(run_id))
    return found[1] if found else None


def _settle(clar: Clarification, answers: Iterable[ClarifyAnswer | dict[str, Any]],
            readings: list[list[dict[str, str]]] | None = None) -> tuple[list[dict], list[dict]]:
    """C3: the answers as given and as the model is told them, or ``ResumeError("bad_answer")``."""
    if isinstance(answers, (str, bytes, dict, ClarifyAnswer)):
        raise ResumeError("bad_answer", "give a list with one answer for each question")
    try:
        given = [ClarifyAnswer.model_validate(a) for a in answers]
    except (ValidationError, TypeError) as exc:
        raise ResumeError("bad_answer", str(exc)[:400]) from None
    if sorted(a.question for a in given) != list(range(len(clar.questions))):
        raise ResumeError("bad_answer", f"one answer is needed for each of the {len(clar.questions)} question(s), by position")
    told = []
    for a in sorted(given, key=lambda x: x.question):
        q = clar.questions[a.question]
        row: dict[str, Any] = {"question": q.question}
        every = a.all or (a.choice is not None and _key(a.choice) == _key(ALL_LABEL))
        if every:
            if not q.allow_all:
                raise ResumeError("bad_answer", f"question {a.question} does not offer every reading at once")
            row["all"] = True
        else:
            words = _key(a.choice if a.choice is not None else a.text or "")
            hits = [o for o in q.options if words == _key(o.label)]
            if not hits and a.text is not None:
                hits = [o for o in q.options if o.id and words == _key(o.id)]
            unseen = ([r for r in (readings or [[]] * len(clar.questions))[a.question]
                       if words in (_key(r["id"]), _key(f"{r['name']} ({r['id']})"))]
                      if not hits and a.text is not None else [])
            if len(unseen) == 1:                            # a reading the question had no room to show
                row.update(chosen=f"{unseen[0]['name']} ({unseen[0]['id']})", id=unseen[0]["id"])
            elif len(hits) == 1:
                row["chosen"] = hits[0].label
                if hits[0].id:
                    row["id"] = hits[0].id
            elif a.choice is not None:
                raise ResumeError("bad_answer", f"question {a.question} has no option {a.choice!r}; "
                                                f"the options are {[o.label for o in q.options]}")
            else:
                row["said"] = str(a.text).strip()
        told.append(row)
    return [a.model_dump(mode="json", exclude_defaults=True) | {"question": a.question} for a in given], told


def accept(log: RunLog, run_id: str, answers: list[ClarifyAnswer] | list[dict[str, Any]]) -> None:
    """Record the caller's answers to a waiting run (C3, C4). Drive the run afterwards.

    Raises :class:`ResumeError` and writes nothing when there is no such run, it is not waiting, it
    was already answered, or an answer does not fit its question.
    """
    _known(log, run_id)

    def check(events: list[Event]) -> tuple[dict[str, Any], Clarification]:
        found = _open_question(events)
        if found is None:
            if answered_at(events) is not None:
                raise ResumeError("already_answered", f"run {run_id} already has its answer")
            raise ResumeError("not_waiting", f"run {run_id} is not waiting for an answer")
        return found

    asked, clar = check(log.events(run_id))
    given, told = _settle(clar, answers, asked.get("readings"))
    call_id = asked["call_id"]
    # the model's own question gets the answer as its result; a question the rules asked paused an
    # accepted finish, which the loop closes with the answer (A8)
    result = ({"name": "finish", "content": {"ok": True, "answers": told}} if asked.get("by") == "rule" else
              {"name": "ask_caller", "content": {"answers": told}})
    log.append_together(run_id, [
        ("clarification", {"phase": "answered", "call_id": call_id, "answers": given, "told": told}),
        ("tool_result", {"id": call_id, **result, "seconds": 0.0}),
        ("state", {"state": "running", "why": "the caller answered"}),
    ], check=check, state="running")


__all__ = ["ALL_LABEL", "CALLS_AFTER_ANSWER", "SECONDS_AFTER_ANSWER", "ResumeError", "accept", "answered_at",
           "distinct_labels", "waiting"]
