#!/usr/bin/env python3
"""The agent loop (Era 2, Step 11): a model answers a question by calling the catalog's tools.

The rules are ``docs/era-2-expansion/agent-loop.md`` (T, X, G); when this module and that
text disagree, this module is wrong. It grows from :mod:`utils.agent.runner` (Step 3), which
stays as it is: the same log, the same message rebuild, the same budgets.

What this adds to the Step 3 driver:

* the calls of one turn run together and are logged in call order (T3);
* ``finish`` goes through a checker (the validator, § 4 of the rules) and gives the caller
  every member of the sets it cites, read from the handle store (X2, X3, X4);
* ``not_expressible`` is an exit (X5);
* a repeated call is refused from the log (G2), and two such refusals force a wrap-up (G3);
* a failure of a tool or of the model is a result or an envelope, never an exception (T6, X9).

Nothing here names a graph, a label or a relation, and nothing here calls a model except
through the ``model`` it is given.
"""

from __future__ import annotations

import json
import re
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from typing import Any

from utils.agent import errors as E
from utils.agent.clarify import CALLS_AFTER_ANSWER, SECONDS_AFTER_ANSWER, answered_at, distinct_labels
from utils.agent.contracts import (AgentRequest, Answer, AnswerEnvelope, AnswerSet, CitationRef, Clarification,
                                   ClarifyQuestion, Notice, PartRead, ShortenedNotice)
from utils.agent.handles import HandleStore, SetRecord, Turnstile, in_call
from utils.agent.log import Event, RunLog
from utils.agent.readings import ReviewResult, Readings
from utils.agent.rebuild import last_model_call, pending_calls, rebuild, results_by_id
from utils.agent.runner import ASK_CALLER_SPEC, Model, ToolBox, _active_seconds, _final_envelope, _trace
from utils.agent.runner import _close as _write_envelope
from utils.agent.runner import resume, start
from utils.agent.untrusted import Originals, only_in_text

EXITS = ("finish", "not_expressible", "ask_caller")
STOP_RULES = ("model", "validator", "validator+decision")
RESULT_FORMS = ("views", "rows", "rows_labelled")
#: § 8 of the rules: fixed values.
PARALLEL = 8
REPEATS_BEFORE_WRAP_UP = 2

WRAP_UP_NOTE = ("You have repeated calls that were already made. Do not call any more tools. "
                "Finish now with the sets you have (finish), or say what cannot be expressed "
                "(not_expressible).")

#: X11: the last calls of a run are for its exit only.
FINAL_CALLS = 2
#: X12: how a finish begins that does not answer the question.
NOT_FULL, NOTHING_FOUND = "I did not find a full answer.", "I found no answer."
FINAL_NOTE = (
    "Your steps are almost used up: no more tools. End the run now.\n"
    "- If what you found answers the whole question, finish as usual.\n"
    f"- If you found only a part of the answer, call finish and begin the answer with exactly \"{NOT_FULL}\" Then write "
    "\"Found:\" and what you read that is a part of the answer, with the entry it stands in, and \"Not found:\" and what is "
    "missing. Cite the sets or results you name, or none.\n"
    f"- If you found nothing that belongs to the answer, call finish, cite nothing and begin with exactly \"{NOTHING_FOUND}\" "
    "Then say what is missing.\n"
    "- If the question needs a kind, a link or a calculation that this graph or these tools do not have, call not_expressible.\n"
    "Do not offer something that is only near the question as its answer. Not having found something does not mean that the graph "
    "does not hold it. Write for a person who does not know the graph.")

FINISH_SPEC = {"type": "function", "function": {
    "name": "finish",
    "description": ("End the run with the answer. Cite the handles of the sets that are the answer: the "
                    "caller is given every member of each cited set, so do not list members yourself. "
                    "`values` holds any property values the answer states."),
    "parameters": {"type": "object", "properties": {
        "answer": {"type": "string", "description": "one or two sentences"},
        "handles": {"type": "array", "items": {"type": "string"}},
        "values": {"type": "array", "items": {"type": "object", "properties": {
            "id": {"type": "string"}, "property": {"type": "string"},
            "value": {"anyOf": [{"type": "string"}, {"type": "number"}, {"type": "boolean"},
                                {"type": "array", "items": {"type": ["string", "number"]}}]}},
            "required": ["id", "property", "value"]}}},
        "required": ["answer", "handles"]}}}

NOT_EXPRESSIBLE_SPEC = {"type": "function", "function": {
    "name": "not_expressible",
    "description": ("Say that part of the question cannot be expressed with these tools, and what would "
                    "be needed. This ends the run."),
    "parameters": {"type": "object", "properties": {
        "part": {"type": "string", "minLength": 1}, "needs": {"type": "string", "minLength": 1}},
        "required": ["part", "needs"]}}}


# --------------------------------------------------------------------------- #
# The checker's verdict
# --------------------------------------------------------------------------- #


