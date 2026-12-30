#!/usr/bin/env python3
"""Ariadne as something another program calls (Era 2, Step 13).

    with Ariadne.open() as ariadne:
        envelope = ariadne.ask("Which books did she write?", "library")

:meth:`Ariadne.ask` runs one question through the agent loop and returns the envelope of
:mod:`utils.agent.contracts`, exactly as :func:`utils.agent.agent.ask` gives it. How a run went is
in the envelope's ``status``; it is never raised. What is raised, always an :class:`AriadneError`,
is a mistake in the call itself, or a store or model that is down before the run can start.

With ``interactive=True`` a question may come back as ``needs_clarification``: the run waits, for as
long as it takes. :meth:`Ariadne.resume` gives the caller's answer and carries the same run on, from
this process or another one:

    envelope = ariadne.ask("Which dishes does Garden Mint season?", "kitchen", interactive=True)
    if envelope.status == "needs_clarification":
        envelope = ariadne.resume(envelope.run_id, [{"question": 0, "choice": "Garden Mint (HB1)"}])

:meth:`Ariadne.workspace` is for a caller that wants to drive the graph itself: the catalog's
read-only tools over one graph, with every result kept as an exact set on this side.

The graph stores are only read. What this module writes is the run log: questions, tool results
and answers, in one SQLite file on this computer.
"""

from __future__ import annotations

import contextlib
import fcntl
import json
import os
import re
import secrets
import sqlite3
import threading
import time
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from utils.agent import errors as E
from utils.agent.agent import ask as run_question
from utils.agent.catalog import HANDLE_PATTERN, IMPLEMENTED, Catalog, catalog_for
from utils.agent.clarify import ResumeError, accept, waiting
from utils.agent.contracts import AgentRequest, AnswerEnvelope, Budget, Caller, Clarification, ClarifyAnswer
from utils.agent.handles import HandleStore
from utils.agent.log import RunLog
from utils.agent.loop import start
from utils.agent.runner import Model, RegistryModel
from utils.agent.tools import Tools, backend_for
from utils.config import endpoint_override_key, endpoint_overrides

REPO = Path(__file__).resolve().parents[2]
#: The configuration the loop was measured with (EXP-2026-12-009), and the contract's own default.
MEASURED_STEPS = 16
MEASURED_SECONDS = 600.0
#: The tools a caller may drive. ``not_expressible`` is an exit of the loop, not a look-up.
WORKSPACE_TOOLS = tuple(t for t in IMPLEMENTED if t != "not_expressible")
MAX_PAGE = 1000

_WORKSPACES = """
CREATE TABLE IF NOT EXISTS workspaces (
    id      TEXT PRIMARY KEY,
    graph   TEXT NOT NULL,
    created REAL NOT NULL
) WITHOUT ROWID;
"""


class AriadneError(Exception):
    """Every error this interface raises on purpose."""


class InvalidRequest(AriadneError):
    """The call itself is wrong: an empty question, a bad budget, no graph named among several."""


class UnknownGraph(InvalidRequest):
    """The graph is not open here."""


class StoreUnavailable(AriadneError):
    """A graph store does not answer, or answers but is empty."""


class ModelUnavailable(AriadneError):
    """The model does not answer, or is not the model it should be."""


class RunNotFound(AriadneError):
    """No such run, or no such workspace, in this run log."""


class RunNotFinished(AriadneError):
    """The run exists but has no envelope yet."""


class RunBusy(AriadneError):
    """Another caller is carrying this run on right now."""


class RunNotWaiting(AriadneError):
    """The run asks nothing, so it cannot be answered."""


class AlreadyAnswered(AriadneError):
    """The run has its answer already. Resume it without one to carry it on, or to read how it ended."""


@dataclass(frozen=True)
class GraphInfo:
    """What can be asked about in one open graph."""

    key: str
    labels: tuple[str, ...]
    relations: tuple[str, ...]


def _store_fault(exc: BaseException) -> bool:
    """Is this the store failing, rather than a fault of ours?"""
    return isinstance(exc, (OSError, TimeoutError)) or \
        type(exc).__module__.split(".")[0] in ("neo4j", "gremlin_python", "aiohttp", "concurrent")


