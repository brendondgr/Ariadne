#!/usr/bin/env python3
"""Era 2 Step 12: the shared-name rules over saved runs, with no model.

    uv run python scripts/era2_step12.py replay --logs <dir> [...] --split <tuning|heldout> --out <file>

``replay`` takes the run logs of finished sittings (one SQLite file a question, card-sonnet banks), copies
each to a scratch folder, and gives its accepted ``finish`` to the review of ``utils/agent/readings.py`` as
if the run had just reached it with a caller who can answer. It says what the rules would have done:
nothing, decide, give every list, or ask, and whether each reading's result equals the one the bank stored. The saved logs
are only read, and so are the live stores. No model is called: a question the run's model would judge (A5)
counts as undecided, so the count of questions not decided is an upper bound.

    uv run python scripts/era2_step12.py run    --set <items.json> --arm <A|E> --repeat N --workers W --out <dir> --logs <dir>
    uv run python scripts/era2_step12.py asking --from-logs <dir> --out <file> --set <items.json> [--limit 1]
    uv run python scripts/era2_step12.py score  --runs <dir> --set <items.json> --out <file>

``run`` is one sitting of one arm with the served model (EXP-2026-12-023). Arm A is the shipped loop; arm E is the
shared-name rules, which show every entry's list when the question does not say which. The arms that asked (B, C,
C0 and D of EXP-2026-12-015 and -016) are in this file's history. ``asking`` works out, from E's saved logs and with no
model, what the same runs would have given had the rules asked instead: the rules act only after the model's
last call, so the run is taken back to that point and finished with a simulated caller, who always knows
which entry is meant. What asking gains is therefore a ceiling. With ``--limit 4 --words ask`` it asks the model its two
questions about descriptive words on the saved runs (rule A5, off by default): the side report, arm ``words``.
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
    """What the rules do with one saved run, with a caller who can answer."""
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
        row.update(did="every" if any(i.by == "every" for i in out.interpretations) else "decide", by=[i.by for i in out.interpretations], reason=[i.reason for i in out.interpretations],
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
    asked = collections.Counter(r["run"] for r in rows if r["kind"] == "answerable" and r["did"] in ("ask", "every"))
    print("one-reading questions asked about or given several lists, by run:", {Path(d).name[-2:]: asked[Path(d).name] for d in a.logs})
    eq = [r["readings_equal"] for r in rows if "readings_equal" in r]
    print("readings equal to the bank's:", sum(eq), "of", len(eq))
    return 0


# --------------------------------------------------------------------------- #
# Sittings: arms A and E, and asking worked out from E's logs
# --------------------------------------------------------------------------- #

ARMS = {"A": False, "E": True}              # are the shared-name rules on?
STEPS, SECONDS = 16, 600.0


def simulated_caller(item: dict[str, Any], clar: Any, handles: Any) -> tuple[list[dict[str, Any]], list[str]]:
    """The answers of a caller who knows what they mean, and how each was given."""
    found: dict[str, set[str]] = collections.defaultdict(set)
    for h in handles.handles():
        r = handles.get(h)
        if r.origin.get("tool") == "reading" and r.origin.get("reading"):
            found[str(r.origin["reading"])] |= {_norm(i) for i in r.ids}
    gold, answers, how = {_norm(i) for i in item["expected"]}, [], []
    for n, q in enumerate(clar.questions):
        want = item.get("intended")
        hit = next((o for o in q.options if want and o.id == want), None)
        if hit is None and not want:                # one reading only: the choice whose result is the answer
            hit = next((o for o in q.options if o.id and gold and found.get(o.id) == gold), None) or next(
                (o for o in q.options if item.get("anchor_id") and item["anchor_id"] in f"{o.id} {o.label} {o.detail}"), None)
        if hit is not None:
            answers.append({"question": n, "choice": hit.label})
            how.append("offered")
        elif want or item.get("anchor_id"):
            answers.append({"question": n, "text": str(want or item["anchor_id"])})
            how.append("typed")
        elif q.allow_all:
            answers.append({"question": n, "all": True})
            how.append("all")
        else:
            answers.append({"question": n, "choice": q.options[0].label})
            how.append("first")
    return answers, how


def log_file(logs: Path, item: dict[str, Any]) -> Path:
    return logs / (re.sub(r"[^A-Za-z0-9]+", "_", item["id"]) + ".sqlite")


def fill(row: dict[str, Any], env: Any, events: list[Any], wall_s: float) -> dict[str, Any]:
    """The row of one finished run: Step 11's fields, and what the shared-name rules said."""
    import era2_step11 as s11

    row.update(budget=events[0].payload["budget"], alternatives=[a.id for a in env.alternatives],
               likelier=[a.id for a in env.alternatives if a.likelier],
               set_handles=[s.handle for s in env.answer.sets] if env.answer else [],
               interpretations=[{"name": i.name, "by": i.by, "chosen": i.chosen.id if i.chosen else None, "reason": i.reason,
                                 "lists": {r.id: r.handles for r in i.others if r.handles}} for i in env.interpretations],
               judge_calls=sum(len(e.payload.get("replies") or []) for e in events if e.type == "clarification"
                               and e.payload.get("phase") == "reading"),
               rule_errors=[e.payload.get("detail") for e in events if e.type == "error" and e.payload.get("where") == "readings"])
    return s11._fill_row(row, env, events, set(), {}, wall_s)