@dataclass(frozen=True)
class Verdict:
    """What a checker says about one ``finish`` (V6)."""

    ok: bool
    rule: str
    detail: str = ""
    #: for an accepted finish: ``answered`` (X2) or ``insufficient`` (X4)
    status: str = "answered"
    #: for a refused finish: the refusal the model is given (X3)
    refusal: dict[str, Any] | None = None
    #: for an accepted ``insufficient``: the store's explanation
    reason: str = ""
    #: stated values the checker confirmed against the store (P5)
    values: tuple[dict[str, Any], ...] = ()
    #: under a rows form (P6): the ids that are the answer, in place of cited handles
    ids: tuple[str, ...] | None = None
    complete: bool = True
    #: for an accepted ``insufficient`` (V9): sets the run reached that are not the answer
    related: tuple[str, ...] = ()
    #: for an accepted ``insufficient`` (V10, V11): the reason in the rule's words, in place of the model's text
    said: str = ""


Checker = Callable[[AgentRequest, dict[str, Any], list[Event], HandleStore], Verdict]


def cited(args: dict[str, Any]) -> list[str]:
    """The handles a ``finish`` cites, in order, each once."""
    raw = args.get("handles")
    if isinstance(raw, str):
        raw = [raw]
    return list(dict.fromkeys(str(h) for h in (raw or [])))


def handles_exist(request: AgentRequest, args: dict[str, Any], events: list[Event],
                  handles: HandleStore) -> Verdict:
    """V2, and the whole of the ``model`` stop rule: the cited handles are sets of this run."""
    held = handles.handles()
    unknown = [h for h in cited(args) if h not in held]
    if not unknown:
        return Verdict(True, "V2")
    detail = f"unknown handle(s) {unknown}"
    refusal = (E.choice("invalid_request", detail, "handles", unknown, held, what="handles", rule="V2") if held
               else E.refusal("invalid_request", detail, "this run holds no set yet: make one with a tool first",
                              [E.problem("handles", unknown)], rule="V2"))
    return Verdict(False, "V2", detail, refusal=refusal)


@dataclass
class Session:
    """What one run needs beside its log and its model."""

    box: ToolBox
    handles: HandleStore
    check: Checker = handles_exist
    stop_rule: str = "model"
    system: str | None = None
    user_text: str | None = None
    #: writes the answer text from the full sets (P4): ``(request, the model's sentence, records)``
    compose: Callable[[AgentRequest, str, list[SetRecord]], str] | None = None
    #: shapes a tool result before it is logged (P6); ``None`` is ``views``
    shape: Callable[[dict[str, Any]], dict[str, Any]] | None = None
    #: the finish the model is offered; a rows form (P6) lists ids in place of handles
    finish_spec: dict[str, Any] = field(default_factory=lambda: FINISH_SPEC)
    parallel: int = PARALLEL
    prompt_hash: str | None = None
    #: reads shared names before a run ends (A1-A11); ``None`` leaves the answer as cited
    readings: Readings | None = None
    #: may the model itself be offered ``ask_caller`` in an interactive run? Not when the rules ask (A7)
    offer_ask: bool = True
    #: protect the run from the graph's text (U1-U7)
    wrap: bool = False
    extra: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if self.stop_rule not in STOP_RULES:
            raise ValueError(f"stop_rule must be one of {STOP_RULES}")
        if self.parallel < 1:
            raise ValueError("parallel must be at least 1")


# --------------------------------------------------------------------------- #
# Reading the log
# --------------------------------------------------------------------------- #


def identity(name: str, args: Any) -> str:
    """G1: the same tool with the same arguments, as JSON with sorted keys."""
    return name + " " + json.dumps(args, sort_keys=True, ensure_ascii=False, default=str)


def repeat_refusals(events: list[Event]) -> int:
    return sum(1 for e in events if e.type == "tool_result" and isinstance(e.payload.get("content"), dict)
               and e.payload["content"].get("code") == "repeated_call")


def _broke(content: Any) -> bool:
    return isinstance(content, dict) and bool(content.get("broke"))


def _guard(events: list[Event], call: dict[str, Any]) -> dict[str, Any] | None:
    """G2: the refusal for a repeated call, or ``None`` when the call may run."""
    key = identity(call["name"], call.get("arguments"))
    mine = next((e.seq for e in events if e.type == "tool_call" and e.payload["id"] == call["id"]), None)
    earlier = [e for e in events if e.type == "tool_call" and e.payload["id"] != call["id"]
               and (mine is None or e.seq < mine) and identity(e.payload["name"], e.payload.get("arguments")) == key]
    if not earlier:
        return None
    results = results_by_id(events)
    first = results.get(earlier[0].payload["id"])
    content = first.payload.get("content") if first is not None else None
    if len(earlier) == 1 and _broke(content):
        return None
    name = call["name"]
    handle = content.get("handle") if isinstance(content, dict) else None
    if handle:
        fix = f"use {handle}, which that call returned"
    elif E.is_refusal(content) and content.get("fix"):
        fix = f"that call was refused; do what its fix said: {content['fix']}"
    else:
        fix = "use the earlier result; change an argument to ask something new"
    return E.refusal("repeated_call", f"{name} was already called with these arguments ({len(earlier) + 1} times now)",
                     fix, [E.problem("call", name, [handle] if handle else [])])