def _connect(graph: str, backend: str) -> Any:
    """A client for one graph's store, checked to answer and to hold something.

    A graph with an ``ARIADNE_ENDPOINT_<DATASET>`` setting is opened there, any other at its backend's shared address,
    as on the command line and in the workbench."""
    own = endpoint_overrides().get(endpoint_override_key(graph))
    try:
        if backend == "neo4j":
            from neo4j import GraphDatabase

            client = GraphDatabase.driver(own or os.environ["NEO4J_URI"],
                                          auth=(os.environ["NEO4J_USER"], os.environ["NEO4J_PASSWORD"]),
                                          notifications_min_severity="OFF")
        elif backend == "gremlin":
            from gremlin_python.driver import client as gremlin
            from gremlin_python.driver.serializer import GraphSONSerializersV3d0

            client = gremlin.Client(own or os.environ["GREMLIN_URI"], "g", message_serializer=GraphSONSerializersV3d0(),
                                    pool_size=8, max_workers=8)
        else:
            raise StoreUnavailable(f"{graph}: no client for a {backend!r} store")
    except KeyError as exc:
        raise StoreUnavailable(f"{graph}: the setting {exc.args[0]} is missing (see .env.example)") from None
    try:
        if backend == "neo4j":
            with client.session() as session:
                held = session.run("MATCH (n) RETURN 1 AS one LIMIT 1").single() is not None
        else:
            held = client.submit("g.V().limit(1).count()").all().result(timeout=20)[0] > 0
    except Exception as exc:  # noqa: BLE001 - whatever the driver raises, the store did not answer
        _close(client)
        raise StoreUnavailable(f"{graph}: the {backend} store does not answer ({type(exc).__name__})") from exc
    if not held:
        _close(client)
        raise StoreUnavailable(f"{graph}: the {backend} store answers but is empty; load the graph first")
    return client


def _close(client: Any) -> None:
    close = getattr(client, "close", None)
    if callable(close):
        close()


