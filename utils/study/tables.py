#!/usr/bin/env python3
"""One free query and its whole result (Era 2, Step 15).

A result is kept as a :class:`Table`: every row, up to :data:`ROW_CAP`, in cells that JSON can carry. A node
is a cell that holds its identifier, kind, name and properties, so ``RETURN n`` and ``RETURN n.id`` name the
same entry. What the model is shown is :func:`view`: the exact number of rows, the kinds, and as many rows as
Ariadne's own view shows.
"""

from __future__ import annotations

import json
import re
import sqlite3
import time
from collections import Counter
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from utils.agent.tools import ENTITY_CHARS, _size, _start
from utils.agent.view import FACET_TOP, SAMPLE, _top
from utils.study.guard import READ_ONLY, NotAllowed, check_cypher, check_gremlin

#: Rows kept of one result. A result that is longer is recorded as capped, never silently cut.
ROW_CAP = 200_000
#: Seconds one query may run: what Ariadne's own queries may (utils/agent/exact.py).
TIMEOUT_S = 60.0
CELL_CHARS, PROP_CHARS = 300, 100
#: Characters a view may take, as JSON: what ``describe`` may show of one entity (agent-loop.md, T7).
VIEW_CHARS = ENTITY_CHARS
#: How a view that is larger is made smaller, step by step: characters of a text, of a property, and rows shown.
_SMALLER = ((150, 50, SAMPLE), (80, 30, SAMPLE), (40, 15, SAMPLE), (40, 15, 3), (40, 15, 1), (40, 15, 0))
ENTRY, LINK, MAP = "~entry", "~link", "~map"


class QueryFailed(RuntimeError):
    """The database refused or stopped the query: its own words, for the model."""


@dataclass
class Table:
    columns: list[str]
    rows: list[list[Any]]
    capped: bool = False
    hints: list[str] = field(default_factory=list)
    seconds: float = 0.0
    #: identifiers of the entries each column holds, in row order, each once (``None``: no entries)
    entries: dict[str, list[str]] = field(default_factory=dict)
    kinds: dict[str, str] = field(default_factory=dict)          # entry -> its kind
    names: dict[str, str] = field(default_factory=dict)

    @property
    def ids(self) -> list[str]:
        """The entries of the first column that holds any: what the result is when it is used as a set."""
        return next(iter(self.entries.values()), [])

    def as_dict(self) -> dict[str, Any]:
        return {"columns": self.columns, "rows": self.rows, "capped": self.capped, "entries": self.entries,
                "kinds": self.kinds, "names": self.names, "hints": self.hints}

    @classmethod
    def of(cls, d: dict[str, Any]) -> "Table":
        return cls(d["columns"], d["rows"], d["capped"], d.get("hints") or [], 0.0, d["entries"], d["kinds"], d["names"])


def is_empty(cell: Any) -> bool:
    if isinstance(cell, dict) and MAP in cell:
        return all(is_empty(v) for _, v in cell[MAP])
    return cell is None or (isinstance(cell, list) and all(is_empty(x) for x in cell))


# --------------------------------------------------------------------------- #
# Running a query
# --------------------------------------------------------------------------- #


def _entry(props: dict[str, Any], label: str, id_props: Iterable[str]) -> dict[str, Any]:
    own = next((str(props[p]) for p in id_props if props.get(p) is not None), None)
    return {ENTRY: own, "label": label, "name": props.get("name"), "props": props}