def _planted(events: list[Event], call: dict[str, Any]) -> dict[str, Any] | None:
    """U7: the refusal for a call that uses an identifier the run has met only inside a text of the graph."""
    asked = next((e.seq for e in events if e.type == "model_call"
                  and any(c["id"] == call["id"] for c in e.payload.get("tool_calls") or [])), None)
    results = [e.payload.get("content") for e in events if e.type == "tool_result" and (asked is None or e.seq < asked)]
    found = only_in_text(call["arguments"], events[0].payload["question"], results)
    if not found:
        return None
    return E.refusal("invalid_request", f"{', '.join(found)} was read only inside a text of the graph",
                     "use identifiers that the question or a result gives as an entry's own; go on with the question",
                     [E.problem("call", call["name"])], rule="U7")


def _unclosed_exits(events: list[Event]) -> list[dict[str, Any]]:
    """An exit that has its accepting result but no envelope yet (the process died in between)."""
    last = last_model_call(events)
    if last is None or any(e.type == "envelope" and e.seq > last.seq and e.payload.get("status") != "needs_clarification"
                           for e in events):
        return []
    ok = {e.payload["id"] for e in events if e.type == "tool_result" and e.seq > last.seq
          and isinstance(e.payload.get("content"), dict) and e.payload["content"].get("ok") is True}
    return [c for c in (last.payload.get("tool_calls") or [])
            if c["name"] in ("finish", "not_expressible") and c["id"] in ok and c.get("arguments") is not None]


def wrapped(events: list[Event]) -> bool | None:
    """U5: does this run protect its messages? ``None`` when it has not started."""
    first = next((e for e in events if e.type == "state" and ("prompt_sha256" in e.payload or "untrusted_wrap" in e.payload)), None)
    return None if first is None else bool(first.payload.get("untrusted_wrap"))


def notices(events: list[Event]) -> list[Notice]:
    """U6: where control tokens or a tag of the block were made inert, from the log."""
    out = []
    for source, call, value in [("question", None, events[0].payload["question"]),
                                *((e.payload["name"], e.payload["id"], e.payload.get("content"))
                                  for e in events if e.type == "tool_result")]:
        seen = Originals()
        seen.clean(json.loads(json.dumps(value, default=str)))
        if seen.findings:
            out.append(Notice(source=seen.defuse(source), call=call, kinds=sorted({f.family for f in seen.findings}),
                              count=len(seen.findings)))
    return out


def shortened(events: list[Event]) -> list[ShortenedNotice]:
    """T7: every look at an entity whose longest values it showed only the start of, from the log. A value the run was
    given whole in another way is left out: a filter that finds nothing lists the values it compared."""
    listed = [str(c.get("fix")) for e in events if e.type == "tool_result" and e.payload.get("name") == "filter"
              and isinstance(c := e.payload.get("content"), dict) and c.get("code") == "empty"]

    def whole(value: Any, of: int) -> bool:
        start = value[0] if isinstance(value, list) and len(value) == 1 else value
        return isinstance(start, str) and bool(start) and any(
            re.match(r" \(\d+\)", fix[at + of:]) for fix in listed for at in [fix.find(start)] if at >= 0)

    out = []
    for e in events:
        c = e.payload.get("content") if e.type == "tool_result" else None
        if e.type != "tool_result" or not isinstance(c, dict) or not isinstance(c.get("shortened"), dict):
            continue
        names = [str(r["name"]) for r in c.get("rows") or [] if isinstance(r, dict) and r.get("name")]
        entity = str(c.get("id"))
        parts = [PartRead(property=p, **how) for p, how in c["shortened"].items()
                 if not (how["unit"] == "characters" and whole((c.get("properties") or {}).get(p), how["of"]))]
        if not parts:
            continue
        said = ", ".join(f"{p.property} ({p.shown:,} of {p.of:,} {p.unit})" for p in parts)
        out.append(ShortenedNotice(code="shortened", source=e.payload["name"], call=e.payload["id"], entity=entity, parts=parts,
                                   text=f"A look at {names[0] if names else entity} ({entity}) showed the model only the start of "
                                        f"some very long values: {said}."))
    return out


def _is_text(value: Any) -> bool:
    """Running text, and not a list or a nested record, which the stores hold as JSON text."""
    return isinstance(value, str) and re.match(r'\s*(\{\s*"|\[\s*[\[{"])', value) is None


