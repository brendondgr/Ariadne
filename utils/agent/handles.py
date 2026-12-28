#!/usr/bin/env python3
"""Result handles (Era 2, Step 5): every result kept server-side as ``set:<n>``.

The agent never moves rows through the model. A tool's full result is stored
here for the run -- every id, the exact total, whether it is complete, the
query that produced it -- and the model gets back a handle and a bounded view
(:mod:`utils.agent.view`). Later tools take handles as inputs, so building on a
result never drops a row.

Handles live in the run log's SQLite file (table ``handles``), so a run that
resumes after a crash or a clarification still has every set it made.
"""

from __future__ import annotations

import contextlib
import contextvars
import json
import sqlite3
import threading
import time
from collections.abc import Iterator
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from utils.agent.log import use_wal

SCHEMA = """
CREATE TABLE IF NOT EXISTS handles (
    run_id   TEXT NOT NULL,
    n        INTEGER NOT NULL,
    kind     TEXT NOT NULL,
    ids      TEXT NOT NULL,
    total    INTEGER NOT NULL,
    complete INTEGER NOT NULL,
    query    TEXT NOT NULL,
    origin   TEXT NOT NULL,
    created  REAL NOT NULL,
    PRIMARY KEY (run_id, n)
) WITHOUT ROWID;
"""

SET_OPS = ("intersect", "union", "minus")

#: The tool call a ``put`` happens inside, when the agent loop set one (Step 11, T1 and T3).
_CALL: contextvars.ContextVar[dict[str, Any] | None] = contextvars.ContextVar("ariadne_handle_call", default=None)


class Turnstile:
    """Lets the calls of one turn fetch together and still number their sets in call order.

    Each call holds a ticket (its place in the turn). A ``put`` waits until every call with a
    lower ticket has left, so handles come out in call order whatever order the fetches finish in.
    """

    def __init__(self) -> None:
        self._cv = threading.Condition()
        self._left: set[int] = set()

    def wait(self, ticket: int) -> None:
        with self._cv:
            self._cv.wait_for(lambda: all(j in self._left for j in range(ticket)))

    def leave(self, ticket: int) -> None:
        with self._cv:
            self._left.add(ticket)
            self._cv.notify_all()


@contextlib.contextmanager
def in_call(call_id: str, gate: Turnstile | None = None, ticket: int = 0) -> Iterator[None]:
    """Mark every ``put`` in this block as made by tool call ``call_id``.

    A set made by a call that is run again (after a crash between the call and its logged
    result) is returned as it was, not stored twice, so a resumed run keeps its handle numbers.
    """
    token = _CALL.set({"id": call_id, "n": 0, "gate": gate, "ticket": ticket})
    try:
        yield
    finally:
        _CALL.reset(token)
        if gate is not None:
            gate.leave(ticket)


@dataclass(frozen=True)
class SetRecord:
    handle: str
    kind: str
    ids: tuple[str, ...]
    total: int
    complete: bool
    query: str
    origin: dict[str, Any] = field(default_factory=dict)


def _n(handle: str) -> int:
    if not isinstance(handle, str) or not handle.startswith("set:") or not handle[4:].isdigit():
        raise KeyError(f"not a handle: {handle!r} (handles look like set:3)")
    return int(handle[4:])