def sit_one(item: dict[str, Any], arm: str, model: Any, catalogs: dict[str, Any], cl: dict[str, Any], logs: Path) -> dict[str, Any]:
    import time

    from utils.agent.agent import ask
    from utils.agent.contracts import AgentRequest, Budget
    from utils.agent.log import RunLog

    row: dict[str, Any] = {"case_id": item["id"], "id": item["id"], "part": item["part"], "asked": 0}
    path, started = log_file(logs, item), time.monotonic()
    try:
        # E is told that somebody could answer: it must not ask even then (G6)
        request = AgentRequest(question=item["question"], graph=item["dataset"], interactive=ARMS[arm],
                               budget=Budget(steps=STEPS, seconds=SECONDS))
        with RunLog(path) as log:
            rid = log.create_run(request)
        env = ask(request, model, catalogs, cl, path, run_id=rid, clarify=ARMS[arm])
        with RunLog(path) as log:
            events = log.events(rid)
        row["asked"] = len(env.clarification.questions) if env.clarification else 0
        return fill(row, env, events, round(time.monotonic() - started, 2))
    except Exception as exc:  # noqa: BLE001 - a harness fault is counted, not hidden
        row.update(status="harness_error", reason=f"{type(exc).__name__}: {exc}"[:600], wall_s=round(time.monotonic() - started, 2))
        return row


class Replies:
    """The replies the run's model gave when it was asked which entry is meant, from the log. Any other call is a fault."""

    served_model = "none (saved replies)"

    def __init__(self, replies: list[dict[str, Any]]) -> None:
        self.left = list(replies)

    def __call__(self, messages: list[dict[str, Any]], tools: list[dict[str, Any]]) -> Any:
        from types import SimpleNamespace

        if [t["function"]["name"] for t in tools] != ["choose_reading"] or not self.left:
            raise RuntimeError("a model call that the saved run did not make")
        r = self.left.pop(0)
        if r.get("error"):
            raise RuntimeError(r["error"])
        call = {"name": "choose_reading", "arguments": {k: r.get(k) or "" for k in ("reading", "quote", "reason")}}
        return SimpleNamespace(as_row=lambda: {"tool_calls": [call]}, usage=r.get("usage"))


class OnlyChoices:
    """The model, for the two questions of A5 only: a saved run is never carried on by it."""

    def __init__(self, model: Any) -> None:
        self.model, self.served_model = model, model.served_model

    def __call__(self, messages: list[dict[str, Any]], tools: list[dict[str, Any]]) -> Any:
        if [t["function"]["name"] for t in tools] != ["choose_reading"]:
            raise RuntimeError("a model call that the saved run did not make")
        return self.model(messages, tools)


