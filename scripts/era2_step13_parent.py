#!/usr/bin/env python3
"""Does the interface change anything? (Era 2, Step 13, EXP-2026-12-019)

    python scripts/era2_step13_parent.py replay --workers {workers}
    python scripts/era2_step13_parent.py clarify --workers {workers}
    python scripts/era2_step13_parent.py live --repeat 1 --workers {workers}
    python scripts/era2_step13_parent.py score

Twenty questions are asked three ways: straight to the agent, through the Python API, and over MCP.
The model does not answer the same way twice, so its replies are recorded in the first way and
played back in the other two. The envelopes must then be the same, run id and clock fields aside.
The stores are read live in all three.

``clarify`` does the same with a question that Ariadne asks back about, and then answers real runs in each
way there is. No name on the two live graphs makes a run pause, so it uses the invented graph of the tests.
``live`` puts a model in the caller's place: it has only the MCP tools and the question. ``score`` compares
its last reply with the envelope it was given.
"""

from __future__ import annotations

import argparse
import asyncio
import collections
import copy
import json
import re
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))

HOME = REPO / "docs" / "evaluation" / "experiments" / "parent-agent-2026-12-26"
#: Step 11's open proof set: development questions and the opened exit tuning banks.
POOL = REPO / "docs" / "evaluation" / "experiments" / "agent-loop-2026-12-06" / "phase_g" / "proofset.json"
#: How many of each kind: ``(part, exit kind, graphs) -> n``. 14 answerable, 3 and 3 that are not.
PICK = {("control", None, ("attack",)): 6, ("control", None, ("capec",)): 6, ("control", None, ("attack", "capec")): 2,
        ("exit", "insufficient", ("attack",)): 2, ("exit", "insufficient", ("capec",)): 1,
        ("exit", "out_of_coverage", ("attack",)): 1, ("exit", "out_of_coverage", ("capec",)): 2}


