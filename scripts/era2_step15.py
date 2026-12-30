#!/usr/bin/env python3
"""Era 2 Step 15: ask the study's questions in five ways, with one language model, and score them.

    # the model commands run under the slot helper, which sets the number of workers
    python3 ~/.cache/ariadne-locks/model_slots.py --chat <chat> --max 32 -- .venv/bin/python scripts/era2_step15.py run \\
        --questions <bank.json> [<bank.json> ...] --graphs <graphs.yaml> --out logs/step15/<name> --repeats 3 --seed 15 [--v11 on]
    .venv/bin/python scripts/era2_step15.py run ... --again-lost    # one more try of the runs that lost the model
    .venv/bin/python scripts/era2_step15.py score --questions ... --graphs ... --out logs/step15/<name>
    .venv/bin/python scripts/era2_step15.py fill --graphs <graphs.yaml>     # load attack and capec into own, empty stores
    .venv/bin/python scripts/era2_step15.py card --graphs <graphs.yaml>     # card and store check of registered graphs
    .venv/bin/python scripts/era2_step15.py export ... --to <for the reader> --key <not for the reader>
    .venv/bin/python scripts/era2_step15.py import --read-file <read> --key <key> --to <verdicts>    # then: score ... --read <verdicts>
    .venv/bin/python scripts/era2_step15.py report ... --purpose proof|study
    .venv/bin/python scripts/era2_step15.py cross --graphs <cross.yaml>     # Phase G: the merged graph, its stores and the checks
    .venv/bin/python scripts/era2_step15.py tryset --without <used.json> --new <dataset> <folder> --out <file>

``graphs.yaml`` says for each ``dataset`` of the questions where its two stores are. A graph Ariadne ships with keeps its own card,
look-up and identifiers:  ``capec: {neo4j: bolt://localhost:5572, gremlin: ws://localhost:6572/gremlin}``. The live stores hold one
of these graphs each, so ``fill`` loads both databases of an own, empty pair and compares every item with the canonical files.
A graph brought in by ``scripts/new_graph.py`` is named by its registration:  ``x: {registration: <file>, data: data-new-graphs}``.

Phase G (``run``, ``score``, ``export`` and ``report`` with ``--cross``) asks Ariadne questions that need ATT&CK and CAPEC together, in the
three layouts of ``utils/study/layouts.py``. Its ``graphs.yaml`` names ``attack: {neo4j}``, ``capec: {neo4j, gremlin}`` and
``attack-capec: {neo4j, data: <folder for the merged files>}``.

The ways, the rule for reading a result, and which answer checks each way has: ``docs/era-2-expansion/step-15-ways.md``.
A run directory belongs to one commit, one set of questions and one group of settings; starting it again goes on where it
stopped, and anything else is refused. The known answers and ``means`` never leave this file's question reader.
"""

from __future__ import annotations

import argparse
import contextlib
import functools
import hashlib
import json
import os
import random
import re
import subprocess
import sys
import threading
import time
from collections import Counter
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path
from types import SimpleNamespace
from typing import Any

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))

MODEL = "qwen40-35b"
SWITCHES = ("ARIADNE_AGENT_V9", "ARIADNE_AGENT_V11", "ARIADNE_AGENT_CLARIFY", "ARIADNE_GROUND_LADDER", "ARIADNE_UNTRUSTED_WRAP")


@dataclass(frozen=True)
class Job:
    """One run to make. It holds the question's words and nothing else about the question."""

    way: str
    repeat: int
    id: str
    dataset: str
    question: str

    @property
    def key(self) -> tuple[str, int, str]:
        return self.way, self.repeat, self.id


# --------------------------------------------------------------------------- #
# Questions, graphs, order
# --------------------------------------------------------------------------- #


CROSS = "cross"


def read_questions(paths: list[str], *, cross: bool = False, links_field: str = "links") -> list[dict[str, Any]]:
    """The questions of the files. ``cross``: they need ATT&CK and CAPEC together (Phase G); ``links_field`` is the field with
    the number of links of the starting entry."""
    out: list[dict[str, Any]] = []
    for p in paths:
        raw = json.loads(Path(p).read_text(encoding="utf-8"))
        out += raw["questions"] if isinstance(raw, dict) else raw
    if len({q["id"] for q in out}) != len(out):
        raise SystemExit("two questions have the same id")
    if cross:
        for q in out:
            n = q.get(links_field)
            if isinstance(n, bool) or not isinstance(n, int):
                whole = sorted(k for k, v in q.items() if isinstance(v, int) and not isinstance(v, bool))
                raise SystemExit(f"{q['id']}: {links_field!r} holds no number of links; fields with a whole number: {whole}. See --links-field")
            q |= {"dataset": CROSS, "links": n}
    return out


def plan(questions: list[dict[str, Any]], ways: list[str], repeats: int, seed: int) -> list[Job]:
    """The runs in order. The ways take turns on each question and a different one starts each time, so a slow or a
    busy hour of the server meets every way alike."""
    jobs = []
    for r in range(1, repeats + 1):
        qs = list(questions)
        random.Random(f"{seed}/{r}").shuffle(qs)
        for n, q in enumerate(qs):
            turn = (n + r - 1) % len(ways)
            jobs += [Job(w, r, q["id"], q["dataset"], q["question"]) for w in ways[turn:] + ways[:turn]]
    return jobs


class Graph:
    """One dataset with its card for each database and its open stores."""

    def __init__(self, dataset: str, entry: dict[str, Any]) -> None:
        from utils.graph_loader.protocol.registration import load
        from utils.graph_loader.protocol.steps import LiveStores, Run

        if "registration" in entry:
            self.reg, self.data, self.id_props = load(entry["registration"]), Path(entry["data"]), ("id",)
            self.stores = LiveStores(self.reg, self.data)
            run = Run(self.reg, self.data, self.stores)
            self.catalogs = {b: run.catalog(b) for b in BACKENDS}
        else:
            self.reg, self.data, self.id_props = _shipped(dataset, entry), None, None
            self.stores = LiveStores(self.reg, REPO / "data")
            self.catalogs = {b: _shipped_catalog(dataset, b) for b in BACKENDS}
        self.name = self.reg.name

    def counts(self) -> dict[str, int]:
        return {b: self.stores.count(b) for b in BACKENDS}

    @staticmethod
    def same(n: dict[str, int]) -> bool:
        return n["neo4j"] == n["gremlin"] and bool(n["neo4j"])

    def backend(self, b: str) -> Any:
        from utils.agent.tools import backend_for

        kw = {"id_props": self.id_props} if self.id_props else {}
        return backend_for(self.catalogs[b], self.stores._client(b), **kw)


