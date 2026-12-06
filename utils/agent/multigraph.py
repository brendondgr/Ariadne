#!/usr/bin/env python3
"""One run over several graphs (Era 2, Step 11, rule R6).

A set belongs to one graph. Each call names its graph, and ``join`` carries a set into another
graph through a declared join key (:mod:`utils.planner.join_keys`), by exact value. With no
declared key between the two graphs it is refused, and the fix names the keys that exist.

Nothing here names a graph: the graphs are the keys of the catalogs it is given, and the keys
and the way each side writes them are read from the declarations.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from utils.agent import errors as E
from utils.agent.catalog import HANDLE_PATTERN
from utils.agent.handles import HandleStore
from utils.agent.runner import ToolBox
from utils.agent.tools import Tools

CHUNK = 2000


def _merge(a: Any, b: Any) -> Any:
    """Two JSON schemas of the same tool on two cards, as one: enums are joined, the rest is the first's."""
    if isinstance(a, dict) and isinstance(b, dict):
        out = dict(a)
        for k, v in b.items():
            if k == "enum" and isinstance(a.get(k), list) and isinstance(v, list):
                out[k] = list(dict.fromkeys(list(a[k]) + list(v)))
            elif k in a:
                out[k] = _merge(a[k], v)
        return out
    return a


def _with_graph(spec: dict[str, Any], graphs: list[str]) -> dict[str, Any]:
    fn = dict(spec["function"])
    params = dict(fn.get("parameters") or {"type": "object", "properties": {}})
    params["properties"] = {"graph": {"type": "string", "enum": graphs, "description": "the graph this call reads"},
                            **(params.get("properties") or {})}
    params["required"] = ["graph"] + [r for r in params.get("required") or [] if r != "graph"]
    fn["parameters"] = params
    fn.pop("x-options", None)
    return {"type": "function", "function": fn}