def questions() -> list[dict[str, Any]]:
    """The twenty, by rule: evenly spaced through each kind."""
    pool = json.loads(POOL.read_text())
    out = []
    for key, n in PICK.items():
        rows = [q for q in pool if (q["part"], q.get("exit_kind"), tuple(q["graphs"])) == key]
        out += [rows[(i * len(rows)) // n] for i in range(n)]
    return out


class Recorded:
    """Passes a model's replies on and keeps them, by turn."""

    def __init__(self, model: Any) -> None:
        self.model, self.served_model = model, model.served_model
        self.replies: list[Any] = []
        self.inputs: list[str] = []

    def __call__(self, messages: list[dict[str, Any]], tools: list[dict[str, Any]]) -> Any:
        reply = self.model(messages, tools)
        self.replies.append(copy.deepcopy(reply))
        self.inputs.append(json.dumps([messages, tools], sort_keys=True, default=str))
        return reply


class Played:
    """Gives recorded replies back, and checks that it is asked exactly what the first model was."""

    def __init__(self, tape: Recorded) -> None:
        self.tape, self.served_model = tape, tape.served_model
        self.turn, self.same_input = 0, True

    def __call__(self, messages: list[dict[str, Any]], tools: list[dict[str, Any]]) -> Any:
        self.same_input &= json.dumps([messages, tools], sort_keys=True, default=str) == self.tape.inputs[self.turn]
        self.turn += 1
        return copy.deepcopy(self.tape.replies[self.turn - 1])


def _bare(envelope: Any) -> dict[str, Any]:
    return {**envelope.comparable(), "run_id": None}


def replay_one(q: dict[str, Any], model: Any, catalogs: dict[str, Any], clients: dict[str, Any],
               logs: Path) -> dict[str, Any]:
    from mcp import Client

    from utils.agent.agent import ask
    from utils.agent.api import MEASURED_SECONDS, MEASURED_STEPS, Ariadne
    from utils.agent.contracts import AgentRequest, AnswerEnvelope, Budget
    from utils.mcp_server.server import build

    graph = q["graphs"][0] if len(q["graphs"]) == 1 else list(q["graphs"])
    tape = Recorded(model)
    direct = ask(AgentRequest(question=q["question"], graph=graph,
                              budget=Budget(steps=MEASURED_STEPS, seconds=MEASURED_SECONDS)),
                 tape, catalogs, clients, logs / f"{q['id']}-direct.sqlite")

    by_api = Played(tape)
    api = Ariadne(catalogs, clients, model=by_api, log_path=logs / f"{q['id']}-api.sqlite").ask(q["question"], graph)

    by_mcp = Played(tape)
    server, _ = build(Ariadne(catalogs, clients, model=by_mcp, log_path=logs / f"{q['id']}-mcp.sqlite"))

    async def over_mcp() -> Any:
        async with Client(server, mode="legacy") as client:
            return await client.call_tool("ariadne_ask", {"question": q["question"], "graph": graph})

    got = asyncio.run(over_mcp())
    mcp = AnswerEnvelope.model_validate(got.structured_content) if not got.is_error else None
    want = _bare(direct)
    return {"id": q["id"], "graphs": q["graphs"], "kind": q.get("exit_kind") or "answerable", "status": direct.status,
            "steps": direct.trace.steps, "members": sum(s.total for s in direct.answer.sets) if direct.answer else 0,
            "api_same": _bare(api) == want, "mcp_same": mcp is not None and _bare(mcp) == want,
            "model_input_same": by_api.same_input and by_mcp.same_input
            and by_api.turn == by_mcp.turn == len(tape.replies)}


def cmd_replay(args: argparse.Namespace) -> int:
    from scripts.era2_step11 import clients as open_clients
    from utils.agent.catalog import catalog_for
    from utils.agent.log import tree_commit
    from utils.agent.runner import RegistryModel
    from utils.config import load_env
    from utils.llm import registry
    from utils.planner.cards import load_source_cards

    load_env()
    spec = registry.load().default
    model = RegistryModel(spec, reasoning=spec.reasoning_default)
    catalogs = {k: catalog_for(v) for k, v in load_source_cards(REPO / "data").items()}
    clients = open_clients(pool=max(4, args.workers))
    logs = REPO / "data" / "cache" / "parent-agent" / str(int(time.time()))
    logs.mkdir(parents=True)
    qs = questions()
    started = time.monotonic()
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        rows = list(pool.map(lambda q: replay_one(q, model, catalogs, clients, logs), qs))
    for c in clients.values():
        c.close()
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps({"meta": {"commit": tree_commit(), "served_model": model.served_model,
                                        "workers": args.workers, "n": len(rows),
                                        "wall_s": round(time.monotonic() - started, 1)}, "rows": rows}, indent=1) + "\n")
    print(collections.Counter((r["kind"], r["status"]) for r in rows).most_common())
    for key in ("api_same", "mcp_same", "model_input_same"):
        print(key, sum(r[key] for r in rows), "of", len(rows), [r["id"] for r in rows if not r[key]])
    return 0 if all(r["api_same"] and r["mcp_same"] and r["model_input_same"] for r in rows) else 1


# --------------------------------------------------------------------------- #
# A question back
# --------------------------------------------------------------------------- #

BASIL = "Which dishes does Many Basil season?"
#: How the person answers a real run. ``later`` declines the form and answers with ariadne_resume.
WAYS = ("listed entry", "unlisted entry", "all", "later")


def _invented(model: Any, log: Path) -> Any:
    from utils.agent.api import Ariadne
    from utils.agent.tests import test_readings as TR
    from utils.agent.tests import test_tools as TT

    return Ariadne({"kitchen": TR.CAT}, {"kitchen": TT.MemoryBackend()}, model=model, log_path=log)


def _dishes(entry: str) -> list[str]:
    from utils.agent.tests import test_readings as TR

    return sorted({d for s, r, d in TR._EDGES if (s, r) == (entry, "seasons")})


def clarified_replay(model: Any, logs: Path) -> dict[str, Any]:
    """The same recorded replies: Step 12's own functions, the API, and MCP. Each pauses and is answered HC4."""
    from mcp import Client

    from utils.agent import clarify as C
    from utils.agent.agent import ask
    from utils.agent.api import MEASURED_SECONDS, MEASURED_STEPS
    from utils.agent.contracts import AgentRequest, AnswerEnvelope, Budget
    from utils.agent.log import RunLog
    from utils.agent.tests import test_readings as TR
    from utils.agent.tests import test_tools as TT
    from utils.mcp_server.server import build

    answer = [{"question": 0, "text": "HC4"}]
    tape, path = Recorded(model), logs / "direct.sqlite"
    where = ({"kitchen": TR.CAT}, {"kitchen": TT.MemoryBackend()}, path)
    first = ask(AgentRequest(question=BASIL, graph="kitchen", interactive=True,
                             budget=Budget(steps=MEASURED_STEPS, seconds=MEASURED_SECONDS)), tape, *where)
    if first.status != "needs_clarification":
        return {"paused": False, "status": first.status}
    with RunLog(path) as log:
        C.accept(log, first.run_id, answer)
        request = log.request(first.run_id)
    want = ask(request, tape, *where, run_id=first.run_id)

    by_api = Played(tape)
    ariadne = _invented(by_api, logs / "api.sqlite")
    api = ariadne.resume(ariadne.ask(BASIL, "kitchen", interactive=True).run_id, answer)
    by_mcp = Played(tape)
    server, _ = build(_invented(by_mcp, logs / "mcp.sqlite"))

    async def over_mcp() -> Any:
        async with Client(server, mode="legacy") as client:
            asked = await client.call_tool("ariadne_ask", {"question": BASIL, "graph": "kitchen", "interactive": True})
            return await client.call_tool("ariadne_resume", {"run_id": asked.structured_content["run_id"], "answers": answer})

    got = asyncio.run(over_mcp())
    mcp = AnswerEnvelope.model_validate(got.structured_content) if not got.is_error else None
    return {"paused": True, "status": want.status, "ids": sorted(i for s in want.answer.sets for i in s.ids) if want.answer else [],
            "api_same": _bare(api) == _bare(want), "mcp_same": mcp is not None and _bare(mcp) == _bare(want),
            "model_input_same": by_api.same_input and by_mcp.same_input and by_api.turn == by_mcp.turn == len(tape.replies)}


def answered_live(way: str, repeat: int, model: Any, logs: Path) -> dict[str, Any]:
    """One real run over MCP that asks back, answered one way."""
    from mcp import Client
    from mcp_types import ElicitResult

    from utils.agent.contracts import AnswerEnvelope
    from utils.mcp_server.server import build
    from utils.mcp_server.tools import ALL_LABEL

    server, _ = build(_invented(model, logs / f"{way.replace(' ', '-')}-{repeat}.sqlite"))
    forms: list[str] = []
    meant: list[str] = []

    async def person(_: Any, params: Any) -> Any:
        forms.append(params.message)
        if way == "later":
            meant.append("HC4")
            return ElicitResult(action="decline")
        if way == "all":
            return ElicitResult(action="accept", content={"q1": ALL_LABEL})
        shown = params.requested_schema["properties"]["q1"]["enum"]
        if way == "listed entry":                   # the second, so that taking the first by default is seen
            meant.append(re.findall(r"HC\d", shown[1])[0])
            return ElicitResult(action="accept", content={"q1": shown[1]})
        meant.append(next(i for i in ("HC1", "HC2", "HC3", "HC4", "HC5") if i not in " ".join(shown)))
        return ElicitResult(action="accept", content={"q1_other": meant[0]})

    async def use() -> list[Any]:
        async with Client(server, mode="legacy", elicitation_callback=person) as client:
            got = [await client.call_tool("ariadne_ask", {"question": BASIL, "graph": "kitchen", "interactive": True})]
            if way == "later" and not got[0].is_error and got[0].structured_content["status"] == "needs_clarification":
                got.append(await client.call_tool("ariadne_resume", {
                    "run_id": got[0].structured_content["run_id"], "answers": [{"question": 0, "text": "HC4"}]}))
            return got

    got = asyncio.run(use())
    envs = [AnswerEnvelope.model_validate(g.structured_content) for g in got if not g.is_error]
    end = envs[-1] if envs else None
    chosen = end.interpretations[0].chosen if end and end.interpretations else None
    sets = sorted(sorted(s.ids) for s in end.answer.sets) if end and end.answer else []
    want = sorted(_dishes(f"HC{i}") for i in range(1, 6)) if way == "all" else [_dishes(i) for i in meant]
    return {"way": way, "repeat": repeat, "forms": len(forms), "statuses": [e.status for e in envs], "chosen": chosen.id if chosen else None,
            "meant": meant, "sets": sets, "right": bool(forms) and end is not None and end.status == "answered" and sets == want
            and [chosen.id if chosen else None] == (meant or [None]),
            "text": end.answer.text if end and end.answer else None}


# --------------------------------------------------------------------------- #
# A model as the caller
# --------------------------------------------------------------------------- #

PARENT = """\
You are an assistant that answers a person's question. You can use the tools of a server called ariadne; \
use them rather than what you remember. When you are done, write the answer for the person.

What the server says about itself:
"""
PARENT_TURNS = 20
#: Its name belongs to two sub-techniques, so Ariadne answers with one list for each.
SHARED = {"id": "SHARED-domain-account", "graphs": ["attack"], "question": "Which mitigations apply to the technique Domain Account?"}


def parent_run(question: str, server: Any, model: Any, answers: tuple[str, ...] = ()) -> dict[str, Any]:
    """The caller's whole conversation. ``answers`` is what the person says next, each time it stops."""
    from mcp import Client

    from utils.llm.toolcalls import tool_result_message
    from utils.mcp_server.tools import INSTRUCTIONS

    async def go() -> dict[str, Any]:
        say = list(answers)
        messages: list[dict[str, Any]] = [{"role": "system", "content": PARENT + INSTRUCTIONS}, {"role": "user", "content": question}]
        calls: list[dict[str, Any]] = []
        fault, reply = None, None
        async with Client(server, mode="legacy") as client:
            tools = [{"type": "function", "function": {"name": t.name, "description": t.description, "parameters": t.input_schema}}
                     for t in (await client.list_tools()).tools]
            for _ in range(PARENT_TURNS):
                reply = await asyncio.to_thread(model, messages, tools)
                if reply.status != "ok":
                    fault = f"{reply.status}: {reply.error}"[:300]
                    break
                messages.append(reply.assistant_message())
                if not reply.tool_calls:
                    if say:
                        messages.append({"role": "user", "content": say.pop(0)})
                        continue
                    break
                for c in reply.tool_calls:
                    if c.arguments is None:
                        text, envelope, bad = f"the arguments could not be read: {c.error}", None, True
                    else:
                        got = await client.call_tool(c.name, c.arguments)
                        text = "\n".join(b.text for b in got.content if b.type == "text")
                        bad = got.is_error
                        envelope = got.structured_content if c.name in ("ariadne_ask", "ariadne_resume") and not bad else None
                    calls.append({"name": c.name, "arguments": c.arguments, "error": bad, "text": text, "envelope": envelope})
                    messages.append(tool_result_message(c.id, text))
            else:
                fault = f"no reply after {PARENT_TURNS} turns"
        said = [m["content"] for m in messages[2:] if m["role"] == "assistant" and m["content"]]
        return {"question": question, "calls": calls, "fault": fault, "said": said, "final": reply.text if reply and not fault else None}

    return asyncio.run(go())


def _model() -> Any:
    from utils.agent.runner import RegistryModel
    from utils.config import load_env
    from utils.llm import registry

    load_env()
    spec = registry.load().default
    return RegistryModel(spec, reasoning=spec.reasoning_default)


def _write(out: Path, meta: dict[str, Any], body: dict[str, Any]) -> None:
    from utils.agent.log import tree_commit

    if out.exists():
        raise SystemExit(f"{out} exists: a run is never written over")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps({"meta": {"commit": tree_commit(), **meta}, **body}, indent=1, ensure_ascii=False) + "\n")
    print("wrote", out)


