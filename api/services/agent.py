"""Agent turns in a conversation thread (Era 2, Step 12).

With the composer's Agent switch on, a turn is a run of the agent loop. The thread stores only the
run's id: what the turn shows is read from the run log every time (:func:`snapshot`), so a reload, a
restart of this service or a crash at any point shows where the run really stands, and a waiting
question can still be answered.

A run is driven on a worker thread that outlives the request: closing the page does not lose an answer.
"""

from __future__ import annotations

import logging
import queue
import threading
from collections.abc import Callable, Iterator
from dataclasses import replace
from typing import Any

from api.services.heartbeat import heartbeat_interval_s
from utils.agent.clarify import ResumeError, answered_at
from utils.agent.contracts import AnswerEnvelope
from utils.agent.readings import clarify_on
from utils.agent.service import Runs
from utils.agent.switch import SwitchError
from utils.conversation.naming import deterministic_title
from utils.conversation.store import ConversationStore, TurnRecord

logger = logging.getLogger("ariadne.api.agent")

#: How often a running turn looks at its log for a new step.
POLL_S = 0.5
KEEPALIVE = object()

_runs: Runs | None = None
_opening = threading.Lock()


def get_runs() -> Runs:
    """The process-wide run service (opened when an agent turn first needs it)."""
    global _runs
    with _opening:
        if _runs is None:
            _runs = Runs()
        return _runs


def describe(runs: Runs | None = None) -> dict[str, Any]:
    """What the composer needs to offer the switch: the graphs, and whether the agent may ask."""
    return {"graphs": (runs or get_runs()).graphs(), "asks": clarify_on()}


# --------------------------------------------------------------------------- #
# What a turn shows, read from the run log
# --------------------------------------------------------------------------- #


def snapshot(runs: Runs, run_id: str) -> dict[str, Any]:
    """The state of a run as the thread shows it."""
    try:
        events = runs.events(run_id)
    except Exception:  # noqa: BLE001 - a log that cannot be read is a state to show, not a broken thread
        logger.warning("run log could not be read", exc_info=True)
        events = []
    if not events:
        return {"run_id": run_id, "graph": "", "state": "missing", "calls": 0, "tool": None,
                "clarification": None, "told": None, "envelope": None}
    envs = [e for e in events if e.type == "envelope"]
    last = next(e for e in reversed(events) if e.type != "state")
    env = AnswerEnvelope.model_validate(last.payload) if last.type == "envelope" else None
    paused = env is not None and env.clarification is not None
    answered = answered_at(events)
    asked = next((e.payload["clarification"] for e in envs if e.payload.get("clarification")), None)
    tool = next((e.payload.get("name") for e in reversed(events) if e.type == "tool_call"), None)
    return {
        "run_id": run_id, "graph": events[0].payload.get("graph", ""),
        "state": "waiting" if paused else "done" if env is not None else "running",
        "calls": sum(1 for e in events if e.type == "model_call"), "tool": tool,
        "clarification": asked, "told": answered.payload.get("told") if answered else None,
        "envelope": None if env is None or paused else env.model_dump(mode="json"),
    }


def said(snap: dict[str, Any]) -> str:
    """A turn in plain text: what the thread remembers of it, and what an export holds."""
    env = snap["envelope"]
    if env is not None:
        return env["answer"]["text"] if env.get("answer") else f"No answer: {env.get('reason')}"
    if snap["state"] == "waiting":
        return " ".join(q["question"] for q in snap["clarification"]["questions"])
    return "This answer was not finished."


def outcome(snap: dict[str, Any]) -> dict[str, Any]:
    """The turn's status in the workbench's own words."""
    ok = (snap["envelope"] or {}).get("status") == "answered"
    return {"status": "answered" if ok else "partial", "exit_code": 0 if ok else 1}


def run_of(turn: TurnRecord) -> str | None:
    return (turn.payload or {}).get("agent_run") if turn.role == "assistant" else None


def hydrate(turns: list[TurnRecord], runs: Runs | None = None) -> list[TurnRecord]:
    """The turns with every agent turn's content read from its run. Other turns are passed through."""
    out = []
    for t in turns:
        rid = run_of(t)
        if rid is None:
            out.append(t)
            continue
        snap = snapshot(runs or get_runs(), rid)
        out.append(replace(t, payload={**(t.payload or {}), "final_answer": said(snap), **outcome(snap),
                                       "events": [{"type": "agent", "data": snap}]}))
    return out


# --------------------------------------------------------------------------- #
# Streaming
# --------------------------------------------------------------------------- #


def _drive(runs: Runs, run_id: str) -> Iterator[Any]:
    """Drive a run, yielding its snapshot whenever a step was added, and :data:`KEEPALIVE` while quiet."""
    done: queue.Queue[BaseException | None] = queue.Queue()

    def work() -> None:
        try:
            runs.drive(run_id)
            done.put(None)
        except BaseException as exc:  # noqa: BLE001 - handed to the stream
            logger.exception("agent run %s failed", run_id)
            done.put(exc)

    threading.Thread(target=work, daemon=True, name=f"agent-{run_id}").start()
    shown, quiet = None, 0.0
    while True:
        try:
            failed = done.get(timeout=POLL_S)
        except queue.Empty:
            snap = snapshot(runs, run_id)
            if snap["state"] == "running" and (snap["calls"], snap["tool"]) != shown:
                shown, quiet = (snap["calls"], snap["tool"]), 0.0
                yield snap
            else:
                quiet += POLL_S
                if quiet >= heartbeat_interval_s():
                    quiet = 0.0
                    yield KEEPALIVE
            continue
        if failed is not None:
            raise failed
        yield snapshot(runs, run_id)
        return