class Graphs:
    """The tools of several graphs behind one toolbox."""

    def __init__(self, tools: dict[str, Tools], handles: HandleStore, keys_between: Callable[[str, str], list[Any]]) -> None:
        if len(tools) < 2:
            raise ValueError("a run over several graphs needs at least two")
        self.tools = tools
        self.handles = handles            # untagged: sees every graph's sets
        self.names = list(tools)
        self._keys = keys_between

    def graph_of(self, handle: str) -> str | None:
        try:
            return self.handles.get(handle).origin.get("graph")
        except KeyError:
            return None

    # ------------------------------------------------------------------ #

    def _call(self, name: str) -> Callable[..., dict[str, Any]]:
        def fn(graph: Any = None, **kw: Any) -> dict[str, Any]:
            if graph not in self.tools:
                return E.choice("invalid_request", f"graph: {graph!r} is not a graph of this run", "graph", graph,
                                self.names, what="graph")
            out = self.tools[graph].call(name, kw)
            wrong = [(k, v, self.graph_of(v)) for k, v in kw.items() if isinstance(v, str)
                     and self.graph_of(v) not in (None, graph)]
            if wrong and E.is_refusal(out):
                k, v, g = wrong[0]
                others = [n for n in self.names if n != graph]
                return E.refusal("invalid_request", f"{k}: {v} is a set of graph {g!r}, and this call reads {graph!r}",
                                 f"call this tool with graph={g!r}, or carry the set over with join(set={v!r}, "
                                 f"to_graph={graph!r})", [E.problem(k, v, others)])
            if isinstance(out, dict) and out.get("ok") is not False:
                out = {**out, "graph": graph}
            return out

        fn.__name__ = name
        return fn

    def join(self, set: Any = None, to_graph: Any = None) -> dict[str, Any]:  # noqa: A002 - the tool's own name
        """R6: the members of ``set`` that carry a declared key, as the entities of ``to_graph`` with that key."""
        src = self.graph_of(set) if isinstance(set, str) else None
        if src is None:
            held = self.handles.handles()
            if not held:
                return E.refusal("invalid_request", f"set: {set!r} is not a set of this run and no set exists yet",
                                 "make a set first, then pass its handle", [E.problem("set", set)])
            return E.choice("invalid_request", f"set: {set!r} is not a set handle of this run", "set", set, held,
                            what="set (a handle you hold)")
        if to_graph not in self.tools or to_graph == src:
            return E.choice("invalid_request", f"to_graph: {to_graph!r} is not another graph of this run", "to_graph",
                            to_graph, [n for n in self.names if n != src], what="to_graph")
        keys = self._keys(src, to_graph)
        if not keys:
            declared = [f"{a} <-> {b} ({k.name})" for i, a in enumerate(self.names) for b in self.names[i + 1:]
                        for k in self._keys(a, b)]
            detail = f"no declared key joins {src!r} and {to_graph!r}"
            if declared:
                return E.choice("not_in_card", detail, "to_graph", to_graph, declared, what="a declared join")
            return E.refusal("not_in_card", detail, "no join is declared between these graphs: answer within one "
                             "graph, or call not_expressible", [E.problem("to_graph", to_graph)])
        key = keys[0]
        here, there = key.endpoint_for(src), key.endpoint_for(to_graph)
        a, b = self.tools[src], self.tools[to_graph]
        rec = self.handles.get(set)
        ids = list(rec.ids)
        props = (here.property, *[p for p, _ in here.where])
        values: list[str] = []
        for i in range(0, len(ids), CHUNK):
            got = a.backend.property_values(ids[i:i + CHUNK], props)
            for node in ids[i:i + CHUNK]:
                row = got.get(node) or {}
                v = row.get(here.property)
                if v in (None, "") or any(str(row.get(p)) != want for p, want in here.where):
                    continue
                for one in (v if isinstance(v, list) else [v]):
                    one = str(one)
                    values.append(one[len(here.prefix):] if here.prefix and one.startswith(here.prefix) else one)
        values = list(dict.fromkeys(values))
        if not values:
            how = f"expand to {' or '.join(here.labels)}" + (f" over {here.via_edge}" if here.via_edge else "")
            return E.refusal("empty", f"no member of {set} carries the key {key.name} ({here.property} of "
                             f"{' or '.join(here.labels)})", f"{how} first, then join that set",
                             [E.problem("set", set, list(here.labels))], reason="no_key_on_members")
        found: dict[str, str] = {}
        matched = 0
        for v in values:
            hit = False
            for label in there.labels:
                for h in b.backend.find_by_value(label, (there.property,), there.prefix + v, limit=CHUNK):
                    found[str(h["id"])] = label
                    hit = True
            matched += hit
        if there.where and found:
            got = b.backend.property_values(sorted(found), tuple(p for p, _ in there.where))
            found = {i: lab for i, lab in found.items()
                     if all(str((got.get(i) or {}).get(p)) == want for p, want in there.where)}
        if not found:
            return E.refusal("empty", f"none of the {len(values)} key values of {set} is held by {to_graph!r}",
                             "the two graphs share no entity here: say so, and finish citing no set",
                             [E.problem("set", set)], reason="no_join_match")
        labels = sorted(set_ for set_ in dict.fromkeys(found.values()))
        out_rec = b.handles.put(labels[0] if len(labels) == 1 else "mixed", sorted(found), complete=rec.complete,
                                total=None if rec.complete else len(found), query=f"join({set}, {key.name})",
                                origin={"tool": "join", "from": set, "key": key.name, "from_graph": src})
        out = {"ok": True, **b._view(out_rec), "graph": to_graph, "key": key.name,
               "matched": matched, "of": len(values)}
        if not rec.complete:
            out["warning"] = {"code": "partial", "detail": "the set joined from was itself incomplete",
                              "fix": "narrow that set before joining"}
        return out

    # ------------------------------------------------------------------ #

    def toolbox(self, implemented: tuple[str, ...]) -> ToolBox:
        box = ToolBox()
        per_graph = {g: t.toolbox().tools for g, t in self.tools.items()}
        first = self.names[0]
        for name, tool in per_graph[first].items():
            if name not in implemented or name == "not_expressible":
                continue
            spec = tool.spec
            for g in self.names[1:]:
                if name in per_graph[g]:
                    spec = _merge(spec, per_graph[g][name].spec)
            box.add(_with_graph(spec, self.names), self._call(name))
        box.add({"type": "function", "function": {
            "name": "join",
            "description": ("Carry a set into another graph: the entities there that hold the same declared key "
                            "as members of the set. Only a declared key joins two graphs."),
            "parameters": {"type": "object", "properties": {
                "set": {"type": "string", "pattern": HANDLE_PATTERN, "description": "a set handle such as set:3"},
                "to_graph": {"type": "string", "enum": self.names}},
                "required": ["set", "to_graph"]}}}, self.join)
        return box


__all__ = ["Graphs"]
