#!/usr/bin/env python3
"""Runs for people: the command line and the workbench use this one door (Era 2, Step 12).

:class:`Runs` asks a question, takes the caller's answer to a paused run, and switches to another
reading, over one run log file. It holds nothing about a run: the log does, so any process that
opens the same file can go on with a run another one started. Cards, stores and the model are opened
when first needed, so reading a waiting run or refusing a bad answer needs neither.

Every request states its budget (:data:`BUDGET`), the one the loop was measured with; the
request's own default is smaller.
"""

from __future__ import annotations

import logging
import os
import threading
from pathlib import Path
from typing import Any, Literal

from utils.agent import clarify as C
from utils.agent import switch as S
from utils.agent.agent import ask
from utils.agent.answer import composer_for
from utils.agent.contracts import AgentRequest, AnswerEnvelope, Budget, Caller, Clarification
from utils.agent.log import RunLog
from utils.agent.readings import MAX_LISTS, clarify_on
from utils.agent.tools import backend_for

logger = logging.getLogger("ariadne.agent")

#: The budget of the measured setting (Step 11): 16 model calls, 600 seconds.
BUDGET = Budget(steps=16, seconds=600)
RUNS_FILE = "ARIADNE_AGENT_RUNS"


def runs_path() -> Path:
    """``ARIADNE_AGENT_RUNS``, else ``agent_runs.sqlite3`` in the data directory (not in git)."""
    from utils.config import data_dir

    override = os.environ.get(RUNS_FILE, "").strip()
    return Path(override) if override else Path(data_dir()) / "agent_runs.sqlite3"


class _LazyModel:
    """The registry's default model, its identity checked when it is first called."""

    def __init__(self) -> None:
        self._model: Any = None
        self._lock = threading.Lock()

    def _get(self) -> Any:
        with self._lock:
            if self._model is None:
                from utils.agent.runner import RegistryModel
                from utils.llm import registry

                spec = registry.load().default
                self._model = RegistryModel(spec, **({"reasoning": spec.reasoning_default or "medium"}
                                                     if spec.reasoning_param else {}))
            return self._model

    @property
    def served_model(self) -> str:
        return self._get().served_model

    def __call__(self, messages: list[dict[str, Any]], tools: list[dict[str, Any]]) -> Any:
        return self._get()(messages, tools)