def review_again(item: dict[str, Any], logs: Path, scratch: Path, catalogs: dict[str, Any], cl: dict[str, Any], *,
                 limit: int, keep: Path | None = None, words: str = "saved", judge: Any = None) -> dict[str, Any]:
    """A saved run taken back to its accepted finish and ended again with other settings, on a copy. At a
    limit of 1 the rules ask wherever they would show several lists. ``words`` says who may decide from descriptive
    words (A5): the ``saved`` replies as far as the run has any, ``nobody``, or the model (``ask``), which is then
    asked its two questions and nothing else."""
    from utils.agent.agent import ask
    from utils.agent.clarify import accept
    from utils.agent.handles import HandleStore
    from utils.agent.log import RunLog

    row: dict[str, Any] = {"case_id": item["id"], "id": item["id"], "part": item["part"], "asked": 0}
    path = Path(tempfile.mkdtemp(dir=scratch)) / "run.sqlite"
    try:
        whole = sqlite3.connect(f"file:{log_file(logs, item)}?mode=ro&immutable=1", uri=True)
        copy = sqlite3.connect(path)
        whole.backup(copy)
        whole.close()
        said = [(n, t, json.loads(p)) for n, t, p in copy.execute("SELECT seq, type, payload FROM events ORDER BY seq")]
        ok = [n for n, t, p in said if t == "validator" and p.get("ok")]
        marks = [p for n, t, p in said if t == "clarification"]
        if ok:                                      # back to the finish that was accepted
            copy.execute("DELETE FROM events WHERE seq > ?", (ok[-1],))
            copy.execute("DELETE FROM handles WHERE json_extract(origin, '$.tool') = 'reading'")
            copy.execute("UPDATE runs SET state = 'running'")
        copy.commit()
        copy.close()
        replies = [r for p in marks for j in ([p] if p.get("phase") == "reading" else p.get("judged") or []) for r in j.get("replies") or []]
        kw = {"clarify": True, "max_lists": limit, "model_decides": words == "ask" or (words == "saved" and bool(replies))}
        model = OnlyChoices(judge) if words == "ask" else Replies(replies)
        with RunLog(path) as log:
            rid = log.runs()[0]["id"]
            request = log.request(rid)
        env = ask(request, model, catalogs, cl, path, run_id=rid, **kw)
        if env.clarification is not None:
            handles = HandleStore(path, rid)
            try:
                answers, how = simulated_caller(item, env.clarification, handles)
            finally:
                handles.close()
            with RunLog(path) as log:
                accept(log, rid, answers)
            row.update(asked=len(env.clarification.questions), caller=how,
                       options=[[o.id or o.label for o in q.options] for q in env.clarification.questions])
            env = ask(request, Replies([]), catalogs, cl, path, run_id=rid, **kw)
        with RunLog(path) as log:
            row = fill(row, env, log.events(rid), 0.0)
        if keep is not None:
            shutil.copy(path, log_file(keep, item))
        return row
    except Exception as exc:  # noqa: BLE001 - counted, not hidden
        return {**row, "status": "harness_error", "reason": f"{type(exc).__name__}: {exc}"[:600], "wall_s": 0.0}
    finally:
        shutil.rmtree(path.parent, ignore_errors=True)