class CypherStore:
    language = "Cypher"

    def __init__(self, backend: Any, labels: Iterable[str]) -> None:
        self.backend, self.labels = backend, set(labels)

    def _cell(self, v: Any) -> Any:
        from neo4j.graph import Node, Path as P, Relationship

        if isinstance(v, Node):
            lab = next((x for x in sorted(v.labels) if x in self.labels), next(iter(sorted(v.labels)), ""))
            return _entry({k: self._cell(x) for k, x in v.items()}, lab, self.backend.id_props)
        if isinstance(v, Relationship):
            return {LINK: v.type, "props": {k: self._cell(x) for k, x in v.items()}}
        if isinstance(v, P):
            out: list[Any] = [self._cell(v.nodes[0])]
            for r, n in zip(v.relationships, v.nodes[1:], strict=True):
                out += [self._cell(r), self._cell(n)]
            return out
        if isinstance(v, dict):
            return {MAP: [[str(k), self._cell(x)] for k, x in v.items()]}
        if isinstance(v, (list, tuple)):
            return [self._cell(x) for x in v]
        if v is None or isinstance(v, (str, int, float, bool)):
            return v
        return v.iso_format() if hasattr(v, "iso_format") else str(v)

    def run(self, query: str, lists: dict[str, list[Any]] | None = None) -> Table:
        """``lists``: earlier results the query takes, each as a parameter."""
        from neo4j import READ_ACCESS, Query
        from neo4j.exceptions import ClientError, DatabaseError, TransientError

        check_cypher(query)
        started = time.monotonic()
        # READ access: the database itself refuses a write. Warnings are what tells the model that a name is unknown.
        with self.backend.driver.session(default_access_mode=READ_ACCESS, database=self.backend.database,
                                         fetch_size=10_000, notifications_min_severity="WARNING") as s:
            try:
                res = s.run(Query(query.strip().rstrip(";"), timeout=TIMEOUT_S), *([lists] if lists else []))
                cols, rows, capped = list(res.keys()), [], False
                for rec in res:
                    if len(rows) == ROW_CAP:
                        capped = True
                        break
                    rows.append([self._cell(v) for v in rec.values()])
                hints = [] if capped else [f"{n.title} {n.description}" if not n.gql_status else n.status_description
                                           for n in _notes(res)]
            except (ClientError, DatabaseError, TransientError) as exc:
                raise QueryFailed(f"{exc.code}: {exc.message}") from None
        return Table(cols, rows, capped, list(dict.fromkeys(hints)), round(time.monotonic() - started, 4))


@dataclass(frozen=True)
class _Note:
    status_description: str
    gql_status: str = "x"
    title: str = ""
    description: str = ""


def _notes(res: Any) -> list[_Note]:
    out = []
    for o in getattr(res.consume(), "gql_status_objects", None) or []:
        if getattr(o, "is_notification", False):
            out.append(_Note(str(o.status_description)))
    return out


_NAMED = re.compile(r"\b(hasLabel|out|in|both|outE|inE|bothE|values|has|valueMap|elementMap)\s*\(\s*((?:'[^']*'\s*,?\s*)+)")


