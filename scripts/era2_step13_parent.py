#!/usr/bin/env python3
"""Does the interface change anything? (Era 2, Step 13, EXP-2026-12-019)

    python scripts/era2_step13_parent.py replay --workers {workers}

Twenty questions are asked three ways: straight to the agent, through the Python API, and over MCP.
The model does not answer the same way twice, so its replies are recorded in the first way and
played back in the other two. The envelopes must then be the same, run id and clock fields aside.
The stores are read live in all three.
"""

from __future__ import annotations

import argparse
import asyncio
import collections
import copy
import json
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


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(required=True)
    rep = sub.add_parser("replay")
    rep.add_argument("--workers", type=int, required=True)
    rep.add_argument("--out", default=str(HOME / "replay.json"))
    rep.set_defaults(fn=cmd_replay)
    args = ap.parse_args(argv)
    return args.fn(args)


if __name__ == "__main__":
    raise SystemExit(main())