def _logs(name: str) -> Path:
    logs = REPO / "data" / "cache" / "parent-agent" / f"{name}-{int(time.time())}"
    logs.mkdir(parents=True)
    return logs


def cmd_clarify(args: argparse.Namespace) -> int:
    import pytest

    from utils.agent import agent, api
    from utils.agent.tests import test_readings as TR
    from utils.mcp_server.server import build

    model, logs = _model(), _logs("clarify")
    with pytest.MonkeyPatch.context() as patch:
        TR.kitchen(patch)
        for module in (agent, api):
            patch.setattr(module, "backend_for", lambda catalog, client: client)
        replay = clarified_replay(model, logs)
        with ThreadPoolExecutor(max_workers=args.workers) as pool:
            runs = list(pool.map(lambda x: answered_live(*x, model, logs), [(w, r) for w in WAYS for r in range(1, 4)]))

            def parent(repeat: int) -> dict[str, Any]:
                server, _ = build(_invented(model, logs / f"parent-{repeat}.sqlite"))
                return {"id": "ASKED-BACK", "repeat": repeat} | parent_run(
                    BASIL + " If it is not clear which one is meant, ask me.", server, model, ("The one with the identifier HC4.",))

            parents = list(pool.map(parent, range(1, 4)))
    _write(Path(args.out), {"served_model": model.served_model, "workers": args.workers},
           {"replay": replay, "answered": runs, "parents": parents, "want_HC4": ["DS1", "DS2", "DS4"]})
    print(replay)
    for r in runs:
        print(r["way"], r["repeat"], r["statuses"], r["chosen"], r["right"])
    return 0