class GremlinStore:
    language = "Gremlin"

    def __init__(self, backend: Any, labels: Iterable[str], relations: Iterable[str], properties: Iterable[str]) -> None:
        self.backend, self.labels = backend, set(labels)
        self.relations, self.properties = set(relations), set(properties) | set(backend.id_props) | {"name", "id"}

    def unknown(self, script: str) -> list[str]:
        """Names in the script that the graph does not have. Neo4j says this itself; Gremlin says nothing."""
        out = []
        for step, args in _NAMED.findall(script):
            names = re.findall(r"'([^']*)'", args)
            if step == "hasLabel":
                out += [f"the graph has no label {n!r}" for n in names if n not in self.labels | self.relations]
            elif step in ("out", "in", "both", "outE", "inE", "bothE"):
                out += [f"the graph has no edge label {n!r}" for n in names if n not in self.relations]
            elif step == "has":
                key = names[1:2] if len(names) == 3 or names[0] in self.labels else names[:1]
                out += [f"the graph has no property {n!r}" for n in key if n not in self.properties]
            else:
                out += [f"the graph has no property {n!r}" for n in names if n not in self.properties]
        return list(dict.fromkeys(out))

    def _cell(self, v: Any, missing: list[tuple[Any, dict[str, Any]]]) -> Any:
        from gremlin_python.process.traversal import T
        from gremlin_python.structure.graph import Edge, Path as P, Property, Vertex, VertexProperty

        def many(x: Any) -> Any:
            return self._cell(x, missing)

        if isinstance(v, Vertex):
            props: dict[str, Any] = {}
            for p in v.properties or []:
                props[p.key if hasattr(p, "key") else p.label] = many(p.value)
            e = _entry(props, v.label, self.backend.id_props)
            if e[ENTRY] is None:
                missing.append((v.id, e))
            return e
        if isinstance(v, Edge):
            return {LINK: v.label, "props": {p.key: many(p.value) for p in v.properties or []}}
        if isinstance(v, (VertexProperty, Property)):
            return many(v.value)
        if isinstance(v, P):
            return [many(x) for x in v.objects]
        if isinstance(v, dict):
            if T.id in v and T.label in v:                          # elementMap, valueMap(true): an entry with properties
                props = {str(k): many(x[0] if isinstance(x, list) and len(x) == 1 else x) for k, x in v.items()
                         if not isinstance(k, T)}
                if str(v[T.label]) in self.labels:
                    e = _entry(props, str(v[T.label]), self.backend.id_props)
                    if e[ENTRY] is None:
                        missing.append((v[T.id], e))
                    return e
                return {LINK: str(v[T.label]), "props": props}
            return {MAP: [[many(k) if not isinstance(k, (str, T)) else str(k).removeprefix("T."),
                           many(x[0] if isinstance(x, list) and len(x) == 1 else x)] for k, x in v.items()]}
        if isinstance(v, (list, tuple, set)):
            return [many(x) for x in v]
        if isinstance(v, bool) or v is None:
            return v
        if isinstance(v, int):
            return int(v)
        if isinstance(v, float):
            return float(v)
        return v.isoformat() if hasattr(v, "isoformat") else str(v)

    def _fill(self, missing: list[tuple[Any, dict[str, Any]]]) -> None:
        """An entry that came without its identifier (the server sent only its own number for it)."""
        b = self.backend
        own: dict[Any, dict[str, Any]] = {}
        nums = list(dict.fromkeys(n for n, _ in missing))
        for i in range(0, len(nums), 2000):
            q = (f"g.V(nums).project('n', 'id', 'name').by(T.id).by({b._id()}).by(coalesce(__.values('name'), "
                 "__.constant('')))")
            own.update({r["n"]: r for r in b._submit(q, {"nums": nums[i:i + 2000]})})
        for n, e in missing:
            if n in own:
                e[ENTRY], e["name"] = str(own[n]["id"]), own[n]["name"] or e["name"]

    def run(self, query: str, lists: dict[str, list[Any]] | None = None) -> Table:
        """``lists``: earlier results the query takes, each bound to its name beside the script."""
        from concurrent.futures import TimeoutError as Late

        from gremlin_python.driver.protocol import GremlinServerError

        check_gremlin(query, lists or ())
        started = time.monotonic()
        try:
            got = self.backend.client.submit(READ_ONLY + query, *([lists] if lists else [])).all().result(timeout=TIMEOUT_S)
        except GremlinServerError as exc:
            # the script the server saw starts with our line: give the positions of the model's own text
            said = re.sub(r"^\d+: ", "", str(exc))
            said = re.sub(r"(Script\d+\.groovy: |@ line )(\d+)", lambda m: m[1] + str(max(1, int(m[2]) - 1)), said)
            raise QueryFailed(said) from None
        except (TimeoutError, Late):
            raise QueryFailed(f"the query was still running after {TIMEOUT_S:g} s and was given up") from None
        capped, got = len(got) > ROW_CAP, got[:ROW_CAP]
        missing: list[tuple[Any, dict[str, Any]]] = []
        cells = [self._cell(v, missing) for v in got]
        if missing:
            self._fill(missing)
        cols, rows = shape(cells, query, self.properties)
        return Table(cols, rows, capped, self.unknown(query), round(time.monotonic() - started, 4))


def shape(cells: list[Any], script: str, properties: set[str]) -> tuple[list[str], list[list[Any]]]:
    """Gremlin results as columns and rows: ``project`` and ``valueMap`` give columns, ``groupCount`` gives a row
    for each key, ``fold`` is unfolded, and paths of one length give a column for each step."""
    if len(cells) == 1 and isinstance(cells[0], list):
        cells = cells[0]
    if cells and all(isinstance(c, dict) and MAP in c for c in cells):
        keys = [[k if isinstance(k, str) else None for k, _ in c[MAP]] for c in cells]
        every = list(dict.fromkeys(k for ks in keys for k in ks))
        written = set(re.findall(r"['\"]([^'\"]*)['\"]", script)) | properties | {"id", "label"}
        if None not in every and all(k in written for k in every):
            return [str(k) for k in every], [[dict(map(tuple, c[MAP])).get(k) for k in every] for c in cells]
        return ["key", "value"], [[k, v] for c in cells for k, v in c[MAP]]
    if cells and all(isinstance(c, list) for c in cells) and len({len(c) for c in cells}) == 1 and len(cells[0]) > 1 \
            and ".path(" in script:
        return [f"step{i + 1}" for i in range(len(cells[0]))], cells
    return ["result"], [[c] for c in cells]


# --------------------------------------------------------------------------- #
# Which entries a result holds
# --------------------------------------------------------------------------- #


