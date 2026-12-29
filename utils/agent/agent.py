#!/usr/bin/env python3
"""One question through the agent loop: the pieces of Steps 3 to 11 put together (Era 2, Step 11).

:func:`open_session` builds what :func:`utils.agent.loop.drive` needs for one run on one graph:
the tools the catalog implements, the validator, the prompt and the complete-answer writer.
:func:`ask` runs one question from start to envelope. Nothing here names a graph.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

from utils.agent import answer as A
from utils.agent import loop as L
from utils.agent.catalog import HANDLE_PATTERN, IMPLEMENTED, Catalog
from utils.agent.contracts import AgentRequest, AnswerEnvelope
from utils.agent.handles import HandleStore
from utils.agent.log import RunLog
from utils.agent.multigraph import Graphs
from utils.agent.readings import MAX_LISTS, Judge, Readings, clarify_on
from utils.agent.prompt import prompt_hash, system_prompt
from utils.agent.runner import ToolBox
from utils.agent.tools import Tools, backend_for
from utils.agent.untrusted import Originals, wrap_on
from utils.agent.validator import Validator


def _inert(judge: Judge | None, wrap: bool) -> Judge | None:
    """U2: the run's model, asked beside the loop (V5, V11, A5), is sent no control token either."""
    if judge is None or not wrap:
        return judge

    def ask_judge(messages: list[dict[str, Any]], tools: list[dict[str, Any]]) -> Any:
        keep = Originals()
        return judge(keep.clean(messages), keep.clean(tools))

    return ask_judge


def _needs_handle(spec: dict[str, Any]) -> bool:
    params = spec["function"].get("parameters") or {}
    props = params.get("properties") or {}
    return any(props.get(k, {}).get("pattern") == HANDLE_PATTERN for k in params.get("required") or [])


def open_session(catalog: Catalog, backend: Any, handles: HandleStore, *, interactive: bool = False,
                 stop_rule: str = "validator", result_form: str = "views",
                 decide: Callable[..., bool | None] | None = None, name_dataset: str | None = None,
                 parallel: int = L.PARALLEL, judge: Judge | None = None,
                 clarify: bool | None = None, max_lists: int = MAX_LISTS,
                 model_decides: bool = False, question: str = "",
                 wrap: bool | None = None) -> tuple[L.Session, Tools]:
    """The session for one run. Only the tools that run are offered: one that would only refuse
    teaches the model nothing, and a question that needs it should end ``not_expressible``.

    Unless ``ARIADNE_AGENT_CLARIFY`` is off, shared names are read by rule (A1-A11), and the model is shown the same tools and prompt whether or not the caller can be asked.
    ``clarify`` overrides the switch. When the question does not say which entry it means, up to
    ``max_lists`` lists are shown together; above that the caller is asked (A6, A7). Only hard evidence decides; with
    ``model_decides`` the run's model may also decide from descriptive words (A5).

    ``wrap`` overrides ``ARIADNE_UNTRUSTED_WRAP``: text from the graph reaches the model as data (U1-U7)."""
    wrap = wrap_on() if wrap is None else wrap
    judge = _inert(judge, wrap)
    if result_form not in L.RESULT_FORMS:
        raise ValueError(f"result_form must be one of {L.RESULT_FORMS}")
    tools = Tools(catalog, backend, handles, name_dataset=name_dataset, for_loop=True, question=question)
    rows = result_form != "views"
    clarify = (clarify_on() if clarify is None else clarify) and not rows and backend is not None
    interactive = interactive and not clarify
    box = ToolBox()
    for name, tool in tools.toolbox().tools.items():
        # a rows-form run is shown no handle, so a tool that must be given one is not offered
        if name in IMPLEMENTED and not (rows and _needs_handle(tool.spec)):
            box.add(tool.spec, tool.fn)
    check: Any = A.rows_check if rows else Validator.for_tools(tools, stop_rule=stop_rule, decide=decide, judge=judge)
    finish_spec = A.ROWS_FINISH_SPEC if rows else L.FINISH_SPEC
    specs = L.specs_for(box, interactive, finish_spec=finish_spec)
    system = system_prompt(catalog, specs, interactive=interactive, result_form=result_form, wrap=wrap)
    session = L.Session(
        box=box, handles=handles, check=check, stop_rule="model" if rows else stop_rule, system=system,
        compose=None if rows else A.composer_for(backend), shape=A.rows_form(result_form) if rows else None,
        finish_spec=finish_spec, parallel=parallel, prompt_hash=prompt_hash(system),
        readings=Readings(catalog, tools, judge=judge if model_decides else None, max_lists=max_lists) if clarify else None,
        offer_ask=not clarify, wrap=wrap,
        extra={"result_form": result_form})
    return session, tools