BACKENDS = ("neo4j", "gremlin")


def _shipped(dataset: str, entry: dict[str, Any]) -> Any:
    from utils.graph_loader.protocol.registration import Registration

    return Registration(dataset, "seen", "canonical", f"data/graphs/{dataset}/canonical", entry.get("neo4j", ""), entry.get("gremlin", ""),
                        "see NOTICE", False)


def _shipped_catalog(dataset: str, backend: str) -> Any:
    from utils.agent.catalog import catalog_for
    from utils.planner.cards import SourceCardView

    card = json.loads((REPO / "data" / "source_cards" / f"{dataset}.json").read_text())
    return catalog_for(SourceCardView.from_card_dict({**card, "runtime_backend": backend}))


def open_cross(entry: dict[str, dict[str, Any]]) -> Any:
    """Phase G's three layouts over the stores that ``graphs.yaml`` names."""
    from utils.graph_loader.protocol.steps import LiveStores
    from utils.study.layouts import MERGED, SOURCES, Cross

    one = {MERGED: SimpleNamespace(stores=LiveStores(_shipped(MERGED, entry[MERGED]), REPO / "data"))}
    return Cross({d: Graph(d, entry[d]) for d in SOURCES} | one, Path(entry[MERGED]["data"]))


def entries_of(dataset: str, graphs: dict[str, dict[str, Any]], shown: bool = False) -> Any:
    """What the scorer (or, ``shown``, the reader's file) recognises entries of a dataset with."""
    from utils.study.layouts import MERGED, SAME, as_one_entry, read_jsonl
    from utils.study.reading import Shown
    from utils.study.score import Entries

    path = nodes_file(*((MERGED, graphs[MERGED]) if dataset == CROSS else (dataset, graphs[dataset])))
    links = read_jsonl(path.with_name("relationships.jsonl")) if shown or dataset == CROSS else []
    out = Shown.read(path, {x["type"] for x in links}) if shown else Entries.read(path)
    if dataset == CROSS:
        as_one_entry(out.entries if shown else out, [(x["source_id"], x["target_id"]) for x in links if x["type"] == SAME])
    return out


def nodes_file(dataset: str, entry: dict[str, Any]) -> Path:
    """The canonical entries of a dataset: what the scorer recognises names and identifiers with."""
    from utils.study.layouts import MERGED

    if dataset == MERGED:
        return Path(entry["data"]) / "graphs" / MERGED / "canonical" / "nodes.jsonl"
    if "registration" not in entry:
        return REPO / "data" / "graphs" / dataset / "canonical" / "nodes.jsonl"
    from utils.graph_loader.protocol.registration import load

    return Path(entry["data"]) / "graphs" / load(entry["registration"]).name / "canonical" / "nodes.jsonl"


def read_graphs(path: str) -> dict[str, dict[str, Any]]:
    import yaml

    raw = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    return {k: {"data": "data-new-graphs", **v} for k, v in raw.items()}


@contextlib.contextmanager
def names_of(graphs: dict[str, Graph]) -> Iterator[None]:
    """The name look-up finds every graph of the run while it lasts."""
    from utils.graph_loader.protocol.steps import name_lookup

    with contextlib.ExitStack() as stack:
        for g in graphs.values():
            if g.data is not None:                          # a shipped graph is always found
                stack.enter_context(name_lookup(g.data, g.name))
        yield


# --------------------------------------------------------------------------- #
# One run
# --------------------------------------------------------------------------- #


class Beside:
    """The run's model as the answer checks ask it (V5, V11), with what those calls cost."""

    def __init__(self, model: Any) -> None:
        from utils.agent.validator import WAY_SYSTEM

        self.model, self.v11_text = model, WAY_SYSTEM
        self.seen: list[tuple[bool, int, bool]] = []        # (for V11, tokens, lost)

    def __call__(self, messages: list[dict[str, Any]], tools: list[dict[str, Any]]) -> Any:
        v11 = bool(messages) and messages[0].get("content") == self.v11_text
        try:
            reply = self.model(messages, tools)
        except Exception:
            self.seen.append((v11, 0, True))
            raise
        self.seen.append((v11, _tokens(reply.usage), reply.status != "ok"))
        return reply

    def cost(self, v11: bool) -> tuple[int, int, int]:
        mine = [x for x in list(self.seen) if x[0] == v11]
        return len(mine), sum(t for _, t, _ in mine), sum(lost for *_, lost in mine)


def _tokens(usage: dict[str, Any] | None) -> int:
    u = usage or {}
    return int(u.get("prompt_tokens") or 0) + int(u.get("completion_tokens") or 0)


def answer_of(text: str, handles_cited: list[str], values: list[dict[str, Any]], handles: Any, tables: Any) -> dict[str, Any]:
    """An answer as it is scored: the model's sentence, every cited result in full, and the stated values."""
    from utils.study.ways import QUERY_TOOL

    held = set(handles.handles())
    out = []
    for h in handles_cited:
        if h not in held:
            continue
        r = handles.get(h)
        t = tables.get(h) if tables is not None and r.origin.get("tool") == QUERY_TOOL else None
        out.append({"handle": h, "origin": str(r.origin.get("tool") or r.origin.get("op") or ""), "kind": r.kind,
                    "complete": r.complete, "ids": list(r.ids) if t is None else [],
                    "table": None if t is None else {"columns": t.columns, "rows": t.rows, "capped": t.capped}})
    return {"text": text, "results": out, "values": values}