def leaves(cell: Any) -> Iterable[Any]:
    """The single things in a cell: lists and maps opened, links left out."""
    if isinstance(cell, list):
        for x in cell:
            yield from leaves(x)
    elif isinstance(cell, dict) and MAP in cell:
        for _, x in cell[MAP]:
            yield from leaves(x)
    elif not (isinstance(cell, dict) and LINK in cell):
        yield cell


def entries_named(backend: Any, texts: list[str]) -> dict[str, dict[str, Any]]:
    """``{text: entry}`` for the texts the store knows as an identifier. An ATT&CK entry has two (``attack_id`` and ``id``) and Ariadne's
    own reads know it by the first; a query may return either, and both mean the entry."""
    out = {str(d["id"]): d for d in backend.describe_ids(texts, ("name",)) if str(d["id"]) in set(texts)}
    left = [x for x in texts if x not in out]
    if not left or len(backend.id_props) < 2:
        return out
    own: dict[str, str] = {}
    for p in backend.id_props:
        if backend.name == "gremlin":
            got = backend._submit(f"g.V().has('{p}', within(xs)).project('i', 'id').by('{p}').by({backend._id()})", {"xs": left})
        else:
            got = backend._rows(f"MATCH (n) WHERE n.{p} IN $xs RETURN n.{p} AS i, {backend._id('n')} AS id", {"xs": left})
        own.update({str(r["i"]): str(r["id"]) for r in got})
    said = {str(d["id"]): d for d in backend.describe_ids(list(dict.fromkeys(own.values())), ("name",))} if own else {}
    return out | {i: said[x] for i, x in own.items() if x in said}


def find_entries(t: Table, known: Callable[[list[str]], dict[str, dict[str, Any]]]) -> None:
    """Fill ``entries``, ``kinds`` and ``names``. A text column holds entries when the store knows its texts as
    identifiers (``known``, :func:`entries_named`); that is asked of a few first, so a column of descriptions costs one small query."""
    for n, col in enumerate(t.columns):
        texts: list[str] = []
        order: list[tuple[str, str]] = []
        for row in t.rows:
            for x in leaves(row[n]):
                if isinstance(x, dict) and x.get(ENTRY) is not None:
                    i = str(x[ENTRY])
                    t.kinds[i], t.names[i] = x["label"], str(x.get("name") or "")
                    order.append(("entry", i))
                elif isinstance(x, str) and x and len(x) <= 200 and "\n" not in x:
                    order.append(("text", x))
                    texts.append(x)
        held: dict[str, str] = {}
        some = list(dict.fromkeys(texts))
        if some and known(some[:20]):
            for i in range(0, len(some), 2000):
                for text, d in known(some[i:i + 2000]).items():
                    held[text] = own = str(d["id"])
                    t.kinds[own], t.names[own] = str(d.get("label") or ""), str(d.get("name") or "")
        found = list(dict.fromkeys(i if kind == "entry" else held[i] for kind, i in order if kind == "entry" or i in held))
        if found:
            t.entries[col if col not in t.entries else f"{col}#{n}"] = found


# --------------------------------------------------------------------------- #
# What the model sees
# --------------------------------------------------------------------------- #


def _short(v: Any, most: int, prop: int = PROP_CHARS) -> Any:
    if isinstance(v, str):
        return v if len(v) <= most else f"{v[:most]}... (+{len(v) - most} characters)"
    if isinstance(v, dict) and ENTRY in v:
        return {"id": v[ENTRY], "label": v["label"], "properties": {k: _short(x, prop, prop) for k, x in v["props"].items()}}
    if isinstance(v, dict) and LINK in v:
        return {"link": v[LINK]}
    if isinstance(v, dict) and MAP in v:
        return {k if isinstance(k, str) else json.dumps(_short(k, prop, prop), ensure_ascii=False, default=str): _short(x, most, prop)
                for k, x in v[MAP][:FACET_TOP]} | ({"(more)": len(v[MAP]) - FACET_TOP} if len(v[MAP]) > FACET_TOP else {})
    if isinstance(v, list):
        return [_short(x, prop, prop) for x in v[:FACET_TOP]] + ([f"(+{len(v) - FACET_TOP} more)"] if len(v) > FACET_TOP else [])
    return v