class Ariadne:
    """Open graphs, and one model, ready to be asked. Safe to use from several threads."""

    def __init__(self, catalogs: Mapping[str, Catalog], clients: Mapping[str, Any], *,
                 model: str | Model | None = None, log_path: str | Path | None = None) -> None:
        """For graphs the caller opened itself. :meth:`open` does it for this machine's own."""
        if not catalogs:
            raise InvalidRequest("no graph to open")
        if set(catalogs) != set(clients):
            raise InvalidRequest("every graph needs both a card and a store client")
        self._catalogs = dict(catalogs)
        self._clients = dict(clients)
        self._wanted = model
        self._model: Model | None = model if model is not None and not isinstance(model, str) else None
        self._model_lock = threading.Lock()
        self._log_path = Path(log_path) if log_path is not None else REPO / "data" / "cache" / "agent-runs.sqlite"
        self._log_path.parent.mkdir(parents=True, exist_ok=True)

    @classmethod
    def open(cls, graphs: Sequence[str] | None = None, *, model: str | Model | None = None,
             data_dir: str | Path | None = None, log_path: str | Path | None = None) -> "Ariadne":
        """Open this machine's graphs: all that have a card, or those named.

        ``model`` is a name in ``utils/llm/models.yaml`` (default: the registry's default model) or
        any object with the :class:`~utils.agent.runner.Model` interface. It is connected and its
        identity checked at the first :meth:`ask`, so a caller that only uses workspaces needs none.
        """
        from utils.config import load_env
        from utils.planner.cards import load_source_cards

        if isinstance(graphs, str):
            graphs = [graphs]
        load_env()
        cards = load_source_cards(Path(data_dir) if data_dir is not None else REPO / "data")
        names = list(dict.fromkeys(graphs)) if graphs is not None else list(cards)
        unknown = [g for g in names if g not in cards]
        if unknown:
            raise UnknownGraph(f"no card for {unknown}; this machine has: {', '.join(cards) or 'none'}")
        clients: dict[str, Any] = {}
        try:
            for g in names:
                clients[g] = _connect(g, cards[g].runtime_backend)
            return cls({g: catalog_for(cards[g]) for g in names}, clients, model=model, log_path=log_path)
        except BaseException:
            for c in clients.values():
                _close(c)
            raise

    def close(self) -> None:
        """Close the store connections."""
        clients, self._clients = self._clients, {}
        for c in clients.values():
            _close(c)

    def __enter__(self) -> "Ariadne":
        return self

    def __exit__(self, *exc: Any) -> None:
        self.close()

    # -- what is open ------------------------------------------------------ #

    def graphs(self) -> list[GraphInfo]:
        return [GraphInfo(k, tuple(c.labels()), tuple(c.relations())) for k, c in self._catalogs.items()]

    def _known(self, names: Sequence[str]) -> None:
        unknown = [g for g in names if g not in self._catalogs]
        if unknown:
            raise UnknownGraph(f"{unknown} is not open here; open: {', '.join(self._catalogs)}")
        if not self._clients:
            raise InvalidRequest("this Ariadne is closed")

    # -- asking ------------------------------------------------------------ #

    def _request(self, question: str | AgentRequest, graph: str | list[str] | None, interactive: bool,
                 budget: Budget | None, caller: Caller | None) -> AgentRequest:
        measured = Budget(steps=MEASURED_STEPS, seconds=MEASURED_SECONDS)
        if isinstance(question, AgentRequest):
            if graph is not None or interactive or budget is not None or caller is not None:
                raise InvalidRequest("give either a whole AgentRequest or its parts, not both")
            req = question if "budget" in question.model_fields_set else \
                question.model_copy(update={"budget": measured})
        else:
            if graph is None:
                if len(self._catalogs) > 1:
                    raise InvalidRequest(f"name the graph to ask: {', '.join(self._catalogs)}")
                graph = next(iter(self._catalogs))
            try:
                req = AgentRequest(question=question, graph=graph, interactive=interactive,
                                   budget=budget or measured, caller=caller or Caller())
            except ValueError as exc:
                raise InvalidRequest(f"not a valid request: {exc}") from exc
        if not req.question.strip():
            raise InvalidRequest("the question is empty")
        if not req.graphs or len(set(req.graphs)) != len(req.graphs):
            raise InvalidRequest("name at least one graph, each once")
        if req.mode == "fast":
            raise InvalidRequest("this interface runs the agent loop; mode 'fast' is the pipeline's own path")
        self._known(req.graphs)
        return req

    def _connected_model(self) -> Model:
        with self._model_lock:
            if self._model is None:
                from utils.llm import registry
                from utils.llm.types import LLMUnavailable

                specs = registry.load()
                try:
                    spec = specs[self._wanted] if self._wanted else specs.default  # type: ignore[index]
                except KeyError as exc:
                    raise InvalidRequest(str(exc.args[0])) from None
                kw = {"reasoning": spec.reasoning_default} if spec.reasoning_param and spec.reasoning_default else {}
                try:
                    self._model = RegistryModel(spec, **kw)
                except (registry.IdentityMismatch, LLMUnavailable, OSError) as exc:
                    raise ModelUnavailable(f"{spec.name}: {exc}") from exc
            return self._model

    def ask(self, question: str | AgentRequest, graph: str | list[str] | None = None, *, interactive: bool = False,
            budget: Budget | None = None, caller: Caller | None = None) -> AnswerEnvelope:
        """One question, one envelope. Blocks until the run ends, at most about ``budget.seconds``.

        ``graph`` may be left out when one graph is open. Read ``status`` before ``answer``:
        With ``interactive`` the run may stop to ask back (``needs_clarification``); see :meth:`resume`.
        ``insufficient`` and ``not_expressible`` are results, with their ``reason``. When a name in the
        question belongs to several entries, ``interpretations`` says which sets belong to which.

        Names and other text in the envelope are the graph's own, as they are stored. A caller that shows
        them to a model should treat them as data (:mod:`utils.agent.untrusted`).
        """
        req = self._request(question, graph, interactive, budget, caller)
        model = self._connected_model()
        with RunLog(self._log_path) as log:
            run_id = start(log, req)
        with self._driving(run_id):
            return run_question(req, model, self._catalogs, self._clients, self._log_path, run_id=run_id)

    @contextlib.contextmanager
    def _driving(self, run_id: str) -> Iterator[None]:
        """One driver a run, among all processes that share this log. The system frees the lock of one that dies."""
        folder = self._log_path.with_name(self._log_path.name + ".locks")
        folder.mkdir(exist_ok=True)
        path = folder / f"{run_id}.lock"
        while True:
            with path.open("a") as held:
                try:
                    fcntl.flock(held, fcntl.LOCK_EX | fcntl.LOCK_NB)
                except BlockingIOError:
                    raise RunBusy(f"run {run_id} is being carried on by another caller") from None
                if not path.exists() or os.fstat(held.fileno()).st_ino != path.stat().st_ino:
                    continue                    # the one before us removed the file between our open and our lock
                try:
                    yield
                finally:
                    path.unlink(missing_ok=True)
                return

    def resume(self, run_id: str, answers: Sequence[ClarifyAnswer | Mapping[str, Any]] | None = None) -> AnswerEnvelope:
        """Answer a run that asked back, and carry it on to its end. Blocks as :meth:`ask` does.

        ``answers`` holds one entry for each question of ``clarification.questions``: ``question`` is its
        position from 0, with one of ``choice`` (an option's label, as shown), ``all`` (true: every reading,
        where ``allow_all`` is set) or ``text`` (an identifier, or the caller's own words). An answer that does
        not fit raises :class:`InvalidRequest` and leaves the run waiting.

        Without ``answers``, a run that stopped after it was answered (the process died, say) is carried on, and one
        that has ended gives its envelope again. An answered run has at least 60 seconds and four model
        calls left, so it can pass the budget it began with. Waiting is never counted.
        """
        with RunLog(self._log_path) as log:
            try:
                req = log.request(run_id)
            except KeyError:
                raise RunNotFound(f"no run {run_id!r}") from None
            self._known(req.graphs)
            with self._driving(run_id):
                if answers is None:
                    if waiting(log, run_id) is not None:
                        raise InvalidRequest(f"run {run_id} is waiting for an answer; give one entry for each question")
                    last = next((e for e in reversed(log.events(run_id)) if e.type != "state"), None)
                    if last is not None and last.type == "envelope":
                        return AnswerEnvelope.model_validate(last.payload)
                model = self._connected_model()     # before the answer is written: a model that is down leaves the run waiting
                if answers is not None:
                    try:
                        accept(log, run_id, answers if isinstance(answers, (str, bytes, Mapping)) else list(answers))  # type: ignore[arg-type]
                    except ResumeError as exc:
                        kind = {"unknown_run": RunNotFound, "not_waiting": RunNotWaiting, "already_answered": AlreadyAnswered,
                                "bad_answer": InvalidRequest}[exc.code]
                        raise kind(exc.detail) from None
                return run_question(req, model, self._catalogs, self._clients, self._log_path, run_id=run_id)

    def waiting(self, run_id: str) -> Clarification | None:
        """What a run is waiting to be told, or ``None`` when it asks nothing."""
        with RunLog(self._log_path, commit="read") as log:
            try:
                return waiting(log, run_id)
            except ResumeError as exc:
                raise RunNotFound(exc.detail) from None

    def envelope(self, run_id: str) -> AnswerEnvelope:
        """The envelope of an earlier run, from the run log."""
        with RunLog(self._log_path, commit="read") as log:
            try:
                log.run(run_id)
            except KeyError:
                raise RunNotFound(f"no run {run_id!r}") from None
            events = [e for e in log.events(run_id) if e.type != "state"]
        if events[-1].type != "envelope":
            raise RunNotFinished(f"run {run_id} has no envelope yet")
        return AnswerEnvelope.model_validate(events[-1].payload)

    # -- driving the tools ------------------------------------------------- #

    def workspace(self, graph: str, workspace_id: str | None = None) -> "Workspace":
        """A new workspace over one graph, or an earlier one with its sets."""
        self._known([graph])
        with contextlib.closing(sqlite3.connect(self._log_path, timeout=30)) as db, db:
            db.executescript(_WORKSPACES)
            if workspace_id is None:
                workspace_id = "w_" + secrets.token_hex(12)
                db.execute("INSERT INTO workspaces (id, graph, created) VALUES (?,?,?)",
                           (workspace_id, graph, time.time()))
            else:
                row = db.execute("SELECT graph FROM workspaces WHERE id = ?", (workspace_id,)).fetchone()
                if row is None:
                    raise RunNotFound(f"no workspace {workspace_id!r}")
                if row[0] != graph:
                    raise InvalidRequest(f"workspace {workspace_id} is over {row[0]!r}, not {graph!r}")
        return Workspace(workspace_id, graph, self._catalogs[graph], self._clients[graph], self._log_path)