class Runs:
    """One run log, and what is needed to drive the runs in it. Safe to share between threads."""

    def __init__(self, path: str | Path | None = None, *, model: Any = None, catalogs: dict[str, Any] | None = None,
                 clients: dict[str, Any] | None = None, max_lists: int = MAX_LISTS) -> None:
        self.path = Path(path) if path is not None else runs_path()
        self.model = model or _LazyModel()
        self._catalogs = catalogs
        self.max_lists = max_lists              # A6, A7: how many lists of a shared name are shown before it asks
        self._clients: dict[str, Any] = dict(clients or {})
        self._backends: dict[str, str] = {}
        self._open_clients: list[Any] = []
        self._lock = threading.Lock()
        self._driving: dict[str, threading.Lock] = {}

    # -- what is opened when needed --------------------------------------------- #

    def catalogs(self) -> dict[str, Any]:
        with self._lock:
            if self._catalogs is None:
                from utils.agent.catalog import catalog_for
                from utils.config import data_dir
                from utils.planner.cards import load_source_cards

                cards = load_source_cards(Path(data_dir()))
                self._backends = {k: v.runtime_backend for k, v in cards.items()}
                self._catalogs = {k: catalog_for(v) for k, v in cards.items()}
            return self._catalogs

    def graphs(self) -> list[str]:
        """The graphs a question can be put to."""
        return sorted(self.catalogs())

    def _client(self, graph: str) -> Any:
        self.catalogs()
        with self._lock:
            if graph not in self._clients:
                self._clients[graph] = client = _connect(self._backends[graph], graph)
                self._open_clients.append(client)
            return self._clients[graph]

    def close(self) -> None:
        for c in self._open_clients:
            c.close()
        self._open_clients.clear()

    def __enter__(self) -> "Runs":
        return self

    def __exit__(self, *exc: Any) -> None:
        self.close()

    # -- a run -------------------------------------------------------------------- #

    def start(self, question: str, graph: str, *, interactive: bool,
              caller: Literal["person", "script", "agent", "mcp"] = "person") -> str:
        """Log a new run and return its id. Drive it with :meth:`drive`.

        A run pauses only for a caller who can answer, and only by the shared-name rules: with
        ``ARIADNE_AGENT_CLARIFY`` off it is the measured loop, which never asks.
        """
        if graph not in self.catalogs():
            raise ValueError(f"no graph {graph!r}; the graphs are {', '.join(self.graphs())}")
        request = AgentRequest(question=question, graph=graph, interactive=interactive and clarify_on(),
                               budget=BUDGET, caller=Caller(kind=caller))
        with RunLog(self.path) as log:
            return log.create_run(request)

    def drive(self, run_id: str) -> AnswerEnvelope:
        """Carry a run on from its log until it ends or pauses. A finished run returns its stored result."""
        with self._lock:
            one = self._driving.setdefault(run_id, threading.Lock())
        with one:                               # two requests for one run: the second gets the first's result
            with RunLog(self.path) as log:
                request = log.request(run_id)
            g = request.graphs[0]
            return ask(request, self.model, self.catalogs(), {g: self._client(g)}, self.path, run_id=run_id,
                       max_lists=self.max_lists)

    def accept(self, run_id: str, answers: list[dict[str, Any]]) -> None:
        """Record the caller's answer (:func:`utils.agent.clarify.accept`)."""
        with RunLog(self.path) as log:
            C.accept(log, run_id, answers)

    def waiting(self, run_id: str) -> Clarification | None:
        with RunLog(self.path) as log:
            return C.waiting(log, run_id)

    def unfinished_answer(self, run_id: str) -> bool:
        """Was this run answered, and stopped before it could finish (a crash)?"""
        with RunLog(self.path) as log:
            events = log.events(run_id)
        return C.answered_at(events) is not None and next(
            e.type for e in reversed(events) if e.type != "state") != "envelope"

    def switch(self, run_id: str, reading: str) -> AnswerEnvelope:
        """Another reading's answer, as a new run (A10). The store is read only for the entries' names; when it
        cannot be, the answer lists their identifiers."""
        def compose(request: AgentRequest, sentence: str, records: list[Any]) -> str:
            g = request.graphs[0]
            try:
                return composer_for(backend_for(self.catalogs()[g], self._client(g)))(request, sentence, records)
            except Exception:  # noqa: BLE001 - the result is already stored; only the names are missing
                logger.warning("the names of the entries could not be read", exc_info=True)
                return composer_for(None)(request, sentence, records)

        with RunLog(self.path) as log:
            return S.switch(log, run_id, reading, compose)

    def question(self, run_id: str) -> str:
        with RunLog(self.path) as log:
            return log.request(run_id).question

    def events(self, run_id: str) -> list[Any]:
        with RunLog(self.path) as log:
            return log.events(run_id)

    # -- the record of the choices ------------------------------------------------- #

    def readings(self) -> list[dict[str, Any]]:
        """Every shared name the look-ups met: ``{run_id, question, name, outcome, chosen, by, reason, ...}``."""
        out = []
        with RunLog(self.path) as log:
            for r in log.runs():
                for e in log.events(r["id"]):
                    p = e.payload
                    if e.type == "clarification" and p.get("phase") == "reading":
                        out.append({"run_id": r["id"], "question": r["question"],
                                    **{k: v for k, v in p.items() if k not in ("phase", "key", "call_id")}})
                    elif e.type == "clarification" and p.get("phase") == "asked":
                        out += [{"run_id": r["id"], "question": r["question"], "outcome": "asked",
                                 "name": opts[0]["name"], "readings": opts}
                                for opts in p.get("readings") or [] if opts]
        return out


def _connect(backend: str, dataset: str) -> Any:
    from utils.specialists.config import SpecialistConfig

    cfg = SpecialistConfig.from_env()
    if backend == "neo4j":
        from neo4j import GraphDatabase

        return GraphDatabase.driver(cfg.endpoint_for("neo4j", dataset), auth=(cfg.neo4j_user, cfg.neo4j_password),
                                    notifications_min_severity="OFF")
    from gremlin_python.driver import client
    from gremlin_python.driver.serializer import GraphSONSerializersV3d0

    return client.Client(cfg.endpoint_for("gremlin", dataset), "g", message_serializer=GraphSONSerializersV3d0(),
                         pool_size=4, max_workers=4)


__all__ = ["BUDGET", "RUNS_FILE", "Runs", "runs_path"]