def _said(events: list[Any]) -> str:
    """The sentence of the last finish, without the list the loop writes under it."""
    for e in reversed(events):
        for c in (e.payload.get("tool_calls") or []) if e.type == "model_call" else []:
            if c["name"] == "finish" and isinstance(c.get("arguments"), dict):
                return str(c["arguments"].get("answer") or "").strip()
    return ""


def before_v11(events: list[Any], handles: Any, tables: Any) -> dict[str, Any] | None:
    """The row's fields as they would be without V11: the first finish it refused, which every other check had accepted."""
    from utils.agent.loop import cited

    stop = next((e for e in events if e.type == "validator" and e.payload["rule"] == "V11" and not e.payload["ok"]), None)
    if stop is None:
        return None
    upto = [e for e in events if e.seq < stop.seq]
    args = next(c["arguments"] for e in upto if e.type == "model_call" for c in e.payload.get("tool_calls") or []
                if c["id"] == stop.payload["call_id"])
    hs = cited(args)
    calls = [e.payload for e in upto if e.type == "model_call"]
    whole = all(handles.get(h).complete for h in hs)
    return {"status": "answered" if whole else "partial", "accepted_exit": True, "reason": None, "steps": len(calls),
            "tokens": sum(_tokens(c.get("usage")) for c in calls),
            "answer": answer_of(str(args.get("answer") or "").strip(), hs,
                                [v for v in args.get("values") or [] if isinstance(v, dict) and "value" in v and "property" in v],
                                handles, tables)}


def without_answer(events: list[Any]) -> bool:
    """Did the run end by saying itself that it has no full answer (rule X12)? What it wrote then stays in its log."""
    return any(e.type == "unchecked_text" for e in events)


def queries_of(events: list[Any], handles: Any) -> list[dict[str, Any]]:
    """Every call of a tool, with the query it ran and what came of it. A finish that X12 kept from the caller is left out."""
    if without_answer(events):
        last = [e for e in events if e.type == "tool_call" and e.payload["name"] == "finish"][-1:]
        final = next((e.seq for e in reversed(events) if e.type == "model_call"), 0)
        events = [e for e in events if e not in last or e.seq < final]
    results = {e.payload["id"]: e.payload for e in events if e.type == "tool_result"}
    made = {r.origin.get("call"): r for r in (handles.get(h) for h in handles.handles())}
    out = []
    for e in events:
        if e.type != "tool_call":
            continue
        res = results.get(e.payload["id"]) or {}
        c = res.get("content") if isinstance(res.get("content"), dict) else {}
        r = made.get(e.payload["id"])
        out.append({"tool": e.payload["name"], "arguments": e.payload["arguments"], "ok": c.get("ok"), "code": c.get("code"),
                    "detail": c.get("detail"), "warnings": c.get("warnings"), "total": c.get("total"), "handle": c.get("handle"),
                    "query": r.query if r is not None else None, "seconds": res.get("seconds")})
    return out


def run_one(job: Job, graph: Any, model: Any, log_file: Path, *, steps: int, seconds: float, store: Any = None) -> dict[str, Any]:
    """One question in one way. A fault is a row, never an exception."""
    from utils.agent import loop as L
    from utils.agent.contracts import AgentRequest, Budget
    from utils.agent.handles import HandleStore
    from utils.agent.log import RunLog
    from utils.agent.validator import way_judged
    from utils.study.ways import WAYS, open_way

    row: dict[str, Any] = {"way": job.way, "repeat": job.repeat, "id": job.id, "dataset": job.dataset}
    started = time.monotonic()
    try:
        beside, layouts = Beside(model), hasattr(graph, "asked")            # two graphs: a layout; one graph: a way of answering
        if not layouts:
            b = WAYS[job.way]
            cat, backend = graph.catalogs[b], graph.backend(b)
        log_file.parent.mkdir(parents=True, exist_ok=True)
        for p in (log_file, *(log_file.with_name(log_file.name + x) for x in ("-wal", "-shm"))):
            p.unlink(missing_ok=True)                       # an unfinished try of this very run
        with RunLog(log_file) as log:
            rid = L.start(log, AgentRequest(question=job.question, graph=graph.asked(job.way) if layouts else cat.name, budget=Budget(steps=steps, seconds=seconds)))
            if layouts:
                session, tables, close = graph.open(job.way, log_file, rid, judge=beside, question=job.question)
                handles = session.handles
            else:
                handles = HandleStore(log_file, rid)
                close = handles.close
            try:
                if not layouts:
                    session, tables = open_way(job.way, cat, backend, handles, judge=beside, question=job.question, store=store)
                env = L.drive(log, rid, model, session)
                wall, events = time.monotonic() - started, log.events(rid)
                calls = [e.payload for e in events if e.type == "model_call"]
                checks = [e.payload for e in events if e.type == "validator"]
                ways = [j for v in checks if (j := way_judged(v.get("detail") or ""))]
                (n5, t5, lost5), (n11, t11, lost11) = beside.cost(False), beside.cost(True)
                last = checks[-1] if checks else {}
                row |= {
                    "status": env.status, "reason": env.reason,
                    # an exit the run chose and the checks accepted, not a spent budget
                    "accepted_exit": env.status == "not_expressible" or (bool(last.get("ok")) and not env.alternatives and not without_answer(events)),
                    "said_no_full_answer": without_answer(events),
                    "answer": answer_of(_said(events), [s.handle for s in env.answer.sets], [v.model_dump() for v in env.answer.values],
                                        handles, tables) if env.answer else None,
                    "related": [s.model_dump() for s in env.related], "steps": len(calls), "check_calls": n5,
                    "tokens": sum(_tokens(c.get("usage")) for c in calls) + t5,
                    "completion_tokens": sum(int((c.get("usage") or {}).get("completion_tokens") or 0) for c in calls),
                    "seconds": round(wall - sum(j["seconds"] for j in ways), 2),
                    "model_seconds": round(sum(c.get("seconds") or 0 for c in calls), 2),
                    "tool_seconds": round(sum(e.payload.get("seconds") or 0 for e in events if e.type == "tool_result"), 3),
                    "lost_calls": sum(c.get("status") != "ok" for c in calls) + lost5
                    + sum(e.type == "error" and e.payload.get("where") == "model_call" for e in events),
                    "v11": {"calls": n11, "tokens": t11, "lost": lost11, "asked": ways} if n11 else None,
                    "without_v11": before_v11(events, handles, tables), "queries": queries_of(events, handles),
                    "checks": [{k: v.get(k) for k in ("ok", "rule", "detail", "status")} for v in checks],
                    "errors": [e.payload.get("detail") for e in events if e.type == "error"],
                    "wrap_up": any(c.get("wrap_up") for c in calls), "served_model": env.trace.served_model or model.served_model,
                    "prompt_sha256": session.prompt_hash, "question_sent": log.request(rid).question}
            finally:
                close()
    except Exception as exc:  # noqa: BLE001 - counted, not hidden
        row |= {"status": "harness_error", "reason": f"{type(exc).__name__}: {exc}"[:600], "answer": None, "lost_calls": 0,
                "seconds": round(time.monotonic() - started, 2)}
    return row


