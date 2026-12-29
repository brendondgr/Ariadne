"""What the saved runs of the opened public graphs hold: one run's facts, its scored outcome and its question. No model."""
import glob
import json
import os
import sqlite3
import sys
from collections import defaultdict
from pathlib import Path

sys.path[:0] = [".", str(Path(__file__).parent)]
DATA = Path("data-new-graphs")
OUT = DATA / "real-questions"
CLOSED = ("heldout", "held-out", "study", "helsinki", "reports-step15", "private", "openstreet", "twitter", "kitchen")
BACKENDS = ("neo4j", "gremlin")
RIGHT = {"right", "one_reading_right"}


def closed(path) -> bool:
    return any(w in str(path).lower() for w in CLOSED)


def runs(path):
    """``(question, graph, events)`` of every run in one log."""
    try:
        rows = sqlite3.connect(f"file:{path}?mode=ro", uri=True).execute("select run_id,type,payload from events order by run_id,seq").fetchall()
    except sqlite3.Error:
        return
    by = defaultdict(list)
    for r, t, p in rows:
        by[r].append((t, json.loads(p)))
    for ev in by.values():
        q = next((p for t, p in ev if t == "request"), None)
        if q:
            g = q.get("graphs") or q.get("graph")
            yield q["question"], g if isinstance(g, list) else [g], ev


def lookups(question, graphs, ev):
    """The look-ups of a run that A or B may change, each as one key."""
    for t, p in ev:
        if t == "tool_call" and p.get("name") in ("resolve_entity", "find_schema") and isinstance(p.get("arguments"), dict):
            a = dict(p["arguments"])
            g = a.pop("graph", None) or (graphs[0] if len(graphs) == 1 else None)
            if g:
                yield json.dumps([g, question if p["name"] == "resolve_entity" else "", p["name"], a], sort_keys=True)


def ended(ev):
    """``(model calls, spent its steps)`` of a finished run, else ``None``."""
    env = [p for t, p in ev if t == "envelope"]
    return (sum(t == "model_call" for t, _ in ev), "step budget" in str(env[-1].get("reason"))) if env else None


def outcomes(folder, b) -> dict:
    out = {}
    for f in ("scored", "harder.scored", "described.scored"):
        p = Path(folder) / f"loop-{b}.{f}.json"
        if p.exists():
            j = json.loads(p.read_text())
            out.update({x["case_id"]: x.get("outcome") or x.get("verdict") for x in (j["per_question"] if isinstance(j, dict) else j)})
    return out


def questions(graph) -> dict:
    """``id -> (set, question)`` of a graph's asked questions."""
    d = DATA / "reports" / graph
    return {q["id"]: (f, q) for f in ("probes", "probes.harder", "probes.described") if (d / f"{f}.json").exists()
            for q in json.loads((d / f"{f}.json").read_text())}


def graphs() -> list[str]:
    return sorted(g for d in glob.glob(str(DATA / "reports" / "*")) if not closed(g := os.path.basename(d)))