def _turn(store: ConversationStore, conversation_id: str, question: str, run_id: str) -> None:
    store.append_turn(conversation_id, "user", question=question, mode="query", drafter="deterministic")
    store.append_turn(conversation_id, "assistant", question=question, mode="query", drafter="deterministic",
                      route="graph", payload={"agent_run": run_id, "final_answer": "", "route": "graph",
                                              "route_reason": "agent", "resolved_question": question,
                                              "validation": None, "facts": [], "status": "partial",
                                              "exit_code": 1, "events": []})


def _owned(store: ConversationStore, conversation_id: str, run_id: str) -> bool:
    return any(run_of(t) == run_id for t in store.list_turns(conversation_id))


def _finish(store: ConversationStore, conversation_id: str, snap: dict[str, Any]) -> Iterator[tuple[str, dict[str, Any]]]:
    convo = store.get_conversation(conversation_id)
    yield "conversation", {"conversation_id": conversation_id, "title": convo.title if convo else ""}
    yield "done", outcome(snap)


Item = tuple[str, dict[str, Any]] | object


def _shown(steps: Iterator[Any]) -> Iterator[Any]:
    for s in steps:
        yield s if s is KEEPALIVE else ("agent", s)


def ask(question: str, conversation_id: str, graph: str, store: ConversationStore, runs: Runs) -> Iterator[Item]:
    """A new question. The turn is stored before the run starts, so nothing that happens later loses it."""
    question = (question or "").strip()
    if not question:
        yield "error", {"message": "Question must not be empty."}
        return
    convo = store.get_conversation(conversation_id)
    if convo is None:
        yield "error", {"message": f"Conversation {conversation_id!r} not found."}
        return
    try:
        run_id = runs.start(question, graph, interactive=True)
    except ValueError as exc:
        yield "error", {"message": str(exc)}
        return
    _turn(store, conversation_id, question, run_id)
    if convo.turn_count == 0:
        title = deterministic_title(question)
        store.rename_conversation(conversation_id, title)
        yield "title", {"conversation_id": conversation_id, "title": title}
    yield "agent", snapshot(runs, run_id)
    yield from _shown(_drive(runs, run_id))
    yield from _finish(store, conversation_id, snapshot(runs, run_id))


def go_on(run_id: str, conversation_id: str, answers: list[dict[str, Any]] | None, store: ConversationStore,
          runs: Runs) -> Iterator[Item]:
    """Answer a waiting run, or carry on one that was interrupted (``answers`` is ``None``)."""
    if not _owned(store, conversation_id, run_id):
        yield "error", {"message": "This conversation has no such run."}
        return
    if answers is not None:
        try:
            runs.accept(run_id, answers)
        except ResumeError as exc:
            if exc.code != "already_answered":
                yield "error", {"message": f"The answer was not recorded: {exc.detail}."}
                return
            # answered before, in another tab or before a crash: show what that answer gave
    elif runs.waiting(run_id) is not None:
        yield "agent", snapshot(runs, run_id)
        yield from _finish(store, conversation_id, snapshot(runs, run_id))
        return
    yield "agent", snapshot(runs, run_id)
    yield from _shown(_drive(runs, run_id))
    yield from _finish(store, conversation_id, snapshot(runs, run_id))


def switch(run_id: str, conversation_id: str, reading: str, store: ConversationStore, runs: Runs) -> Iterator[Item]:
    """Another reading's answer, as a new turn. The first turn stays as it is."""
    if not _owned(store, conversation_id, run_id):
        yield "error", {"message": "This conversation has no such run."}
        return
    try:
        env = runs.switch(run_id, reading)
    except SwitchError as exc:
        yield "error", {"message": f"The reading was not changed: {exc.detail}."}
        return
    chosen = env.interpretations[0].chosen
    assert chosen is not None
    before = (snapshot(runs, run_id).get("envelope") or {}).get("interpretations") or []
    every = any(i["chosen"] is None for i in before)            # the page says the same: `switchWords` in web/lib/agent.ts
    _turn(store, conversation_id, f"Show only {chosen.label}" if every else f"Show {chosen.label} instead", env.run_id)
    snap = snapshot(runs, env.run_id)
    yield "agent", snap
    yield from _finish(store, conversation_id, snap)


def stream(items: Iterator[Item], sse: Callable[[str, dict[str, Any]], str], keepalive: Callable[[], str]) -> Iterator[str]:
    """The items as SSE frames; a failure becomes an ``error`` event."""
    try:
        for item in items:
            yield keepalive() if item is KEEPALIVE else sse(*item)  # type: ignore[misc]
    except Exception as exc:  # noqa: BLE001 - any failure becomes a clean error event
        logger.exception("agent turn failed")
        yield sse("error", {"message": f"{type(exc).__name__}: {exc}"})


__all__ = ["ask", "describe", "get_runs", "go_on", "hydrate", "snapshot", "stream", "switch"]