# --------------------------------------------------------------------------- #
# The whole run
# --------------------------------------------------------------------------- #


def _git(*args: str) -> str:
    return subprocess.run(["git", *args], cwd=REPO, capture_output=True, text=True, check=True).stdout.strip()


def clean_commit() -> str:
    """The commit of the tree. A tree with any change is refused: a result has to name the code that made it."""
    if changed := _git("status", "--porcelain"):
        raise SystemExit(f"the tree is changed, so no run starts:\n{changed[:600]}")
    return _git("rev-parse", "HEAD")


@functools.cache
def _head() -> str:
    return _git("rev-parse", "HEAD")


def in_force() -> dict[str, Any]:
    """The switches as the code reads them now, beside what the environment says, and the code itself."""
    from utils.agent.loop import FINAL_CALLS
    from utils.agent.readings import clarify_on
    from utils.agent.untrusted import wrap_on
    from utils.specialists.resolve.ladder import loop_ladder_on

    return {"commit": _head(), "final_calls": FINAL_CALLS, "environment": {k: os.environ.get(k) for k in SWITCHES}, "shared_name_rules": clarify_on(),
            "look_up_ladder": loop_ladder_on(), "untrusted_wrap": wrap_on(),
            "v9": os.environ.get("ARIADNE_AGENT_V9", "on") != "off", "v11": os.environ.get("ARIADNE_AGENT_V11", "off") == "on"}


def prompts(graphs: dict[str, Any], ways: list[str], out: Path) -> dict[str, Any]:
    """Every way's prompt and tool list on every graph, written out: they are part of the record. It also opens every look-up once."""
    from utils.agent import loop as L
    from utils.agent.handles import HandleStore
    from utils.study.ways import WAYS, open_way

    got: dict[str, Any] = {}
    out.mkdir(parents=True, exist_ok=True)
    for name, g in graphs.items():
        for w in ways:
            log_file, rid = out / ".none.sqlite", f"{name}-{w}"
            if hasattr(g, "asked"):
                s, _, close = g.open(w, log_file, rid, judge=None, question="(none)")
            else:
                handles = HandleStore(log_file, rid)
                s, _ = open_way(w, g.catalogs[WAYS[w]], g.backend(WAYS[w]), handles, judge=None, question="(none)")
                close = handles.close
            try:
                # builds the name index now, not in some way's first run
                for more in [{"graph": d} for d in g.asked(w)] if hasattr(g, "asked") and isinstance(g.asked(w), list) else [{}]:
                    s.box.tools["resolve_entity"].fn(text="warm up", **more)
            finally:
                close()
            specs = L.specs_for(s.box, False, finish_spec=s.finish_spec)
            (out / f"{name}.{w}.txt").write_text(str(s.system) + "\n----- tools -----\n" + json.dumps(specs, indent=1) + "\n")
            got[f"{name}.{w}"] = {"prompt_sha256": s.prompt_hash, "tools": [x["function"]["name"] for x in specs]}
    for p in out.glob(".none.sqlite*"):
        p.unlink()
    return got


def read_rows(path: Path) -> list[dict[str, Any]]:
    """The rows written so far. A last line that a crash cut in two is left out, and its run is made again."""
    out = []
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            with contextlib.suppress(json.JSONDecodeError):
                out.append(json.loads(line))
    return out


def lost(row: dict[str, Any]) -> bool:
    return row["status"] in ("error", "harness_error") or bool(row.get("lost_calls"))


def last_tries(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """One row for each run: the last try."""
    return list({(r["way"], r["repeat"], r["id"]): r for r in rows}.values())


def execute(jobs: list[Job], graphs: dict[str, Any], model: Any, out: Path, *, workers: int, steps: int, seconds: float, commit: str,
            again_lost: bool = False, stores: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    """Make the runs that are not in ``rows.jsonl`` yet, each written as soon as it ends."""
    path = out / "rows.jsonl"
    rows = read_rows(path)
    if path.exists() and not path.read_bytes().endswith(b"\n") and path.stat().st_size:
        path.write_text("".join(json.dumps(r, ensure_ascii=False, default=str) + "\n" for r in rows), encoding="utf-8")
    tries = Counter((r["way"], r["repeat"], r["id"]) for r in rows)
    due = {(r["way"], r["repeat"], r["id"]) for r in last_tries(rows) if lost(r)} if again_lost else set()
    # a lost run gets one more try, never a third
    todo = [j for j in jobs if not tries[j.key] or (j.key in due and tries[j.key] == 1)]
    lock = threading.Lock()

    def go(j: Job) -> None:
        n = tries[j.key] + 1
        name = re.sub(r"[^A-Za-z0-9]+", "_", j.id)
        row = run_one(j, graphs[j.dataset], model, out / "logs" / j.way / f"{name}.r{j.repeat}.t{n}.sqlite", steps=steps,
                      seconds=seconds, store=(stores or {}).get(j.way))
        row |= {"try": n, "commit": commit, "at": round(time.time(), 1), "settings": {**in_force(), "steps": steps, "seconds": seconds}}
        with lock, path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(row, ensure_ascii=False, default=str) + "\n")

    with ThreadPoolExecutor(workers) as pool:
        for f in [pool.submit(go, j) for j in todo]:
            f.result()
    return read_rows(path)


def check_meta(out: Path, meta: dict[str, Any]) -> None:
    """A run directory goes on only as it began."""
    path = out / "meta.json"
    if path.exists():
        held = json.loads(path.read_text())
        if differ := sorted(k for k in meta if held.get(k) != meta[k]):
            raise SystemExit(f"{out} was begun with other settings ({', '.join(differ)}): use a new directory")
    else:
        out.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(meta, indent=1, sort_keys=True) + "\n")