class _Labels:
    """The labels of several cards, as the one thing the validator reads from a card."""

    def __init__(self, catalogs: dict[str, Catalog]) -> None:
        self._labels = list(dict.fromkeys(lab for c in catalogs.values() for lab in c.labels()))
        self._models = [c.model for c in catalogs.values()]

    def labels(self) -> list[str]:
        return list(self._labels)

    def gloss(self, label: str) -> str:
        """What the cards say the label is; both, when two graphs hold a kind of that name."""
        return " / ".join(dict.fromkeys(g for m in self._models if label in m.labels and (g := m.labels[label].gloss)))


def open_graphs_session(catalogs: dict[str, Catalog], backends: dict[str, Any], log_path: str | Path, run_id: str, *,
                        interactive: bool = False, stop_rule: str = "validator",
                        decide: Callable[..., bool | None] | None = None,
                        keys_between: Callable[[str, str], list[Any]] | None = None,
                        name_datasets: dict[str, str] | None = None,
                        parallel: int = L.PARALLEL,
                        judge: Judge | None = None, question: str = "",
                        wrap: bool | None = None) -> tuple[L.Session, Graphs, Callable[[], None]]:
    """The session for one run over several graphs (R6), and a function that closes its stores."""
    wrap = wrap_on() if wrap is None else wrap
    judge = _inert(judge, wrap)
    if keys_between is None:
        from utils.planner.join_keys import value_keys_between as keys_between
    whole = HandleStore(log_path, run_id)
    stores = {g: HandleStore(log_path, run_id, graph=g) for g in catalogs}
    tools = {g: Tools(catalogs[g], backends[g], stores[g], name_dataset=(name_datasets or {}).get(g), for_loop=True,
                      question=question)
             for g in catalogs}
    graphs = Graphs(tools, whole, keys_between)
    box = graphs.toolbox(IMPLEMENTED)

    def held(text: str) -> tuple[str, ...]:
        return tuple(dict.fromkeys(i for t in tools.values() for i in Validator.for_tools(t)._held(text)))

    def stored(written: str) -> tuple[str, ...]:
        return tuple(dict.fromkeys(i for t in tools.values() for i in t.store_ids_for(written)))

    def whole_value(written: str, prop: str) -> Any:
        return next((v for t in tools.values() if (v := t.whole_value(written, prop)) is not None), None)

    check = Validator(_Labels(catalogs), stop_rule=stop_rule, held_ids=held, store_ids=stored,  # type: ignore[arg-type]
                      decide=decide, judge=judge, whole=whole_value)
    specs = L.specs_for(box, interactive)
    system = system_prompt(catalogs, specs, interactive=interactive, wrap=wrap)
    session = L.Session(box=box, handles=whole, check=check, stop_rule=stop_rule, system=system,
                        compose=A.composer_for(dict(backends)), parallel=parallel, prompt_hash=prompt_hash(system),
                        wrap=wrap, extra={"result_form": "views", "graphs": list(catalogs)})

    def close() -> None:
        for s in (whole, *stores.values()):
            s.close()

    return session, graphs, close


def ask(request: AgentRequest, model: Any, catalogs: dict[str, Catalog], clients: dict[str, Any],
        log_path: str | Path, *, run_id: str | None = None, **session_kw: Any) -> AnswerEnvelope:
    """Run one question through the loop on the graph, or graphs, its request names.

    ``catalogs`` and ``clients`` are keyed by graph. The run log and the run's sets live in ``log_path``.
    """
    names = request.graphs
    session_kw.setdefault("question", request.question)
    with RunLog(log_path) as log:
        rid = run_id or L.start(log, request)
        if (was := L.wrapped(log.events(rid))) is not None:
            session_kw["wrap"] = was                    # U5: a run ends as it began, whatever the switch says now
        if len(names) == 1:
            g = names[0]
            handles = HandleStore(log_path, rid)
            if any(e.type == "clarification" and e.payload.get("by") == "rule" for e in log.events(rid)):
                session_kw["clarify"] = True        # a run the rules paused is finished by them, whatever the switch says now
            try:
                session, _ = open_session(catalogs[g], backend_for(catalogs[g], clients[g]), handles,
                                          interactive=request.interactive, judge=model, **session_kw)
                return L.drive(log, rid, model, session)
            finally:
                handles.close()
        session_kw.pop("result_form", None)
        for k in ("max_lists", "model_decides"):            # the shared-name rules read one graph
            session_kw.pop(k, None)
        session, _, close = open_graphs_session(
            {g: catalogs[g] for g in names}, {g: backend_for(catalogs[g], clients[g]) for g in names},
            log_path, rid, interactive=request.interactive, judge=model, **session_kw)
        try:
            return L.drive(log, rid, model, session)
        finally:
            close()


__all__ = ["ask", "open_graphs_session", "open_session"]
