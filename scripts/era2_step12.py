#!/usr/bin/env python3
"""Era 2 Step 12: the shared-name rules over saved runs, with no model.

    uv run python scripts/era2_step12.py replay --logs <dir> [...] --split <tuning|heldout> --out <file>

``replay`` takes the run logs of finished sittings (one SQLite file a question, card-sonnet banks), copies
each to a scratch folder, and gives its accepted ``finish`` to the review of ``utils/agent/readings.py`` as
if the run had just reached it with a caller who can answer. It says what the rules would have done:
nothing, decide, or ask, and whether each reading's result equals the one the bank stored. The saved logs
are only read, and so are the live stores. No model is called: a question the run's model would judge (A5)
counts as asked, so the count of questions asked is an upper bound.
"""

from __future__ import annotations

import argparse
import collections
import json
import re
import shutil
import sqlite3
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(REPO / "scripts"))
#: Opened banks only. The card-2026-11-16-*-heldout banks are sealed for Step 15.
BANK = "card-sonnet-2026-11-16-{ds}-{dec}-{split}"


def load_bank(split: str) -> list[dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    for ds in ("attack", "capec"):
        for dec in ("grounding", "relation_choice", "exit"):
            path = REPO / "docs" / "evaluation" / "banks" / BANK.format(ds=ds, dec=dec, split=split) / "bank.json"
            for q in json.loads(path.read_text())["questions"]:
                out.setdefault(q["id"], q)
    return list(out.values())


def _norm(value: Any) -> str:
    return re.sub(r"^CAPEC:[A-Z-]+:(\d+)$", r"CAPEC-\1", str(value).upper())


def review_one(path: Path, q: dict[str, Any], catalogs: dict[str, Any], clients: dict[str, Any], scratch: Path) -> dict[str, Any]:
    """What the rules do with one saved run."""
    from utils.agent.agent import backend_for
    from utils.agent.handles import HandleStore
    from utils.agent.log import RunLog
    from utils.agent.readings import Readings
    from utils.agent.tools import Tools

    cg = q["card_gen"]
    row: dict[str, Any] = {"id": q["id"], "run": path.parent.name, "kind": cg["kind"], "ambiguity": cg.get("ambiguity"),
                           "tier": q.get("tier"), "question": q["question"], "did": "no_log"}
    if not path.exists():
        return row
    seen = sqlite3.connect(f"file:{path}?mode=ro&immutable=1", uri=True)
    try:
        ended = json.loads(seen.execute("SELECT payload FROM events WHERE type = 'envelope' ORDER BY seq DESC").fetchone()[0])
    finally:
        seen.close()
    row["ended"] = ended["status"]
    if ended["status"] not in ("answered", "partial", "insufficient"):
        return {**row, "did": "no_answer"}
    folder = Path(tempfile.mkdtemp(dir=scratch))
    copy = folder / path.name
    shutil.copy(path, copy)
    with RunLog(copy, commit="replay") as log:
        rid = log.runs()[0]["id"]
        events = log.events(rid)
        last = next((e for e in reversed(events) if e.type == "envelope"), None)
        ok = {e.payload["id"] for e in events if e.type == "tool_result" and e.payload.get("name") == "finish"
              and (e.payload.get("content") or {}).get("ok") is True}
        call = next((e.payload for e in reversed(events) if e.type == "tool_call" and e.payload["id"] in ok), None)
        if last is None or call is None:                # stopped on a budget, not by a finish
            return {**row, "did": "no_answer"}
        req = log.request(rid)
        graph = req.graphs[0]
        handles = HandleStore(copy, rid)
        try:
            tools = Tools(catalogs[graph], backend_for(catalogs[graph], clients[graph]), handles, for_loop=True)
            before = set(handles.handles())
            out = Readings(catalogs[graph], tools).review(log, rid, req.model_copy(update={"interactive": True}), call,
                                                          handles, list(call["arguments"].get("handles") or []),
                                                          found_nothing=last.payload["status"] == "insufficient")
            new = [handles.get(h) for h in handles.handles() if h not in before]
            said = [e.payload for e in log.events(rid) if e.type == "clarification" and e.payload["phase"] == "reading"]
        finally:
            handles.close()
    row["log"] = [{k: r.get(k) for k in ("outcome", "by", "chosen", "why", "name", "reason")} for r in said]
    if out.clarification is not None:
        row.update(did="ask", header=[x.header for x in out.clarification.questions],
                   options=[[o.id, o.total, o.detail] for x in out.clarification.questions for o in x.options],
                   extra=[j.get("extra") for j in (out.asked or {}).get("judged", [])])
    elif out.interpretations:
        row.update(did="decide", by=[i.by for i in out.interpretations], reason=[i.reason for i in out.interpretations],
                   chosen=[i.chosen.id if i.chosen else None for i in out.interpretations])
    else:
        row["did"] = "nothing"
    if cg.get("ambiguity") == "entity" and row["did"] != "nothing":
        got: dict[str, set[str]] = collections.defaultdict(set)
        for r in new:
            if r.origin.get("reading"):
                got[_norm(r.origin["reading"])] |= {_norm(i) for i in r.ids}
        want = {_norm(k): {_norm(i) for i in v} for k, v in cg["readings"].items()}
        row["readings_equal"] = all(got.get(k, set()) == v for k, v in want.items())
    return row


def cmd_replay(a: argparse.Namespace) -> int:
    import era2_step11 as s11
    from utils.agent.catalog import catalog_for
    from utils.config import load_env
    from utils.planner.cards import load_source_cards

    load_env()
    bank = load_bank(a.split)
    catalogs = {k: catalog_for(v) for k, v in load_source_cards(REPO / "data").items()}
    clients = s11.clients(pool=a.workers)
    jobs = [(Path(d) / (re.sub(r"[^A-Za-z0-9]+", "_", q["id"]) + ".sqlite"), q) for d in a.logs for q in bank]
    with tempfile.TemporaryDirectory() as tmp, ThreadPoolExecutor(a.workers) as pool:
        rows = list(pool.map(lambda j: review_one(j[0], j[1], catalogs, clients, Path(tmp)), jobs))
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text(json.dumps(rows, indent=1, sort_keys=True) + "\n")
    part = collections.defaultdict(collections.Counter)
    for r in rows:
        name = r["kind"] + (f":{r['ambiguity']}" if r["ambiguity"] else "")
        part[name][r["did"]] += 1
    for name, c in sorted(part.items()):
        print(f"{name:24}", dict(c))
    asked = collections.Counter(r["run"] for r in rows if r["kind"] == "answerable" and r["did"] == "ask")
    print("one-reading questions asked about, by run:", {Path(d).name[-2:]: asked[Path(d).name] for d in a.logs})
    eq = [r["readings_equal"] for r in rows if "readings_equal" in r]
    print("readings equal to the bank's:", sum(eq), "of", len(eq))
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("replay")
    r.add_argument("--logs", nargs="+", required=True)
    r.add_argument("--split", choices=("tuning", "heldout"), required=True)
    r.add_argument("--out", required=True)
    r.add_argument("--workers", type=int, default=12)
    a = ap.parse_args(argv)
    return {"replay": cmd_replay}[a.cmd](a)


if __name__ == "__main__":
    raise SystemExit(main())