def cmd_run(a: argparse.Namespace) -> int:
    from scripts.new_graph import Slots
    from utils.agent.runner import RegistryModel
    from utils.config import load_env
    from utils.llm import registry
    from utils.study.layouts import CROSS_WAYS, FOUR
    from utils.study.score import question
    from utils.study.tables import ROW_CAP, TIMEOUT_S
    from utils.study.ways import WAYS

    load_env()
    commit = clean_commit()
    if not (slots := int(os.environ.get("ARIADNE_MODEL_SLOTS") or 0)):
        raise SystemExit("run this under model_slots.py, which sets how many requests may run")
    os.environ["ARIADNE_AGENT_V11"] = a.v11
    a.ways = a.ways or list(FOUR if a.cross else WAYS)
    if set(a.ways) - set(CROSS_WAYS if a.cross else WAYS):
        raise SystemExit("the ways over two graphs belong to --cross, and the ways of answering to a run without it")
    questions = read_questions(a.questions, cross=a.cross, links_field=a.links_field)
    for q in questions:
        question(q)                                         # a file the scorer cannot read is found now, not after the run
    spec = registry.load()[MODEL]
    model = RegistryModel(spec, reasoning=spec.reasoning_default)      # checks who is serving, first
    identity = registry.check_identity(spec)
    entry = read_graphs(a.graphs)
    graphs = {CROSS: open_cross(entry)} if a.cross else {d: Graph(d, entry[d]) for d in sorted({q["dataset"] for q in questions})}
    out = Path(a.out)
    try:
        with names_of(graphs):
            counts = {d: g.counts() for d, g in graphs.items()}
            if bad := [d for d, c in counts.items() if not graphs[d].same(c)]:
                raise SystemExit(f"the stores of {bad} do not hold the same number of entries: {counts}")
            meta = {"commit": commit, "questions": {p: hashlib.sha256(Path(p).read_bytes()).hexdigest() for p in a.questions},
                    "ways": a.ways, "repeats": a.repeats, "seed": a.seed, "budget": {"steps": a.steps, "seconds": a.seconds},
                    "model": {"name": spec.name, "alias": spec.alias, "served": model.served_model, "thinking": spec.reasoning_default,
                              "max_tokens": spec.max_tokens},
                    "in_force": in_force(), "graphs": {d: {"shown_as": g.name, "entries": counts[d]} for d, g in graphs.items()},
                    "query": {"row_cap": ROW_CAP, "timeout_s": TIMEOUT_S}, "prompts": prompts(graphs, a.ways, out / "prompts")}
            check_meta(out, json.loads(json.dumps(meta)))
            # V11 asks two things at a time beside the runs: leave room, and never ask more than was granted
            workers = max(1, slots * 3 // 4) if a.v11 == "on" else slots
            jobs = plan(questions, a.ways, a.repeats, a.seed)
            t0 = time.monotonic()
            rows = execute(jobs, graphs, Slots(model, slots), out, workers=workers, steps=a.steps, seconds=a.seconds, commit=commit,
                           again_lost=a.again_lost)
            after = registry.check_identity(spec)
            with (out / "sittings.jsonl").open("a") as fh:
                fh.write(json.dumps({"slots": slots, "workers": workers, "seconds": round(time.monotonic() - t0, 1), "again_lost": a.again_lost,
                                     "identity_before": identity.as_dict(), "identity_after": after.as_dict()}) + "\n")
            if after.verified is not True:
                raise SystemExit(f"another model answers now: {after.reason}. These rows cannot be used")
    finally:
        for g in graphs.values():
            g.stores.close()
    done = last_tries(rows)
    print(f"{len(done)} of {len(jobs)} runs;", dict(Counter(r["status"] for r in done)), "lost:", dict(Counter(r["way"] for r in done if lost(r))))
    return 0 if len(done) == len(jobs) else 1


def _scored(a: argparse.Namespace) -> tuple[Path, dict[str, Any], dict[str, dict[str, Any]], list[dict[str, Any]], dict[str, Any]]:
    """``(folder, meta, questions as in the files, last tries in order, graphs)`` of a run that is scored."""
    out, asked = Path(a.out), {q["id"]: q for q in read_questions(a.questions, cross=a.cross, links_field=a.links_field)}
    meta = json.loads((out / "meta.json").read_text())
    if meta["questions"] != {p: hashlib.sha256(Path(p).read_bytes()).hexdigest() for p in a.questions}:
        raise SystemExit("these are not the questions that were asked")
    order = {w: n for n, w in enumerate(meta["ways"])}
    rows = sorted(last_tries(read_rows(out / "rows.jsonl")), key=lambda r: (r["repeat"], r["id"], order[r["way"]]))
    return out, meta, asked, rows, read_graphs(a.graphs)


def cmd_score(a: argparse.Namespace) -> int:
    from utils.study.score import question, report

    out, meta, asked, rows, graphs = _scored(a)
    questions = {i: question(q) for i, q in asked.items()}
    entries = {d: entries_of(d, graphs) for d in {q["dataset"] for q in questions.values()}}
    result = report(rows, questions, entries, *(json.loads(Path(p).read_text()) if p else None for p in (a.read, a.second)))
    result["runs"] = {"expected": len(questions) * len(meta["ways"]) * meta["repeats"], "made": len(rows),
                      "tried_twice": sum(r["try"] > 1 for r in rows)}
    (out / "scores.json").write_text(json.dumps(result, indent=1, sort_keys=True, default=str) + "\n")
    print(json.dumps(result["runs"]))
    for w, s in result["main"]["ways"].items():
        print(f"{w:16}", json.dumps({k: round(v, 4) if isinstance(v, float) else v for k, v in s.items()}))
    if not result["final"]:
        print(f"NOT FINAL: {len(result['needs_reading'])} runs need a person's reading (needs_reading in scores.json); "
              "they are in no share")
        for rule, both in result.get("gates_if_open_runs_are", {}).items():
            for k, v in both.items():
                print(f"  {rule}, all {k}:", {g: x and x["passed"] for g, x in v.items()})
    print("the lenient rule decides the gates; the strict one is for comparison")
    for rule, part in (("lenient", "main"), ("strict", "strict")):
        for g, v in result[part]["gates"].items():
            print(rule, g, json.dumps(v))
    return 0


def cmd_export(a: argparse.Namespace) -> int:
    """The runs that need reading, for a person who does not see what made them; the key goes into a second file."""
    from utils.study.reading import READER, SECOND, SHOWN, SHOWN_SECOND, for_a_reader
    from utils.study.score import controls, missed, question, read_key, score_row, without_v11

    out, meta, asked, rows, graphs = _scored(a)
    shown = {d: entries_of(d, graphs, shown=True) for d in {asked[r["id"]]["dataset"] for r in rows}}
    todo, exact = [], {}
    for r in rows:
        q = asked[r["id"]]
        for v11, x in ((False, without_v11(r)), *(((True, r),) if r.get("without_v11") and not a.missed else ())):
            s = score_row(x, question(q), shown[q["dataset"]].entries)
            if missed(s) if a.missed else s["outcome"] == "needs_reading":
                todo.append((read_key(r, v11), x))
            elif a.missed and s["outcome"] == "exact":
                exact[read_key(r)] = ({"way": r["way"], "repeat": r["repeat"], "id": r["id"], **s}, x)
    if a.missed:                                            # exact replies among them, so that being here says nothing
        drawn = controls([s for s, _ in exact.values()], meta["seed"])
        todo += [(k, exact[k][1]) for k in sorted(drawn)]
        print(f"{len(todo) - len(drawn)} replies the rule called wrong or partly right, and {len(drawn)} exact ones as controls")
        for_reader = {"note": ""}
    else:
        for_reader = {}
    items, key = for_a_reader(todo, asked, shown, most=SHOWN_SECOND if a.missed else SHOWN)
    a.to.write_text(json.dumps({**(SECOND if a.missed else READER), "items": [{**i, **for_reader} for i in items]}, indent=1, ensure_ascii=False) + "\n")
    a.key.write_text(json.dumps(key, indent=1) + "\n")
    print(f"{len(items)} items in {a.to}; the key, which the reader should not open, in {a.key}")
    return 0


def cmd_import(a: argparse.Namespace) -> int:
    """The reader's verdicts, as ``score --read`` takes them."""
    from utils.study.reading import verdicts

    got = verdicts(json.loads(a.read_file.read_text())["items"], json.loads(a.key.read_text()))
    a.to.write_text(json.dumps(got, indent=1) + "\n")
    notes = sum(bool(str(i.get("note") or "").strip()) for i in json.loads(a.read_file.read_text())["items"])
    print(f"{len(got)} verdicts in {a.to}:", dict(Counter(got.values())), f"{notes} with a note" if notes else "")
    return 0


def cmd_report(a: argparse.Namespace) -> int:
    """The analysis, written from ``scores.json`` and the rows: the same text for a proof and for the main run."""
    from utils.study.analysis import audit, write

    out, meta, asked, rows, _ = _scored(a)
    scores = json.loads((out / "scores.json").read_text())
    if scores["runs"]["made"] != len(rows):
        raise SystemExit("score the run again: it has other rows now")
    sittings = [json.loads(x) for x in (out / "sittings.jsonl").read_text().splitlines()]
    text = write(meta, scores, rows, audit(meta, rows, asked, read_rows(out / "rows.jsonl")), sittings, purpose=a.purpose, asked=asked)
    (out / "report.md").write_text(text)
    print(text)
    return 0


def cmd_cross(a: argparse.Namespace) -> int:
    """Phase G: write the merged graph from the canonical files, load what is empty, and check that all layouts say the same."""
    from utils.config import load_env
    from utils.specialists.schema import namesearch as ns
    from utils.study.layouts import MERGED, SAME, SOURCES, merged_records, read_jsonl

    load_env()
    graphs = read_graphs(a.graphs)
    base = nodes_file(MERGED, graphs[MERGED]).parent
    own = {d: tuple(read_jsonl(REPO / "data" / "graphs" / d / "canonical" / f"{x}.jsonl") for x in ("nodes", "relationships")) for d in SOURCES}
    nodes, links = merged_records(own)  # type: ignore[arg-type]
    base.mkdir(parents=True, exist_ok=True)
    for name, records in (("nodes", nodes), ("relationships", links)):
        # escaped: the name index splits a file at every line end of Unicode, and some descriptions hold one
        (base / f"{name}.jsonl").write_text("".join(json.dumps(x) + "\n" for x in records), encoding="utf-8")
    twins = {(x["source_id"], x["target_id"]) for x in links if x["type"] == SAME}
    print(f"merged: {len(nodes)} entries, {len(links)} links, {len(twins)} of them {SAME}")
    bad = cmd_fill(a)
    g = open_cross(graphs)
    try:
        with names_of({CROSS: g}):
            docs = {d: sorted(map(str, ns.index_for(d)._docs)) for d in (*SOURCES, MERGED)}
            same = sorted(docs["attack"] + docs["capec"]) == docs[MERGED]
            print("names that can be looked up:", "the same in all layouts" if same else "NOT the same")
            bad += not same
            bad += _joins_differ(g, own)
    finally:
        g.close()
    return 1 if bad else 0


def _joins_differ(g: Any, own: dict[str, Any]) -> int:
    """Carry every taxonomy entry over, and every technique back, in each layout with the agent's own tools; compare who comes out."""
    import tempfile

    from utils.study.layouts import LAYOUTS, SAME

    starts = {"capec": [n["id"] for n in own["capec"][0] if n["label"] == "TaxonomyEntry"],
              "attack": [n["properties"]["attack_id"] for n in own["attack"][0] if n["label"] in ("Technique", "SubTechnique")]}
    came: dict[str, dict[str, list[str]]] = {}
    with tempfile.TemporaryDirectory() as tmp:
        for way, at in LAYOUTS.items():
            s, _, close = g.open(way, Path(tmp) / f"{way}.sqlite", "r", judge=None, question="(none)")
            try:
                for d, ids in starts.items():
                    other = "attack" if d == "capec" else "capec"
                    if len(at) > 1:
                        put = next(t for t in s.box.tools["join"].fn.__self__.tools.items() if t[0] == d)[1].handles
                        got = s.box.tools["join"].fn(set=put.put("x", ids, origin={"tool": "check"}).handle, to_graph=other)
                    else:
                        h = s.handles.put("x", ids, origin={"tool": "check"}).handle
                        got = s.box.tools["expand"].fn(**{"from": h, "relation": SAME, "direction": "out" if d == "capec" else "in"})
                    came.setdefault(d, {})[way] = sorted(s.handles.get(got["handle"]).ids) if got.get("handle") else [str(got)[:300]]
            finally:
                close()
    bad = 0
    for d, per in came.items():
        same = len({tuple(v) for v in per.values()}) == 1
        print(f"joined from {d}:", {w: len(v) for w, v in per.items()}, "the same entries" if same else "NOT the same entries")
        bad += not same
    return bad


def cmd_card(a: argparse.Namespace) -> int:
    """Make the card of each registered graph that has none, check it, and compare both stores with the canonical files."""
    from utils.config import load_env
    from utils.graph_loader import compare as C
    from utils.graph_loader.protocol.registration import load
    from utils.graph_loader.protocol.steps import LiveStores, Run, build_card, write_json
    from utils.graph_loader.stores.gremlin import gremlin_edge_label
    from utils.specialists.schema.build import lint_card

    load_env()
    bad = 0
    for d, entry in read_graphs(a.graphs).items():
        if "registration" not in entry:
            continue
        reg, data = load(entry["registration"]), Path(entry["data"])
        stores = LiveStores(reg, data)
        run = Run(reg, data, stores)
        nodes, links = run._records()
        if not run.card_path.exists():
            card = {**build_card(run.canonical), "endpoints": {"neo4j": reg.neo4j, "gremlin": reg.gremlin}}
            run.card_path.parent.mkdir(parents=True, exist_ok=True)
            write_json(run.card_path, card)
        found = lint_card(json.loads(run.card_path.read_text()), nodes, links)
        print(f"{d} card: {len(found['errors'])} errors")
        bad += len(found["errors"])
        for b in BACKENDS:
            if a.load:
                print(f"{d} {b}:", json.dumps(stores.load(b)))
            want = C.canonical_snapshot(nodes, links) if b == "neo4j" else \
                C.canonical_snapshot(nodes, links, link_name=gremlin_edge_label, one_label=True)
            same = C.differences(want, stores.snapshot(b, C.list_properties(nodes)))["same"]
            print(f"{d} {b}:", "the same as the canonical files" if same else "NOT the same as the canonical files")
            bad += not same
        stores.close()
    return 1 if bad else 0


def cmd_fill(a: argparse.Namespace) -> int:
    """Load the shipped graphs of ``--graphs`` into own, empty stores. A store that holds anything is only compared."""
    from utils.config import load_env
    from utils.graph_loader import bulk
    from utils.graph_loader import compare as C
    from utils.graph_loader.protocol.registration import FORBIDDEN_PORTS
    from utils.graph_loader.protocol.steps import LiveStores
    from utils.graph_loader.stores.gremlin import gremlin_edge_label
    from utils.kg_builder.io import read_jsonl

    load_env()
    bad = 0
    for d, entry in read_graphs(a.graphs).items():
        if "registration" in entry:
            continue
        mine = [b for b in BACKENDS if entry.get(b)]
        if any(re.search(rf":{p}\b", entry[b]) for p in FORBIDDEN_PORTS for b in mine):
            raise SystemExit(f"{d}: that is a store that others use; fill writes only to stores of its own")
        g = SimpleNamespace(stores=LiveStores(_shipped(d, entry), REPO / "data"))
        base = nodes_file(d, entry).parent
        nodes, links = list(read_jsonl(base / "nodes.jsonl")), list(read_jsonl(base / "relationships.jsonl"))
        for x in [*nodes, *links]:                          # as the shipped loader: an entry's own ``id`` is not overwritten
            (x.get("properties") or {}).pop("id", None)
        for b in mine:
            c = g.stores._client(b)
            if held := g.stores.count(b):
                print(f"{d} {b}: holds {held} entries already, not loaded")
            else:
                (bulk.load_neo4j if b == "neo4j" else bulk.load_gremlin)(c, nodes, links)
            want = C.canonical_snapshot(nodes, links) if b == "neo4j" else \
                C.canonical_snapshot(nodes, links, link_name=gremlin_edge_label, one_label=True)
            diff = C.differences(want, g.stores.snapshot(b, C.list_properties(nodes)))
            print(f"{d} {b}:", "the same as the canonical files" if diff["same"] else json.dumps(diff, default=str)[:1500])
            bad += not diff["same"]
        g.stores.close()
    return 1 if bad else 0


# --------------------------------------------------------------------------- #
# A set for trying the runner out
# --------------------------------------------------------------------------- #


def _of_a_tuning_bank(ds: str, part: str, q: dict[str, Any]) -> dict[str, Any]:
    g = q["card_gen"]
    gold = q["ex_gold"]["expected"] if "ex_gold" in q else g["gold_ids"]
    count = bool(g.get("count"))
    return {"id": f"{ds}-{q['id']}", "dataset": ds, "group": part, "question": q["question"], "means": json.dumps(g.get("slot")),
            "named_entries": [{"id": g.get("anchor"), "graph_id": g.get("anchor_storage") or g.get("anchor"), "name": None, "label": None}],
            "expected_exit": "answer" if gold else "nothing_found", "answer_type": "number" if count else "ids",
            "answer": len(gold) if count else gold}


def cmd_tryset(a: argparse.Namespace) -> int:
    """Questions of the opened tuning banks, and of a graph of Step 14 with ``--new``, in the study's format. None of a file of
    ``--without`` is taken again."""
    banks = REPO / "docs" / "evaluation" / "banks"
    used = {q["id"] for q in read_questions(a.without)} if a.without else set()
    out = []

    def take(ds: str, part: str, qs: list[dict[str, Any]], many: int) -> None:
        # "beyond the tools" there means beyond Ariadne's typed tools: a free query may well answer such a question
        qs = [q for q in qs if q["card_gen"]["kind"] in ("answerable", "insufficient") and f"{ds}-{q['id']}" not in used]
        random.Random(f"step15-try/{ds}/{part}").shuffle(qs)
        if len(qs) < many:
            raise SystemExit(f"{ds} {part}: only {len(qs)} questions are left")
        out.extend(_of_a_tuning_bank(ds, part, q) for q in qs[:many])

    for ds in ("attack", "capec"):
        for part, many in (("grounding", 4), ("relation_choice", 3), ("exit", 3)):
            take(ds, part, json.loads((banks / f"card-sonnet-2026-11-16-{ds}-{part}-tuning" / "bank.json").read_text())["questions"], many)
    for ds, folder in a.new:
        main_, hard = (json.loads((Path(folder) / f).read_text()) for f in ("probes.json", "probes.harder.json"))
        for part, many in (("identifier", 1), ("name", 2), ("synonym_relation", 1), ("paraphrased_schema", 1)):
            take(ds, part, [q for q in main_ if q["card_gen"]["kind"] == "answerable" and q["card_gen"]["tier"] == part], many)
        take(ds, "nothing", [q for q in main_ if q["card_gen"]["kind"] == "insufficient"], 1)
        for part, many in (("two_steps", 1), ("condition", 1), ("count_one_step", 1), ("count_two_steps", 1)):
            take(ds, part, [q for q in hard if q["card_gen"]["tier"] == part], many)
    Path(a.out).write_text(json.dumps({"meta": {"purpose": "trying the runner out: no result"}, "questions": out}, indent=1) + "\n")
    print(len(out), dict(Counter(q["expected_exit"] for q in out)), dict(Counter(q["dataset"] for q in out)))
    return 0


def main(argv: list[str] | None = None) -> int:
    from utils.study.layouts import CROSS_WAYS
    from utils.study.ways import WAYS

    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    r.add_argument("--ways", nargs="+", choices=[*WAYS, *CROSS_WAYS],
                   help="default: the five ways; with --cross the model's own queries and Ariadne, on two databases and on one")
    r.add_argument("--repeats", type=int, default=3)
    r.add_argument("--seed", type=int, required=True)
    r.add_argument("--steps", type=int, default=16, help="model calls of one run (the loop's measured setting)")
    r.add_argument("--seconds", type=float, default=600.0)
    r.add_argument("--v11", choices=("on", "off"), default="off", help="on: ways 3 to 5 give the answer with and without check V11")
    r.add_argument("--again-lost", action="store_true", help="one more try of every run that lost a model call")
    r.set_defaults(fn=cmd_run)
    s = sub.add_parser("score")
    s.add_argument("--read", help='what a person decided for runs that need reading: {"<way>/<repeat>/<id>": "exact|partly|wrong|right_refusal"}')
    s.add_argument("--second", help="the same for runs the rule called wrong or partly right (export --missed): a second set of tables")
    s.set_defaults(fn=cmd_score)
    x = sub.add_parser("export")
    x.add_argument("--to", type=Path, required=True, help="the file for the reader")
    x.add_argument("--key", type=Path, required=True, help="the file that says which run each item is")
    x.add_argument("--missed", action="store_true", help="every run the rule called wrong or partly right, and 10 exact ones of each way as controls, in place of those that need reading")
    x.set_defaults(fn=cmd_export)
    m = sub.add_parser("import")
    m.add_argument("--read-file", type=Path, required=True)
    m.add_argument("--key", type=Path, required=True)
    m.add_argument("--to", type=Path, required=True)
    m.set_defaults(fn=cmd_import)
    w = sub.add_parser("report")
    w.add_argument("--purpose", choices=("proof", "study"), required=True)
    w.set_defaults(fn=cmd_report)
    for p in (r, s, x, w):
        p.add_argument("--questions", nargs="+", required=True)
        p.add_argument("--graphs", required=True)
        p.add_argument("--out", required=True)
        p.add_argument("--cross", action="store_true", help="Phase G: the questions need ATT&CK and CAPEC together")
        p.add_argument("--links-field", default="links", help="with --cross: the field with the number of links of the starting entry")
    f = sub.add_parser("fill")
    f.add_argument("--graphs", required=True)
    f.set_defaults(fn=cmd_fill)
    y = sub.add_parser("cross")
    y.add_argument("--graphs", required=True)
    y.set_defaults(fn=cmd_cross)
    c = sub.add_parser("card")
    c.add_argument("--graphs", required=True)
    c.add_argument("--load", action="store_true", help="load a store of the graph that is empty")
    c.set_defaults(fn=cmd_card)
    t = sub.add_parser("tryset")
    t.add_argument("--without", nargs="*", default=[], help="question files whose questions are not taken again")
    t.add_argument("--new", nargs=2, action="append", default=[], metavar=("DATASET", "FOLDER"), help="a graph of Step 14 and its reports folder")
    t.add_argument("--out", required=True)
    t.set_defaults(fn=cmd_tryset)
    a = ap.parse_args(argv)
    return a.fn(a)


if __name__ == "__main__":
    raise SystemExit(main())