def part_read(events: list[Event], short: list[ShortenedNotice], answer: Answer | None) -> list[str]:
    """T7: what a person is told of values read only in part. ``notices`` name every one of them.

    With an answer: the texts it rests on, that is a value it states or a text of an entry it gives. Without one: the
    texts by name, and of lists and nested records only that they were read in part.
    """
    shown = {e.payload["id"]: e.payload["content"] for e in events if e.type == "tool_result" and isinstance(e.payload.get("content"), dict)}
    stated = {(v.id.upper(), v.property) for v in answer.values} if answer is not None else set()
    given = {i.upper() for s in answer.sets for i in s.ids} if answer is not None else set()
    out = []
    for n in short:
        content = shown.get(n.call) or {}
        rows = [r for r in content.get("rows") or [] if isinstance(r, dict)]
        name = next((str(r["name"]) for r in rows if r.get("name")), n.entity)
        ids = {n.entity.upper(), *(str(r.get("id")).upper() for r in rows)}
        texts = [p for p in n.parts if _is_text((content.get("properties") or {}).get(p.property))]
        named = texts if answer is None or ids & given else []
        named = [p for p in n.parts if p in named or any((i, p.property) in stated for i in ids)]
        if named:
            said = ", ".join(f"{p.property} ({p.shown:,} of {p.of:,} {p.unit})" for p in named)
            out.append(f"A look at {name} ({n.entity}) showed the model only the start of some very long values: {said}.")
        if answer is None and len(texts) < len(n.parts):
            out.append(f"Some long background records of \"{name}\" were read only in part.")
    return out


def _close(log: RunLog, run_id: str, env: AnswerEnvelope, state: str) -> AnswerEnvelope:
    events = log.events(run_id)
    if wrapped(events):
        env = env.model_copy(update={"notices": notices(events)})
    if state == "done" and (short := shortened(events)):
        said = "\n\n".join(dict.fromkeys(part_read(events, short, env.answer)))
        env = env.model_copy(update={"notices": [*env.notices, *short], **(
            {} if not said else {"answer": env.answer.model_copy(update={"text": f"{env.answer.text}\n\n{said}"})}
            if env.answer is not None else {"reason": f"{env.reason}\n\n{said}"})})
    return _write_envelope(log, run_id, env, state)


def _last_refused_finish(events: list[Event]) -> str:
    for e in reversed(events):
        if e.type == "validator" and not e.payload.get("ok"):
            return f"{e.payload.get('rule')}: {e.payload.get('detail')}"
    return ""