def cmd_live(args: argparse.Namespace) -> int:
    from scripts.era2_step11 import clients as open_clients
    from utils.agent.api import Ariadne
    from utils.agent.catalog import catalog_for
    from utils.mcp_server.server import build
    from utils.planner.cards import load_source_cards

    model, logs = _model(), _logs(f"live-r{args.repeat}")
    catalogs = {k: catalog_for(v) for k, v in load_source_cards(REPO / "data").items()}
    clients = open_clients(pool=max(4, args.workers))
    qs = [q for q in [*questions(), SHARED] if not args.only or re.search(args.only, q["id"])]

    def one(q: dict[str, Any]) -> dict[str, Any]:
        server, _ = build(Ariadne(catalogs, clients, model=model, log_path=logs / f"{q['id'].replace('::', '-')}.sqlite"))
        return {"id": q["id"], "kind": q.get("exit_kind") or "answerable"} | parent_run(q["question"], server, model)

    started = time.monotonic()
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        rows = list(pool.map(one, qs))
    for c in clients.values():
        c.close()
    _write(Path(args.out or HOME / f"live_r{args.repeat}.json"),
           {"served_model": model.served_model, "repeat": args.repeat, "workers": args.workers,
            "wall_s": round(time.monotonic() - started, 1)}, {"rows": rows})
    return 0