class Workspace:
    """The read-only graph tools over one graph, and the sets they made. One call at a time."""

    def __init__(self, workspace_id: str, graph: str, catalog: Catalog, client: Any, log_path: Path) -> None:
        self.id = workspace_id
        self.graph = graph
        self._handles = HandleStore(log_path, workspace_id)
        self._tools = Tools(catalog, backend_for(catalog, client), self._handles, for_loop=True)
        self._specs = {s["function"]["name"]: s["function"] for s in catalog.specs("names")
                       if s["function"]["name"] in WORKSPACE_TOOLS}
        self._lock = threading.Lock()

    def tools(self) -> list[dict[str, Any]]:
        """Each tool's name, description and argument schema."""
        return [json.loads(json.dumps(s)) for s in self._specs.values()]

    def call(self, tool: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
        """Run one tool. A call the tool refuses is a result: ``ok`` is false and ``fix`` says what to send."""
        if tool not in self._specs:
            return E.choice("invalid_request", f"unknown tool {tool!r}", "tool", tool, list(self._specs), what="a tool")
        with self._lock:
            # the loop's guard against repeating itself does not apply to a caller that may have forgotten
            self._tools._seen.clear()  # noqa: SLF001 - same package
            try:
                return self._tools.call(tool, dict(arguments or {}))
            except Exception as exc:
                if _store_fault(exc):
                    raise StoreUnavailable(f"{self.graph}: the store failed during {tool} "
                                           f"({type(exc).__name__})") from exc
                raise

    def members(self, handle: str, after: str | None = None, size: int = 100) -> dict[str, Any]:
        """One page of a set's ids, in order. Pass ``next`` as ``after`` until it is ``None``."""
        if not isinstance(size, int) or isinstance(size, bool) or not 1 <= size <= MAX_PAGE:
            raise InvalidRequest(f"size must be a whole number from 1 to {MAX_PAGE}")
        if not isinstance(handle, str) or not re.match(HANDLE_PATTERN, handle):
            raise InvalidRequest(f"{handle!r} is not a set handle (they look like set:3)")
        try:
            rec = self._handles.get(handle)
        except KeyError:
            raise InvalidRequest(f"{handle} is not a set of this workspace; it holds: "
                                 f"{', '.join(self._handles.handles()) or 'none yet'}") from None
        ids = self._handles.page(handle, after, size)
        more = bool(ids) and ids[-1] != rec.ids[-1]
        return {"handle": handle, "kind": rec.kind, "total": rec.total, "complete": rec.complete, "ids": ids,
                "next": ids[-1] if more else None}

    def close(self) -> None:
        self._handles.close()

    def __enter__(self) -> "Workspace":
        return self

    def __exit__(self, *exc: Any) -> None:
        self.close()


__all__ = ["MEASURED_SECONDS", "MEASURED_STEPS", "WORKSPACE_TOOLS", "AlreadyAnswered", "Ariadne", "AriadneError",
           "GraphInfo", "InvalidRequest", "ModelUnavailable", "RunBusy", "RunNotFinished", "RunNotFound", "RunNotWaiting",
           "StoreUnavailable", "UnknownGraph",
           "Workspace"]