def view(handle: str, t: Table) -> dict[str, Any]:
    """The bounded view of a result: exact numbers, the kinds it holds, and its first rows. A view above :data:`VIEW_CHARS`
    shows less of each text, then fewer rows, then fewer columns, and says so. The result itself stays whole."""
    out = _view(handle, t, CELL_CHARS, PROP_CHARS, SAMPLE, len(t.columns))
    if _size(out) <= VIEW_CHARS:
        return out
    for columns in dict.fromkeys(min(n, len(t.columns)) for n in (len(t.columns), 50, 10)):
        for cell, prop, rows in _SMALLER:
            out = _view(handle, t, cell, prop, rows, columns)
            said = [f"a text is cut after {cell} characters, a property after {prop}"] if rows else ["no row is shown, because one row is too large"]
            said += [f"only the first {rows} rows are shown"] if 0 < rows < min(SAMPLE, len(t.rows)) else []
            said += [f"only {columns} of {len(t.columns)} columns are shown"] if columns < len(t.columns) else []
            out["shortened"] = (f"this view may take {VIEW_CHARS:,} characters, so " + "; ".join(said) + ". The handle holds the whole "
                                "result. To read more of it, return fewer columns or describe one entry")
            if _size(out) <= VIEW_CHARS:
                return out
    return {k: out[k] for k in ("handle", "total", "complete", "shortened")}


def _view(handle: str, t: Table, cell: int, prop: int, rows: int, columns: int) -> dict[str, Any]:
    less = (cell, rows, columns) != (CELL_CHARS, SAMPLE, len(t.columns))
    cols = [_short(c, 100) if less else c for c in t.columns[:columns]]
    out: dict[str, Any] = {"handle": handle, "columns": cols, "total": len(t.rows), "complete": not t.capped}
    if t.capped:
        out["note"] = f"only the first {ROW_CAP:,} rows are held; there are more"
    different = len({json.dumps(r, sort_keys=True, default=str) for r in t.rows})
    if different != len(t.rows):
        out["different_rows"] = different
    ids = list(dict.fromkeys(i for v in t.entries.values() for i in v))
    if ids:
        out["facets"] = {"label": _top(dict(Counter(t.kinds.get(i, "") for i in ids)), FACET_TOP)}
        out["entries"] = {_short(c, 100) if less else c: len(v) for c, v in list(t.entries.items())[:columns]}
    out["sample"] = [{c: _short(v, cell, prop) for c, v in zip(cols, r[:columns], strict=True)} for r in t.rows[:rows]]
    out["sample_of"] = len(t.rows)
    if t.hints:
        out["warnings"] = [_short(h, 300) for h in t.hints[:FACET_TOP]] if less else t.hints
    return out


def bounded(text: str) -> str:
    """The words of a database, whole unless they are above :data:`VIEW_CHARS`, and then marked as cut."""
    if _size(text) <= VIEW_CHARS:
        return text
    kept = _start(text, VIEW_CHARS - 60)
    return f"{kept} [the first {len(kept):,} of {len(text):,} characters]"


# --------------------------------------------------------------------------- #
# Keeping them
# --------------------------------------------------------------------------- #


class TableStore:
    """The whole tables of one run, beside its handles in the run's log file."""

    def __init__(self, path: str | Path, run_id: str) -> None:
        self.path, self.run_id = str(path), run_id
        with self._open() as c:
            c.execute("CREATE TABLE IF NOT EXISTS tables (run_id TEXT, handle TEXT, body TEXT, PRIMARY KEY (run_id, handle))")

    def _open(self) -> sqlite3.Connection:
        return sqlite3.connect(self.path, timeout=30)

    def put(self, handle: str, t: Table) -> None:
        with self._open() as c:
            c.execute("INSERT OR REPLACE INTO tables VALUES (?,?,?)",
                      (self.run_id, handle, json.dumps(t.as_dict(), ensure_ascii=False, default=str)))

    def get(self, handle: str) -> Table | None:
        with self._open() as c:
            row = c.execute("SELECT body FROM tables WHERE run_id = ? AND handle = ?", (self.run_id, handle)).fetchone()
        return None if row is None else Table.of(json.loads(row[0]))

    def all(self) -> dict[str, Table]:
        with self._open() as c:
            rows = c.execute("SELECT handle, body FROM tables WHERE run_id = ?", (self.run_id,)).fetchall()
        return {h: Table.of(json.loads(b)) for h, b in rows}


__all__ = ["ENTRY", "LINK", "MAP", "ROW_CAP", "TIMEOUT_S", "CypherStore", "GremlinStore", "NotAllowed", "QueryFailed", "Table",
           "TableStore", "bounded", "entries_named", "find_entries", "is_empty", "leaves", "shape", "view"]