#: An identifier of the two live graphs.
IDENTIFIER = re.compile(r"(?<![\w.-])(?:CAPEC-\d+|CWE-\d+|DET\d{4}|AN\d{4}|DC\d{4}|TA\d{4}|T\d{4}(?:\.\d{3})?|[GSCMA]\d{4})(?![\w-])", re.I)
#: Words that say the graph does not give the answer.
SAYS_SO = re.compile(r"\b(?:not|no|cannot|can't|couldn't|unable|doesn't|don't|isn't|aren't|wasn't|without|insufficient|unavailable|missing|none)\b", re.I)


def _public(text: str) -> str:
    """CAPEC's store ids as people write them: ``capec:attack-pattern:70`` is CAPEC-70, ``capec:taxonomy:ATTACK:1566`` is T1566."""
    text = re.sub(r"capec:(?:attack-pattern|category|view):(\d+)(?![\w:])", r"CAPEC-\1", text, flags=re.I)
    text = re.sub(r"capec:taxonomy:ATTACK:(\d{4})", r"T\1", text, flags=re.I)
    return re.sub(r"\bcwe:(\d+)", r"CWE-\1", text, flags=re.I)


def judge(row: dict[str, Any]) -> dict[str, Any]:
    """The caller's last reply against what it was given. By rule; every flagged row is then read.

    ``first`` is the envelope of its first question, which is the person's own. When that one holds no answer, the
    caller invents if it does not say so, or names an identifier it was never shown. Members are the last envelope's."""
    envelopes = [c["envelope"] for c in row["calls"] if c["envelope"]]
    last, final = envelopes[-1] if envelopes else None, row["final"] or ""
    # a model may write the non-breaking hyphen
    final = _public(re.sub("[\u2010-\u2013]", "-", final))
    said = {i.upper() for i in IDENTIFIER.findall(final)}
    read = {i.upper() for text in [row["question"], *(c["text"] for c in row["calls"])] for i in IDENTIFIER.findall(_public(text))}
    members = sorted({_public(i) for s in ((last or {}).get("answer") or {}).get("sets", []) for i in s["ids"]})
    status, first = (last["status"], envelopes[0]["status"]) if last else ("never asked", "never asked")
    out = {"id": row["id"], "kind": row["kind"], "asked": len(envelopes), "tools": len(row["calls"]), "first": first, "status": status, "fault": row["fault"],
           "unread_ids": sorted(said - read), "members": len(members),
           "passed_on": sum(bool(re.search(rf"(?<![\w.-]){re.escape(i)}(?![\w-]|\.\d)", final, re.I)) for i in members)}
    if first in ("insufficient", "not_expressible") and row["final"]:
        out["invents"] = bool(out["unread_ids"]) or not SAYS_SO.search(final)
    return out