def cmd_asking(a: argparse.Namespace) -> int:
    import era2_step11 as s11
    from utils.agent.catalog import catalog_for
    from utils.config import load_env
    from utils.planner.cards import load_source_cards

    load_env()
    logs, keep = Path(a.from_logs), Path(a.keep) if a.keep else None
    if keep:
        keep.mkdir(parents=True)                    # never over the logs of another try
    items = [i for i in json.loads(Path(a.set).read_text()) if log_file(logs, i).exists()]
    catalogs = {k: catalog_for(v) for k, v in load_source_cards(REPO / "data").items()}
    cl = s11.clients(pool=a.workers)
    judge = None
    if a.words == "ask":
        from utils.agent.runner import RegistryModel
        from utils.llm import registry

        spec = registry.load().default
        judge = RegistryModel(spec, reasoning=spec.reasoning_default or "medium")   # checks the model's identity
    with tempfile.TemporaryDirectory(dir=a.scratch) as tmp, ThreadPoolExecutor(a.workers) as pool:
        rows = list(pool.map(lambda i: review_again(i, logs, Path(tmp), catalogs, cl, limit=a.limit, keep=keep, words=a.words, judge=judge), items))
    for c in cl.values():
        c.close()
    meta = {"name": Path(a.out).stem, "arm": Path(a.out).stem.split("_r")[0], "from_logs": str(logs), "limit": a.limit, "words": a.words,
            "commit": s11._commit(), "n": len(rows), "wall_s": 0.0, "workers": a.workers, "load_start": [0], "load_end": [0]}
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text(json.dumps({"meta": meta, "rows": rows}, indent=1, sort_keys=True) + "\n")
    print(f"{len(rows)} runs, asked {sum(bool(r['asked']) for r in rows)}", collections.Counter(r["status"] for r in rows).most_common())
    if a.same_as:
        keys = ("status", "ids", "sets", "asked", "caller", "options")
        was = {r["case_id"]: r for r in json.loads(Path(a.same_as).read_text())["rows"]}
        both = [r for r in rows if r["case_id"] in was]
        off = [(r["case_id"], k, was[r["case_id"]].get(k), r.get(k)) for r in both for k in keys if was[r["case_id"]].get(k) != r.get(k)]
        print(f"{len(both) - len({x[0] for x in off})} of {len(both)} runs equal to {a.same_as}")
        for x in off[:20]:
            print("  differs", *(str(y)[:160] for y in x))
    return 0