class HandleStore:
    """The sets of one run. Thread-safe; shares the run log's database file."""

    def __init__(self, path: str | Path, run_id: str, *, graph: str | None = None) -> None:
        self.path = Path(path)
        self.run_id = run_id
        #: In a run over several graphs, each graph's tools hold a store tagged with their graph:
        #: it stamps the sets it makes, and sees only its own (Step 11, rule R6). Untagged sees all.
        self.graph = graph
        self._c = sqlite3.connect(self.path, check_same_thread=False, isolation_level=None, timeout=30)
        self._lock = threading.RLock()
        with self._lock:
            use_wal(self._c)
            self._c.executescript(SCHEMA)

    def close(self) -> None:
        with self._lock:
            self._c.close()

    def put(self, kind: str, ids: list[str] | tuple[str, ...], *, total: int | None = None,
            complete: bool = True, query: str = "", origin: dict[str, Any] | None = None) -> SetRecord:
        """Store a set; returns its record with a new handle. ``total`` defaults to len(ids)."""
        uniq = sorted(set(map(str, ids)))
        tot = len(uniq) if total is None else int(total)
        if complete and tot != len(uniq):
            raise ValueError(f"a complete set's total ({tot}) must equal its ids ({len(uniq)})")
        if not complete and tot < len(uniq):
            raise ValueError("an incomplete set's total cannot be below the ids it holds")
        if self.graph is not None:
            origin = {**(origin or {}), "graph": self.graph}
        ctx = _CALL.get()
        if ctx is not None:
            ctx["n"] += 1
            origin = {**(origin or {}), "call": ctx["id"], "call_n": ctx["n"]}
            made = self._made_by(ctx["id"], ctx["n"])
            if made is not None:
                return made
            if ctx["gate"] is not None:
                ctx["gate"].wait(ctx["ticket"])
        with self._lock:
            self._c.execute("BEGIN IMMEDIATE")
            try:
                n = self._c.execute("SELECT COALESCE(MAX(n), 0) + 1 FROM handles WHERE run_id = ?",
                                    (self.run_id,)).fetchone()[0]
                self._c.execute(
                    "INSERT INTO handles (run_id, n, kind, ids, total, complete, query, origin, created) "
                    "VALUES (?,?,?,?,?,?,?,?,?)",
                    (self.run_id, n, kind, json.dumps(uniq), tot, int(complete), query,
                     json.dumps(origin or {}, sort_keys=True), time.time()))
                self._c.execute("COMMIT")
            except BaseException:
                self._c.execute("ROLLBACK")
                raise
        return SetRecord(f"set:{n}", kind, tuple(uniq), tot, complete, query, origin or {})

    def _made_by(self, call_id: str, call_n: int) -> SetRecord | None:
        with self._lock:
            rows = self._c.execute("SELECT n, origin FROM handles WHERE run_id = ? ORDER BY n",
                                   (self.run_id,)).fetchall()
        for n, origin in rows:
            o = json.loads(origin)
            if o.get("call") == call_id and o.get("call_n") == call_n:
                return self.get(f"set:{n}")
        return None

    def get(self, handle: str) -> SetRecord:
        n = _n(handle)
        with self._lock:
            row = self._c.execute("SELECT kind, ids, total, complete, query, origin FROM handles "
                                  "WHERE run_id = ? AND n = ?", (self.run_id, n)).fetchone()
        if row is None:
            raise KeyError(f"no {handle} in this run")
        origin = json.loads(row[5])
        if self.graph is not None and origin.get("graph") not in (None, self.graph):
            raise KeyError(f"{handle} is a set of graph {origin.get('graph')!r}, not of {self.graph!r}")
        return SetRecord(handle, row[0], tuple(json.loads(row[1])), int(row[2]), bool(row[3]), row[4], origin)

    def handles(self) -> list[str]:
        with self._lock:
            rows = self._c.execute("SELECT n, origin FROM handles WHERE run_id = ? ORDER BY n",
                                   (self.run_id,)).fetchall()
        return [f"set:{n}" for n, origin in rows
                if self.graph is None or json.loads(origin).get("graph") in (None, self.graph)]

    def set_op(self, op: str, a: str, b: str) -> SetRecord:
        """intersect / union / minus of two stored sets, as a new handle.

        Exact when both inputs are complete. If either is not, the result is
        marked incomplete (its total is then what was computed, a lower bound
        for intersect and union, and not meaningful for minus), never guessed.
        """
        if op not in SET_OPS:
            raise ValueError(f"op must be one of {SET_OPS}")
        x, y = self.get(a), self.get(b)
        sx, sy = set(x.ids), set(y.ids)
        out = sx & sy if op == "intersect" else sx | sy if op == "union" else sx - sy
        kind = x.kind if x.kind == y.kind or op == "minus" else f"{x.kind}|{y.kind}"
        return self.put(kind, sorted(out), complete=x.complete and y.complete,
                        query=f"{op}({a}, {b})", origin={"op": op, "inputs": [a, b]})

    def page(self, handle: str, after: str | None = None, size: int = 100) -> list[str]:
        """Keyset paging over a stored set: ids greater than ``after``, in order."""
        ids = self.get(handle).ids
        start = 0
        if after is not None:
            import bisect
            start = bisect.bisect_right(ids, after)
        return list(ids[start:start + size])


__all__ = ["SET_OPS", "HandleStore", "SetRecord", "Turnstile", "in_call"]