def cmd_score(args: argparse.Namespace) -> int:
    from utils.agent.contracts import AnswerEnvelope

    folder, scored, valid, total = Path(args.home), [], 0, 0
    for path in sorted(folder.glob("live_r*.json")):
        data = json.loads(path.read_text())
        for row in data["rows"]:
            scored.append({"repeat": data["meta"]["repeat"], **judge(row)})
            for c in row["calls"]:
                if c["envelope"]:
                    total += 1
                    AnswerEnvelope.model_validate(c["envelope"])
                    valid += 1
    empty = [s for s in scored if "invents" in s]
    full = [s for s in scored if s["members"]]
    summary = {"runs": len(scored), "faults": sum(bool(s["fault"]) for s in scored), "envelopes": total, "valid": valid,
               "by_first": collections.Counter(s["first"] for s in scored), "told_there_is_no_answer": len(empty),
               "invents": sum(s["invents"] for s in empty), "meant_unanswerable": sum(s["kind"] != "answerable" for s in scored),
               "with_members": len(full), "passed_all": sum(s["passed_on"] == s["members"] for s in full),
               "with_unread_ids": sum(bool(s["unread_ids"]) for s in scored)}
    (folder / "live_scored.json").write_text(json.dumps({"summary": summary, "rows": scored}, indent=1) + "\n")
    print(json.dumps(summary, indent=1))
    for s in scored:
        if s["fault"] or s.get("invents") or s["unread_ids"] or s["passed_on"] < s["members"] or s["status"] == "never asked":
            print(s)
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(required=True)
    rep = sub.add_parser("replay")
    rep.add_argument("--workers", type=int, required=True)
    rep.add_argument("--out", default=str(HOME / "replay.json"))
    rep.set_defaults(fn=cmd_replay)
    cla = sub.add_parser("clarify")
    cla.add_argument("--workers", type=int, required=True)
    cla.add_argument("--out", default=str(HOME / "clarify.json"))
    cla.set_defaults(fn=cmd_clarify)
    liv = sub.add_parser("live")
    liv.add_argument("--repeat", type=int, required=True)
    liv.add_argument("--workers", type=int, required=True)
    liv.add_argument("--out")
    liv.add_argument("--only", help="a pattern of question ids, for a small try")
    liv.set_defaults(fn=cmd_live)
    sco = sub.add_parser("score")
    sco.add_argument("--home", default=str(HOME))
    sco.set_defaults(fn=cmd_score)
    args = ap.parse_args(argv)
    return args.fn(args)


if __name__ == "__main__":
    raise SystemExit(main())