def specs_for(box: ToolBox, interactive: bool, *, exits_only: bool = False,
              finish_spec: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    """The tool list of one model call. In the wrap-up only the exits are offered (G3)."""
    tools = [] if exits_only else [t.spec for t in box.tools.values() if t.name not in EXITS]
    ne = box.tools.get("not_expressible")
    out = tools + [ne.spec if ne is not None else NOT_EXPRESSIBLE_SPEC, finish_spec or FINISH_SPEC]
    if interactive:
        out.append(ASK_CALLER_SPEC)
    return out


# --------------------------------------------------------------------------- #
# Running the calls of one turn
# --------------------------------------------------------------------------- #


def _bad_arguments(call: dict[str, Any]) -> dict[str, Any] | None:
    if call.get("error") is not None or not isinstance(call.get("arguments"), dict):
        return E.refusal("invalid_request", str(call.get("error") or "arguments missing"),
                         "send the arguments as one JSON object matching the tool's schema",
                         [E.problem("arguments", call.get("raw_arguments"))])
    return None


def _run_tool(session: Session, call: dict[str, Any], gate: Turnstile, ticket: int) -> tuple[dict[str, Any], float]:
    """One tool call. Never raises (T6)."""
    name, started = call["name"], time.monotonic()
    with in_call(call["id"], gate, ticket):
        try:
            content = session.box.tools[name].fn(**call["arguments"])
            if not isinstance(content, dict):
                content = {"ok": True, "result": content}
        except Exception as exc:  # noqa: BLE001 - a tool failure is the model's information, not a crash
            content = E.refusal("invalid_request", f"{name} failed: {type(exc).__name__}: {exc}"[:400],
                                "call it once more; if it fails again, use another tool or finish with what you have",
                                [E.problem("call", name)], broke=True)
    if session.shape is not None:
        content = session.shape(content)
    return content, round(time.monotonic() - started, 4)


def _run_turn(log: RunLog, run_id: str, req: AgentRequest, pend: list[dict[str, Any]],
              session: Session) -> AnswerEnvelope | None:
    """Run the calls of the last turn that have no result. Returns an envelope when an exit ended the run."""
    events = log.events(run_id)
    logged = {e.payload["id"] for e in events if e.type == "tool_call"}
    for c in pend:
        if c["id"] not in logged:
            log.append(run_id, "tool_call", {"id": c["id"], "name": c["name"], "arguments": c.get("arguments")})
    events = log.events(run_id)
    has_result = {e.payload["id"] for e in events if e.type == "tool_result"}

    def result(c: dict[str, Any], content: dict[str, Any], seconds: float = 0.0) -> None:
        if c["id"] not in has_result:
            log.append(run_id, "tool_result", {"id": c["id"], "name": c["name"], "content": content,
                                               "seconds": seconds})
            has_result.add(c["id"])

    exits = [c for c in pend if c["name"] in EXITS]
    others = [c for c in pend if c["name"] not in EXITS and c["id"] not in has_result]

    # T3: decide what runs, run those together, log every result in call order.
    decided: list[tuple[dict[str, Any], dict[str, Any] | None]] = []
    for c in others:
        pre = _bad_arguments(c)
        if pre is None and c["name"] not in session.box.tools:
            names = sorted(n for n in session.box.tools if n not in EXITS) + list(EXITS)
            pre = E.choice("invalid_request", f"unknown tool {c['name']!r}", "tool", c["name"], names, what="a tool")
        if pre is None:
            pre = _guard(events, c)
        if pre is None and session.wrap:
            pre = _planted(events, c)
        decided.append((c, pre))
    runnable = [c for c, pre in decided if pre is None]
    ran: dict[str, tuple[dict[str, Any], float]] = {}
    if runnable:
        gate = Turnstile()
        if len(runnable) == 1 or session.parallel == 1:
            for i, c in enumerate(runnable):
                ran[c["id"]] = _run_tool(session, c, gate, i)
        else:
            with ThreadPoolExecutor(max_workers=min(session.parallel, len(runnable))) as pool:
                futures = [(c, pool.submit(_run_tool, session, c, gate, i)) for i, c in enumerate(runnable)]
                for c, f in futures:
                    ran[c["id"]] = f.result()
    for c, pre in decided:
        if pre is not None:
            result(c, pre)
        else:
            result(c, *ran[c["id"]])

    if not exits:
        return None
    # X10: the first exit runs, after the turn's other calls; later exits are not run.
    for c in exits[1:]:
        result(c, E.refusal("invalid_request", "another exit was called first in this turn",
                            "call one exit, alone, when you are done", [E.problem("call", c["name"])]))
    return _exit(log, run_id, req, exits[0], session, result, already=exits[0]["id"] in has_result)


def _exit(log: RunLog, run_id: str, req: AgentRequest, call: dict[str, Any], session: Session,
          result: Callable[..., None], *, already: bool) -> AnswerEnvelope | None:
    name, cid = call["name"], call["id"]
    bad = _bad_arguments(call)
    if bad is not None:
        result(call, bad)
        return None
    args = call["arguments"]
    events = log.events(run_id)

    if name == "finish":
        begins = _unfinished(args, events)                                                          # X12
        if begins:
            args = _claims_nothing(args, session)
        verdict = _verdict(log, run_id, req, {**call, "arguments": args}, session, events, already,
                           _check_unfinished(session) if begins else session.check)
        if not verdict.ok:
            result(call, verdict.refusal or E.refusal("invalid_request", verdict.detail or "the answer was refused",
                                                      "cite the sets the answer rests on", rule=verdict.rule))
            return None
        if begins:
            result(call, {"ok": True})
            return _without_answer(log, run_id, req, args, session)
        out = None
        if session.readings is not None and verdict.ids is None and not verdict.said:   # V10, V11 keep their own words
            try:
                out = session.readings.review(log, run_id, req, call, session.handles, cited(args),
                                              found_nothing=verdict.status == "insufficient")       # A1-A11
            except Exception as exc:  # noqa: BLE001 - A3, A11: a review that breaks leaves the answer, and says so
                log.append(run_id, "error", {"where": "readings", "detail": f"{type(exc).__name__}: {exc}"[:400]})
                out = ReviewResult()
            if out.clarification is not None:                                                       # A7
                return _ask(log, run_id, cid, out.clarification, out.asked)
        result(call, {"ok": True})
        return _answer(log, run_id, req, args, session, verdict, out)

    if name == "not_expressible":
        part, needs = str(args.get("part") or "").strip(), str(args.get("needs") or "").strip()
        if not part or not needs:
            result(call, E.refusal("invalid_request", "not_expressible needs both the part and what it needs",
                                   "say which part of the question cannot be expressed, and what would be needed",
                                   [E.problem("part", part), E.problem("needs", needs)]))
            return None
        result(call, {"ok": True, "recorded": {"part": part, "needs": needs}})
        env = AnswerEnvelope(run_id=run_id, status="not_expressible", path="loop", trace=_trace(log.events(run_id)),
                             reason=f"{part}: needs {needs}")
        return _close(log, run_id, env, "done")

    # ask_caller
    if not req.interactive or not session.offer_ask:
        result(call, E.refusal("invalid_request", "this run is not interactive; nobody can answer",
                               "choose the most likely reading and say so, or finish with what you have",
                               [E.problem("call", name)]))
        return None
    if answered_at(events) is not None:                     # C2
        result(call, E.refusal("invalid_request", "the caller has already answered once in this run",
                               "use the caller's answer; choose the most likely reading of anything else and say so",
                               [E.problem("call", name)]))
        return None
    try:
        clar = Clarification(resume=run_id, why=str(args.get("why") or ""),
                             questions=distinct_labels([ClarifyQuestion.model_validate(q)
                                                        for q in args.get("questions") or []]))
    except Exception as exc:  # noqa: BLE001 - the model's question was malformed
        result(call, E.refusal("invalid_request", f"malformed questions: {exc}"[:400],
                               "1-4 questions, each with a header, the question and 2-4 options",
                               [E.problem("questions", args.get("questions"))]))
        return None
    return _ask(log, run_id, cid, clar)


def _ask(log: RunLog, run_id: str, cid: str, clar: Clarification, more: dict[str, Any] | None = None) -> AnswerEnvelope:
    """X6: log the question once and pause."""
    if not any(e.type == "clarification" and e.payload.get("phase") == "asked" and e.payload.get("call_id") == cid
               for e in log.events(run_id)):
        log.append(run_id, "clarification", {"phase": "asked", "call_id": cid, **clar.model_dump(mode="json"), **(more or {})})
    env = AnswerEnvelope(run_id=run_id, status="needs_clarification", path="loop", clarification=clar,
                         trace=_trace(log.events(run_id)))
    return _close(log, run_id, env, "needs_clarification")


def _verdict(log: RunLog, run_id: str, req: AgentRequest, call: dict[str, Any], session: Session,
             events: list[Event], already: bool, check: Checker) -> Verdict:
    """The checker's verdict on a finish, logged once (V6)."""
    prior = next((e for e in events if e.type == "validator" and e.payload.get("call_id") == call["id"]), None)
    try:
        verdict = check(req, call["arguments"], events, session.handles)
    except Exception as exc:  # noqa: BLE001 - a checker that breaks refuses; it never accepts by accident
        detail = f"the check failed: {type(exc).__name__}: {exc}"[:400]
        verdict = Verdict(False, "V6", detail, refusal=E.refusal(
            "invalid_request", detail, "cite the handles of the sets the answer rests on, then finish again",
            rule="V6", broke=True))
    if prior is None and not already:
        log.append(run_id, "validator", {"call_id": call["id"], "ok": verdict.ok, "rule": verdict.rule,
                                         "detail": verdict.detail, "status": verdict.status,
                                         "stop_rule": session.stop_rule})
    return verdict


def _unfinished(args: dict[str, Any], events: list[Event]) -> str:
    """X12: the words with which a finish of the last calls says that it is no full answer, or ``""``."""
    last = last_model_call(events)
    if last is None or not last.payload.get("final"):
        return ""
    said = " ".join(str(args.get("answer") or "").split()).lower()
    return next((w for w in (NOT_FULL, NOTHING_FOUND) if said.startswith(w.rstrip(".").lower())), "")


def _claims_nothing(args: dict[str, Any], session: Session) -> dict[str, Any]:
    """X12: what is checked of such a finish. A handle that is no set is left out, and so are ``values``: neither is given to the caller."""
    held = set(session.handles.handles())
    return {"answer": args.get("answer"), "handles": [h for h in cited(args) if h in held]}


def _check_unfinished(session: Session) -> Checker:
    """X12: the checker's own check of a finish that claims no answer. One that has none lets it pass: such a finish cites nothing it could refuse."""
    return getattr(session.check, "unfinished", None) or (
        lambda req, args, events, handles: Verdict(True, "X12", "it says that it is no full answer", status="insufficient"))


def looked_at(events: list[Event]) -> str:
    """X12: the entries a run opened and the words it looked up, as sentences for a person, from the log."""
    calls = {e.payload["id"]: e.payload.get("arguments") for e in events if e.type == "tool_call"}
    opened: dict[str, None] = {}
    words: dict[str, None] = {}
    for e in events:
        c = e.payload.get("content") if e.type == "tool_result" else None
        if not isinstance(c, dict):
            continue
        a = calls.get(e.payload["id"])
        if e.payload.get("name") == "describe" and c.get("kind") == "entity":
            row = next((r for r in c.get("rows") or [] if isinstance(r, dict)), {})
            opened[str(row.get("name") or c.get("id"))] = None
        elif e.payload.get("name") in ("resolve_entity", "find_schema") and isinstance(a, dict) and a.get("text"):
            words[str(a["text"])] = None

    def few(all_: dict[str, None]) -> str:
        named = [f"\"{' '.join(x.split())[:80]}\"" for x in list(all_)[:SAID_AT_MOST]]
        if len(all_) > SAID_AT_MOST:
            return ", ".join(named) + f" and {len(all_) - SAID_AT_MOST} more"
        return " and ".join([", ".join(named[:-1]), named[-1]] if len(named) > 1 else named)

    out = []
    if opened:
        out.append(f"I looked at the {'entries' if len(opened) > 1 else 'entry'} {few(opened)}.")
    elif words:
        out.append(f"I looked for {few(words)}.")
    return " ".join(out)


#: X12: how many entries or words the sentence names.
SAID_AT_MOST = 5


def _without_answer(log: RunLog, run_id: str, req: AgentRequest, args: dict[str, Any], session: Session) -> AnswerEnvelope:
    """X12: the run ends ``insufficient`` in the model's words, with what was looked at; its sets are related, no answer."""
    held = set(session.handles.handles())
    related = [AnswerSet(handle=r.handle, kind=r.kind, total=r.total, complete=r.complete, ids=list(r.ids))
               for r in (session.handles.get(h) for h in cited(args) if h in held) if r.ids or r.total]
    reason = " ".join(x for x in (str(args["answer"]).strip(), looked_at(log.events(run_id))) if x) + _untried(log, run_id, req, session)
    env = AnswerEnvelope(run_id=run_id, status="insufficient", path="loop", trace=_trace(log.events(run_id)), reason=reason,
                         related=related)
    return _close(log, run_id, env, "done")


def _untried(log: RunLog, run_id: str, req: AgentRequest, session: Session) -> str:
    """A7: what a run that stopped without an answer adds to its reason about a shared name it never tried."""
    if session.readings is None:
        return ""
    try:
        said = session.readings.untried(log.events(run_id), req.question)
    except Exception:  # noqa: BLE001 - the reason stands without it
        said = ""
    return f"; {said}" if said else ""


def _answer(log: RunLog, run_id: str, req: AgentRequest, args: dict[str, Any], session: Session,
            verdict: Verdict, read: ReviewResult | None = None) -> AnswerEnvelope:
    text = str(args.get("answer") or "").strip()
    read = read or ReviewResult()
    if read.reason:                                         # A7, or a chosen reading that finds nothing
        env = AnswerEnvelope(run_id=run_id, status="insufficient", path="loop", trace=_trace(log.events(run_id)),
                             reason=read.reason, alternatives=read.alternatives, interpretations=read.interpretations)
        return _close(log, run_id, env, "done")
    if read.sentence is not None:                           # A8
        text = read.sentence
    if read.handles is not None:
        args = {**args, "handles": read.handles}
    if verdict.status == "insufficient" and read.handles is None:
        reason = verdict.said or "; ".join(x for x in (text, verdict.reason) if x) or "the graph holds nothing for this question"
        reason += _untried(log, run_id, req, session)
        held = set(session.handles.handles())
        related = [AnswerSet(handle=r.handle, kind=r.kind, total=r.total, complete=r.complete, ids=list(r.ids))
                   for r in (session.handles.get(h) for h in verdict.related if h in held)]
        env = AnswerEnvelope(run_id=run_id, status="insufficient", path="loop", trace=_trace(log.events(run_id)),
                             reason=reason, related=related)
        return _close(log, run_id, env, "done")
    if verdict.ids is not None:
        # P6: a rows-form run holds only what the model was shown and listed
        sets = [AnswerSet(handle="rows:1", kind="", total=len(verdict.ids), complete=verdict.complete,
                          ids=list(verdict.ids))]
    else:
        held = set(session.handles.handles())
        records = [session.handles.get(h) for h in cited(args) if h in held]
        sets = [AnswerSet(handle=r.handle, kind=r.kind, total=r.total, complete=r.complete, ids=list(r.ids))
                for r in records]
        if session.compose is not None:
            by = {r.handle: r for r in records}
            text = "\n\n".join(session.compose(req, said, [by[h] for h in own if h in by])
                               for said, own in read.parts or [(text, list(by))])
    own = {(str(v["id"]).upper(), v["property"]) for v in read.values}                              # A6
    values = [v for v in verdict.values if str(v.get("id")).upper() not in read.drop_values_of
              and (str(v.get("id")).upper(), v.get("property")) not in own] + read.values
    answer = Answer(text=text, sets=sets, **({"values": values} if values else {}))
    status = "answered" if all(s.complete for s in sets) else "partial"
    citations = [CitationRef(id=i, source=req.graphs[0])
                 for i in dict.fromkeys(i for s in sets for i in s.ids)]
    events = log.events(run_id)
    env = AnswerEnvelope(run_id=run_id, status=status, path="loop", answer=answer, citations=citations,
                         trace=_trace(events), interpretations=read.interpretations)
    if not any(e.type == "answer" for e in events):
        log.append(run_id, "answer", {"text": text, "handles": [s.handle for s in sets]})
    return _close(log, run_id, env, "done")


# --------------------------------------------------------------------------- #
# The loop
# --------------------------------------------------------------------------- #


def _spent(events: list[Event], spent: str) -> str:
    """X7: the reason of a run whose budget is spent: what was looked at, the budget and the last refused finish."""
    refused = _last_refused_finish(events)
    seen = looked_at(events)
    why = f"{spent} spent without an accepted exit" + (f"; the last finish was refused ({refused})" if refused else "")
    return " ".join(x for x in (NOT_FULL, seen, f"({why})") if x)


def _budget(req: AgentRequest, events: list[Event]) -> tuple[int, float]:
    """X7, C6: the step cap and the time budget, with room to finish after the caller's answer."""
    answer = answered_at(events)
    if answer is None:
        return req.budget.steps, req.budget.seconds
    before = [e for e in events if e.seq < answer.seq]
    return (max(req.budget.steps, sum(e.type == "model_call" for e in before) + CALLS_AFTER_ANSWER),
            max(req.budget.seconds, _active_seconds(before) + SECONDS_AFTER_ANSWER))


def drive(log: RunLog, run_id: str, model: Model, session: Session) -> AnswerEnvelope:
    """Drive a run from its log until it ends, pauses or spends its budget. Never raises for the run's own faults."""
    req = log.request(run_id)
    if (session.prompt_hash or session.wrap) and wrapped(log.events(run_id)) is None:
        log.append(run_id, "state", {"state": "running", "prompt_sha256": session.prompt_hash,
                                     "stop_rule": session.stop_rule, **({"untrusted_wrap": True} if session.wrap else {})})
    while True:
        events = log.events(run_id)
        done = _final_envelope(log, run_id, events)
        if done is not None:
            return done

        pend = pending_calls(events) + _unclosed_exits(events)
        if pend:
            env = _run_turn(log, run_id, req, pend, session)
            if env is not None:
                return env
            continue

        steps = sum(1 for e in events if e.type == "model_call")
        max_steps, max_seconds = _budget(req, events)
        spent = (f"step budget of {max_steps} model calls" if steps >= max_steps else
                 f"time budget of {max_seconds:g} s" if _active_seconds(events) >= max_seconds else "")
        if spent:
            reason = _spent(events, spent) + _untried(log, run_id, req, session)
            env = AnswerEnvelope(run_id=run_id, status="insufficient", path="loop", trace=_trace(events),
                                 reason=reason)
            return _close(log, run_id, env, "done")

        final = steps >= max_steps - min(FINAL_CALLS, max_steps // 4)                       # X11
        wrap_up = final or repeat_refusals(events) >= REPEATS_BEFORE_WRAP_UP
        keep = Originals() if session.wrap else None                                        # U1-U3
        messages = rebuild(events, session.system, user_text=session.user_text, originals=keep)
        if wrap_up:
            messages.append({"role": "user", "content": FINAL_NOTE if final else WRAP_UP_NOTE})
        started = time.monotonic()
        may_ask = req.interactive and session.offer_ask and answered_at(events) is None      # C2
        specs = specs_for(session.box, may_ask, exits_only=wrap_up, finish_spec=session.finish_spec)
        try:
            reply = model(messages, keep.clean(specs) if keep is not None else specs)
        except Exception as exc:  # noqa: BLE001 - X9: a failure of the loop is an envelope
            why = f"the model call failed: {type(exc).__name__}: {exc}"[:400]
            log.append(run_id, "error", {"where": "model_call", "detail": why})
            env = AnswerEnvelope(run_id=run_id, status="error", path="loop", trace=_trace(log.events(run_id)),
                                 reason=why)
            return _close(log, run_id, env, "done")
        seconds = round(reply.latency_s or (time.monotonic() - started), 4)
        row = reply.as_row()
        if keep is not None:                    # U3: a name the model copied is the graph's own again
            for c in row["tool_calls"]:
                if isinstance(c.get("arguments"), dict):
                    c["arguments"] = keep.restore(c["arguments"])
        seq = log.append(run_id, "model_call", {
            "step": steps + 1, "text": reply.text, "tool_calls": row["tool_calls"],
            "finish_reason": reply.finish_reason, "status": reply.status, "error": reply.error,
            "usage": reply.usage, "attempts": reply.attempts, "envelope_model": reply.envelope_model,
            "fallback_from": reply.fallback_from, "seconds": seconds, "wrap_up": wrap_up,
            **({"final": True} if final else {}),
        }, served_model=model.served_model)
        for r in reply.repairs:
            log.append(run_id, "repair", {"model_call_seq": seq, **r.as_dict()}, served_model=model.served_model)

        if not reply.tool_calls:
            broken = reply.status != "ok"
            if not broken and _unfinished({"answer": reply.text}, log.events(run_id)):                # X12: said, but not as a call
                args = _claims_nothing({"answer": reply.text}, session)
                if _check_unfinished(session)(req, args, log.events(run_id), session.handles).ok:
                    return _without_answer(log, run_id, req, args, session)
            why = f"the model's reply was {reply.status}" if broken else "the model stopped without an exit"
            why += "" if broken else _untried(log, run_id, req, session)
            env = AnswerEnvelope(run_id=run_id, status="error" if broken else "insufficient", path="loop",
                                 trace=_trace(log.events(run_id)),
                                 reason=why + (f": {reply.error}" if reply.error else ""))
            return _close(log, run_id, env, "done")


__all__ = ["EXITS", "FINISH_SPEC", "NOT_EXPRESSIBLE_SPEC", "PARALLEL", "REPEATS_BEFORE_WRAP_UP", "RESULT_FORMS",
           "STOP_RULES", "FINAL_CALLS", "FINAL_NOTE", "WRAP_UP_NOTE", "Checker", "Session", "Verdict", "cited", "drive", "handles_exist",
           "identity", "notices", "repeat_refusals", "resume", "specs_for", "start", "wrapped"]