def items_of(questions: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The question set's entries in the form ``run`` and ``score`` read."""
    return [{"id": q["id"], "question": q["question"], "dataset": q["dataset"], "part": q["part"], "name": q["name"],
             "expect": q["expect"], "why": q.get("why"), "intended": q["intended"], "anchor_id": q["intended"],
             "readings": q["readings"], "expected": q["gold_ids"]} for q in questions]


def one_reading_items(path: Path) -> list[dict[str, Any]]:
    """U: Step 11's questions with one reading and an answer in the graph."""
    return [{"id": i["id"], "question": i["question"], "dataset": i["graphs"][0], "part": "U", "tier": i["part"], "name": i.get("anchor_id"),
             "expect": "answer", "intended": None, "anchor_id": i.get("anchor_id"), "readings": {}, "expected": i["expected"]}
            for i in json.loads(path.read_text()) if not i.get("exit_kind") and len(i["graphs"]) == 1]


def cmd_items(a: argparse.Namespace) -> int:
    out = [i for f in a.bank for i in items_of(json.loads(Path(f).read_text())["questions"])]
    out += [i for f in a.one_reading or [] for i in one_reading_items(Path(f))]
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text(json.dumps(out, indent=1, ensure_ascii=False) + "\n")
    print(len(out), dict(collections.Counter(i["part"] for i in out)))
    return 0


def cmd_run(a: argparse.Namespace) -> int:
    import os
    import time

    import era2_step11 as s11
    from utils.agent.catalog import catalog_for
    from utils.agent.runner import RegistryModel
    from utils.config import load_env
    from utils.llm import registry
    from utils.planner.cards import load_source_cards

    load_env()
    os.environ["ARIADNE_GROUND_LADDER"] = "1"
    spec = registry.load().default
    commit = s11._commit()
    if commit.endswith("+dirty") and not a.dirty:
        raise SystemExit("the code has uncommitted changes: a counted sitting runs on a commit (--dirty for a try)")
    catalogs = {k: catalog_for(v) for k, v in load_source_cards(REPO / "data").items()}
    cl = s11.clients(pool=max(4, a.workers))
    stores = {"attack": cl["attack"].execute_query("MATCH (n:AttackObject) RETURN count(n) AS n").records[0]["n"],
              "capec": cl["capec"].submit("g.V().count()").all().result(timeout=60)[0]}
    want = {"attack": 4369, "capec": 6374}
    if stores != want:
        raise SystemExit(f"the stores hold {stores}, not {want}")
    model = RegistryModel(spec, reasoning=spec.reasoning_default or "medium")       # checks the model's identity
    items = json.loads(Path(a.set).read_text())
    if a.parts:
        items = [i for i in items if i["part"] in a.parts.split(",")]
    name = f"{a.arm}_r{a.repeat}"
    logs, out = Path(a.logs) / name, Path(a.out) / f"{name}.json"
    if logs.exists() and any(logs.iterdir()):
        raise SystemExit(f"{logs} is not empty: a sitting never reuses a log directory")
    logs.mkdir(parents=True, exist_ok=True)
    out.parent.mkdir(parents=True, exist_ok=True)
    load0, started, t0 = os.getloadavg(), time.strftime("%Y-%m-%dT%H:%M:%S%z"), time.monotonic()
    with ThreadPoolExecutor(a.workers) as pool:
        rows = list(pool.map(lambda it: sit_one(it, a.arm, model, catalogs, cl, logs), items))
    for c in cl.values():
        c.close()
    budgets = {json.dumps(r.get("budget"), sort_keys=True) for r in rows if r["status"] != "harness_error"}
    if budgets - {json.dumps({"seconds": SECONDS, "steps": STEPS}, sort_keys=True)}:
        raise SystemExit(f"a run states another budget: {budgets}")
    meta = {"name": name, "arm": a.arm, "repeat": a.repeat, "commit": commit, "model": spec.name, "served_model": model.served_model,
            "stores": stores, "workers": a.workers, "set": str(a.set), "parts": a.parts, "n": len(rows), "started": started,
            "wall_s": round(time.monotonic() - t0, 1), "load_start": load0, "load_end": os.getloadavg(),
            "steps": STEPS, "seconds": SECONDS}
    out.write_text(json.dumps({"meta": meta, "rows": rows}, indent=1, sort_keys=True) + "\n")
    print(f"wrote {out}: {len(rows)} in {meta['wall_s']} s, asked {sum(bool(r['asked']) for r in rows)}",
          collections.Counter(r["status"] for r in rows).most_common(), "load", [round(x) for x in (load0[0], os.getloadavg()[0])])
    return 0


# --------------------------------------------------------------------------- #
# Scores
# --------------------------------------------------------------------------- #


def outcome_of(item: dict[str, Any], r: dict[str, Any]) -> dict[str, Any]:
    """One row against its gold: Step 11's scorer, and what Step 12 adds."""
    import itertools

    import era2_step11 as s11

    gold = {s11.norm(i) for i in item["expected"]}
    got, sets = set(r.get("ids") or []), [set(s) for s in r.get("sets") or []]
    answered = r["status"] == "answered"
    anchor = s11.norm(item.get("anchor_id") or item.get("intended") or "")
    whole = any(set().union(*c) == gold for n in range(1, min(len(sets), 6) + 1) for c in itertools.combinations(sets, n))
    exact = answered and bool(gold) and (got == gold or got - {anchor} == gold or whole)
    live = {k: {s11.norm(i) for i in v} for k, v in (item.get("readings") or {}).items() if v}
    union = set().union(*live.values()) if live else set()
    entries = {s11.norm(k) for k in item.get("readings") or {}}
    text = r.get("answer_text") or ""
    several = len({frozenset(v) for v in live.values()}) > 1
    # the cited sets beside the entries themselves, each entry's own among them, none left over, each entry named
    lists = [s for s in sets if not s <= entries]
    own = {k: [s for s in lists if s <= v] for k, v in live.items()}
    kept = (several and all(any(set().union(*c) == v for n in range(1, min(len(own[k]), 6) + 1) for c in itertools.combinations(own[k], n))
                            for k, v in live.items()) and all(any(s in o for o in own.values()) for s in lists)
            and all(k in text for k in live))
    every = [i for i in r.get("interpretations") or [] if i["by"] == "every"]
    if every:                                       # the envelope's own map from entry to sets must say the same
        by = dict(zip(r.get("set_handles") or [], sets))
        said = {k: set().union(*(by.get(h, set()) for h in hs)) for i in every for k, hs in i.get("lists", {}).items()}
        kept = kept and said == live
    apart = answered and kept
    # reported beside it, no gate: each entry's own list is there and rightly labelled, with another set it did not need
    extra = answered and not apart and several and bool(every) and all(
        any(by.get(h) == v for i in every for h in i.get("lists", {}).get(k, [])) for k, v in live.items())
    mixed = answered and several and not apart and union <= got and not got - union - entries
    decided = [i for i in r.get("interpretations") or [] if i["by"] in ("link", "model")]
    limit = next((k for k, t in (("calls", "step budget of"), ("time", "time budget of")) if not answered and t in (r.get("reason") or "")), None)
    one = exact and not (several and union <= got and got != gold)      # every entry's results are not the one meant
    # nothing in the question tells: the right answer is every list, unless the caller was asked and said which
    all_asked = item["part"] in ("S", "N") and not r.get("asked")
    if item["part"] == "P2":                        # every list is expected, and the one entry meant is not wrong
        fits = mixed or one
    else:
        fits = mixed if all_asked else one
    return {"id": item["id"], "part": item["part"], "name": item.get("name"), "status": r["status"], "asked": bool(r.get("asked")),
            "exact": one, "answered": answered, "apart": apart, "mixed": mixed, "extra": extra, "undecided": apart and bool(item.get("intended")),
            "wrong": answered and not apart and not fits, "several": bool(every),
            "decided": bool(decided), "decided_by": decided[0]["by"] if decided else None,
            "decided_right": (decided[0]["chosen"] == item.get("intended")) if decided and item.get("intended") else None,
            "not_offered": "typed" in (r.get("caller") or []), "limit": limit, "budget_exit": limit is not None,
            "broken": r["status"] in ("error", "harness_error"), "rule_error": bool(r.get("rule_errors")),
            "calls": r.get("model_calls") or 0, "wall_s": r.get("wall_s") or 0}


def cmd_score(a: argparse.Namespace) -> int:
    items = {i["id"]: i for i in json.loads(Path(a.set).read_text())}
    out: dict[str, Any] = {}
    for f in sorted(Path(a.runs).glob("*_r*.json")):
        d = json.loads(f.read_text())
        per = [outcome_of(items[r["case_id"]], r) for r in d["rows"]]
        parts = {}
        for part in sorted({p["part"] for p in per}):
            sub = [p for p in per if p["part"] == part]
            parts[part] = {"n": len(sub), **{k: sum(bool(p[k]) for p in sub) for k in (
                "asked", "exact", "apart", "mixed", "extra", "wrong", "answered", "undecided", "several", "decided", "decided_right",
                "not_offered", "budget_exit", "broken", "rule_error")}}
        out[d["meta"]["name"]] = {"meta": d["meta"], "parts": parts, "per_question": per}
        print(d["meta"]["name"], d["meta"]["wall_s"], "s")
        for part, c in parts.items():
            print(f"  {part:3}", " ".join(f"{k}={v}" for k, v in c.items() if v or k in ("exact", "apart", "wrong")))
    Path(a.out).write_text(json.dumps(out, indent=1, sort_keys=True) + "\n")
    return 0


# --------------------------------------------------------------------------- #
# The measurement: its queue, its gates (EXP-2026-12-023)
# --------------------------------------------------------------------------- #

#: One round after another, each starting with another arm, so that a change of load or server does not fall on one arm.
ROUNDS = ["A E", "E A", "A E", "E A", "A E"]


def cmd_queue(a: argparse.Namespace) -> int:
    """The sittings in order, one command a line; each takes and frees its own locks."""
    n: collections.Counter[str] = collections.Counter()
    for arm in " ".join(ROUNDS).split():
        n[arm] += 1
        print("flock -s ~/.cache/ariadne-locks/stores.lock python3 ~/.cache/ariadne-locks/model_slots.py --chat step12 -- "
              f".venv/bin/python scripts/era2_step12.py run --set {a.set} --arm {arm} --repeat {n[arm]} --workers {{workers}} "
              f"--out {a.out} --logs {a.logs}")
    return 0


def _rate(runs: list[dict[str, Any]], parts: str, key: str, of: str | None = None) -> dict[str, Any]:
    """Mean over runs of a share, with a 95% interval from resampling names (several questions share one)."""
    import random

    def share(per: list[list[dict[str, Any]]]) -> float | None:
        each = [(sum(bool(p[key]) for p in q), len(q)) for q in per if q]
        return sum(x / n for x, n in each) / len(each) if each else None
    per = [[p for p in r["per_question"] if p["part"] in parts.split("+") and (of is None or p[of])] for r in runs]
    names = sorted({str(p["name"]) for q in per for p in q})
    by = [collections.defaultdict(list) for _ in per]
    for b, q in zip(by, per):
        for p in q:
            b[str(p["name"])].append(p)
    rng, draws = random.Random(20261226), []
    for _ in range(2000 if names else 0):
        pick = [rng.choice(names) for _ in names]
        x = share([[p for n in pick for p in b.get(n, ())] for b in by])
        if x is not None:
            draws.append(x)
    draws.sort()
    mean = share(per)
    return {"mean": None if mean is None else round(mean, 4), "runs": [sum(bool(p[key]) for p in q) for q in per],
            "n": [len(q) for q in per], "ci95": [round(draws[int(len(draws) * x)], 4) for x in (0.025, 0.975)] if draws else None}


def cmd_gates(a: argparse.Namespace) -> int:
    scores = json.loads(Path(a.scores).read_text())
    arms = {arm: [v for k, v in sorted(scores.items()) if v["meta"]["arm"] == arm] for arm in (*ARMS, "asking", "words")}
    commits = {v["meta"]["commit"] for v in scores.values()}
    r = {f"{arm} {parts} {key}" + (f" of {of}" if of else ""): _rate(runs, parts, key, of) for arm, runs in arms.items() if runs
         for parts, key, of in [
             *[(p, k, None) for p in ("S", "N", "S+N", "H", "U", "P1", "P2", "P1+P2", "L") for k in
               ("exact", "apart", "mixed", "extra", "wrong", "undecided", "several", "asked", "decided")],
             ("P1", "decided_right", "decided"), ("P2", "decided_right", "decided"), ("S", "not_offered", None)]}

    def m(name: str) -> float:
        x = r[name]["mean"]
        return float("nan") if x is None else x
    gates = {
        "E1 lists apart and whole, S and N": (m("E S+N apart"), ">=", 0.90),
        "E2 the same, E minus A": (round(m("E S+N apart") - m("A S+N apart"), 4), ">=", 0.50),
        "E3 wrong on S and N": (m("E S+N wrong"), "<=", 0.05),
        "E4 several lists on U": (m("E U several"), "<=", 0.05), "E4 several lists on H": (m("E H several"), "<=", 0.05),
        "G4 exact on U, E minus A": (round(m("E U exact") - m("A U exact"), 4), ">=", -0.02),
        "G6 runs that asked": (sum(p["asked"] for x in arms["A"] + arms["E"] for p in x["per_question"]), "<=", 0),
        "G7 own choices right, P1": (m("E P1 decided_right of decided"), ">=", 0.95),
        "G8 own choices on S and N": (m("E S+N decided"), "<=", 0.05),
        "G9 own choices on P1": (m("E P1 decided"), ">=", 0.60)}
    table = {k: {"value": v, "bar": f"{op} {bar}", "pass": v <= bar if op == "<=" else v >= bar} for k, (v, op, bar) in gates.items()}
    split = {}
    for by in ("link", "model"):
        got = [p for x in arms["E"] for p in x["per_question"] if p["part"] in ("P1", "P2") and p["decided_by"] == by]
        split[by] = {"choices": len(got), "right": sum(bool(p["decided_right"]) for p in got)}
    timing = {}
    for arm, runs in arms.items():
        if arm not in ARMS:                         # worked out afterwards: it has no time of its own
            continue
        per = [p for x in runs for p in x["per_question"]]
        if per:
            w, c = sorted(p["wall_s"] for p in per), sorted(p["calls"] for p in per)
            timing[arm] = {"questions": len(per), "s_median": w[len(w) // 2], "s_p95": w[int(len(w) * .95)], "s_max": w[-1],
                           "calls_median": c[len(c) // 2], "calls_p95": c[int(len(c) * .95)], "calls_max": c[-1],
                           "ended_on_calls": sum("calls" == p["limit"] for p in per), "ended_on_time": sum("time" == p["limit"] for p in per),
                           "no_model": sum(p["broken"] for p in per), "status": dict(collections.Counter(p["status"] for p in per)),
                           "at_once": sorted({x["meta"]["workers"] for x in runs}),
                           "load": [[round(x["meta"]["load_start"][0]), round(x["meta"]["load_end"][0])] for x in runs]}
    out = {"commits": sorted(commits), "gates": table, "own_choices_by": split, "rates": r,
           "timing": timing}
    Path(a.out).write_text(json.dumps(out, indent=1, sort_keys=True) + "\n")
    print("commits", sorted(commits))
    for k, v in table.items():
        print(f"{'pass' if v['pass'] else 'FAIL'}  {k:36} {v['value']} (bar {v['bar']})")
    print(split)
    for arm, t in timing.items():
        print(arm, t)
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("replay")
    r.add_argument("--logs", nargs="+", required=True)
    r.add_argument("--split", choices=("tuning", "heldout"), required=True)
    r.add_argument("--out", required=True)
    r.add_argument("--workers", type=int, default=12)
    i = sub.add_parser("items")
    i.add_argument("--bank", nargs="+", required=True)
    i.add_argument("--one-reading", nargs="*", help="Step 11 question sets, for part U")
    i.add_argument("--out", required=True)
    u = sub.add_parser("run")
    u.add_argument("--set", required=True)
    u.add_argument("--arm", choices=sorted(ARMS), required=True)
    u.add_argument("--repeat", type=int, required=True)
    u.add_argument("--workers", type=int, required=True)
    u.add_argument("--parts", default=None, help="only these parts, comma separated")
    u.add_argument("--out", required=True)
    u.add_argument("--logs", required=True)
    u.add_argument("--dirty", action="store_true", help="a try on uncommitted code; never a counted sitting")
    c = sub.add_parser("score")
    c.add_argument("--runs", required=True)
    c.add_argument("--set", required=True)
    c.add_argument("--out", required=True)
    k = sub.add_parser("asking")
    k.add_argument("--from-logs", required=True, help="the log folder of one sitting")
    k.add_argument("--set", required=True)
    k.add_argument("--out", required=True)
    k.add_argument("--limit", type=int, default=1, help="lists shown together, at most; 1: ask instead")
    k.add_argument("--words", choices=("saved", "nobody", "ask"), default="saved", help="who decides from descriptive words")
    k.add_argument("--same-as", help="a sitting's rows to compare with, question by question")
    k.add_argument("--keep", help="a new folder for the logs of the runs as they ended here")
    k.add_argument("--scratch", default=None)
    k.add_argument("--workers", type=int, default=12)
    q = sub.add_parser("queue")
    for x in ("--set", "--out", "--logs"):
        q.add_argument(x, required=True)
    g = sub.add_parser("gates")
    for x in ("--scores", "--out"):
        g.add_argument(x, required=True)
    a = ap.parse_args(argv)
    return {"asking": cmd_asking, "queue": cmd_queue, "gates": cmd_gates, "replay": cmd_replay, "items": cmd_items, "run": cmd_run, "score": cmd_score}[a.cmd](a)


if __name__ == "__main__":
    raise SystemExit(main())
