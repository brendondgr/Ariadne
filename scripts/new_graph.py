#!/usr/bin/env python3
"""Bring a new graph into Ariadne, with no code change (Era 2, Step 14).

    uv run python scripts/new_graph.py run <graph>                     # every step; a failed data check stops it
    uv run python scripts/new_graph.py run <graph> --from card --to lint
    uv run python scripts/new_graph.py up <graph>                      # its two containers (and: down)
    uv run python scripts/new_graph.py report                          # one line per registered graph
    uv run python scripts/new_graph.py repeat <graph>                  # ask again what a busy machine cut off
    uv run python scripts/new_graph.py sheet <graph>                   # 20 answers for a person to check
    uv run python scripts/new_graph.py agree <graph>                   # how often they and the computer agree

``questions`` and ``loop`` call the model, so they run under the slot helper, which sets the worker count:
    python3 ~/.cache/ariadne-locks/model_slots.py --chat step14 -- uv run python scripts/new_graph.py run ...

The input is ``docs/evaluation/new-graphs/<graph>.yaml``. A private graph is called ``private-<n>`` and its
file is in ``data-new-graphs/registrations/``, not in git. Everything made goes to ``data-new-graphs/``,
which is not in git: the canonical files, the card, the probes, the run logs and the report.

Uncommitted code is refused, because a result has to name the code that made it. ``--draft`` allows it
while the command itself is being built; a draft never passes the verdict.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Any

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))
REGISTRATIONS = REPO / "docs" / "evaluation" / "new-graphs"
DATA = Path("data-new-graphs")
PRIVATE = "private-"
CODE = ("utils", "scripts", "main.py", "pyproject.toml", "uv.lock")
MODEL = "qwen40-35b"
MODEL_STEPS = {"questions", "loop"}
COMPOSE = REPO / "docker" / "unseen" / "compose.yml"
#: Memory in GB per pair: (Neo4j limit, heap, cache, Gremlin limit, heap). The operator's limits, 2026-12-26.
MEMORY = {"normal": ("2560m", "1G", "512M", "2g", "1536m"), "large": ("4g", "2G", "1G", "8g", "7g")}
NEEDS_GB = {"normal": 4.5, "large": 12.0}
MOST_PAIRS, SPARE_GB, MOST_DISK_GB = 3, 6.0, 25.0


def _git(*args: str) -> str:
    return subprocess.run(["git", *args], cwd=REPO, capture_output=True, text=True, check=True).stdout.strip()


def provenance() -> dict[str, Any]:
    """The code this run uses: a checksum of the tracked code, and whether anything is uncommitted."""
    import hashlib

    return {"commit": _git("rev-parse", "HEAD"),
            "code": hashlib.sha256(_git("ls-tree", "HEAD", *CODE).encode()).hexdigest()[:16],
            "dirty": bool(_git("status", "--porcelain", "--", *CODE)), "v11": way_check()}


def way_check() -> bool:
    """Is answer check V11 switched on for this run? Said in every record, because it is off by default."""
    from utils.agent.validator import V11_SWITCH

    return os.environ.get(V11_SWITCH, "off") == "on"


class Slots:
    """The model, never asked more than ``n`` things at once: V11 asks two at a time, and a late reply goes on."""

    def __init__(self, model: Any, n: int) -> None:
        self.model, self.free, self.served_model = model, threading.BoundedSemaphore(n), model.served_model

    def __call__(self, messages: list[dict[str, Any]], tools: list[dict[str, Any]]) -> Any:
        with self.free:
            return self.model(messages, tools)


def registration_file(graph: str) -> Path:
    return (DATA / "registrations" if graph.startswith(PRIVATE) else REGISTRATIONS) / f"{graph}.yaml"


def cmd_run(a: argparse.Namespace) -> int:
    from utils.config import load_env
    from utils.graph_loader.protocol.registration import load
    from utils.graph_loader.protocol.steps import STEPS, LiveStores, Run

    load_env()
    code = provenance()
    if code["dirty"] and not a.draft:
        raise SystemExit("there is uncommitted code: commit it, or pass --draft for a run that cannot pass")
    reg = load(registration_file(a.graph))
    span = STEPS[STEPS.index(a.first): STEPS.index(a.last) + 1]
    writer = model = None
    slots = os.environ.get("ARIADNE_MODEL_SLOTS")
    if MODEL_STEPS & set(span) and not (reg.probes_from and span[-1] == "questions"):
        if not slots:
            raise SystemExit("the model steps run under model_slots.py, which sets how many requests may run")
        a.workers = max(1, int(slots) * 3 // 4) if way_check() else int(slots)     # room for V11's own calls
        from scripts.era2_card_bank import writer_for
        from utils.agent.runner import RegistryModel
        from utils.llm import registry

        spec = registry.load()[MODEL]
        model = RegistryModel(spec, reasoning=spec.reasoning_default)   # checks who is serving, first
        model = Slots(model, int(slots)) if way_check() else model
        writer = writer_for(spec)
    stores = LiveStores(reg, DATA)
    try:
        report = Run(reg, DATA, stores, writer=writer, model=model, judge=model, provenance=code, workers=a.workers,
                     limit=a.limit, slots=slots).run(a.first, a.last)
    finally:
        stores.close()
    for s in span:
        e = report["steps"].get(s)
        if e:
            print(f"{s:10} {'ok' if e['ok'] else 'FAILED: ' + e['failed']}")
    return 0 if all((report["steps"].get(s) or {}).get("ok") for s in span) else 1


def cmd_repeat(a: argparse.Namespace) -> int:
    """Ask again, one at a time, the probes that ended on their time budget while the machine was busy."""
    from utils.agent.runner import RegistryModel
    from utils.config import load_env
    from utils.graph_loader.protocol.registration import load
    from utils.graph_loader.protocol.steps import LiveStores, Run
    from utils.llm import registry

    load_env()
    code = provenance()
    if code["dirty"] or not os.environ.get("ARIADNE_MODEL_SLOTS"):
        raise SystemExit("commit the code first, and run this under model_slots.py")
    reg = load(registration_file(a.graph))
    spec = registry.load()[MODEL]
    model = RegistryModel(spec, reasoning=spec.reasoning_default)
    stores = LiveStores(reg, DATA)
    try:
        print(json.dumps(Run(reg, DATA, stores, model=model, judge=model, provenance=code).repeat()))
    finally:
        stores.close()
    return 0


def _docker(*args: str) -> str:
    return subprocess.run(["docker", *args], capture_output=True, text=True, check=True).stdout


def _free_gb() -> float:
    text = Path("/proc/meminfo").read_text()
    return int(re.search(r"MemAvailable:\s+(\d+)", text).group(1)) / 1024 ** 2  # type: ignore[union-attr]


def _disk_gb() -> float:
    """What this step's volumes and containers hold on disk."""
    unit = {"B": 1e-9, "kB": 1e-6, "KB": 1e-6, "MB": 1e-3, "GB": 1.0, "TB": 1e3}
    sizes = [ln.split("\t")[1].split(" ")[0] for ln in
             _docker("ps", "-a", "--size", "--filter", "name=^unseen-", "--format", "{{.Names}}\t{{.Size}}").splitlines()]
    sizes += [ln.split()[2] for ln in _docker("system", "df", "-v").splitlines()
              if ln.startswith("unseen-") and "neo4j-data" in ln and len(ln.split()) == 3]
    return sum(float(m.group(1)) * unit[m.group(2)] for s in sizes if (m := re.match(r"([\d.]+)([kKMGT]?B)$", s)))


def _compose(reg: Any, *args: str) -> None:
    ports = [re.search(r":(\d+)", u.split("//")[1]).group(1) for u in (reg.neo4j, reg.gremlin)]  # type: ignore[union-attr]
    names = ("NEO4J_LIMIT", "NEO4J_HEAP", "NEO4J_CACHE", "GREMLIN_LIMIT", "GREMLIN_HEAP")
    env = {**os.environ, "GRAPH": reg.name, "NEO4J_PORT": ports[0], "GREMLIN_PORT": ports[1],
           **dict(zip(names, MEMORY[reg.memory], strict=True))}
    subprocess.run(["docker", "compose", "-p", f"unseen-{reg.name}", "--env-file", str(REPO / ".env"), "-f",
                    str(COMPOSE), *args], env=env, check=True)


def cmd_up(a: argparse.Namespace) -> int:
    """Start the graph's pair, if the limits allow it, and wait until both answer."""
    from utils.config import load_env
    from utils.graph_loader.protocol.registration import load
    from utils.graph_loader.protocol.steps import LiveStores

    load_env()
    reg = load(registration_file(a.graph))
    running = {n.rsplit("-", 1)[0].removeprefix("unseen-") for n in
               _docker("ps", "--filter", "name=^unseen-", "--format", "{{.Names}}").split()
               if not n.startswith("unseen-tmp-")} - {reg.name}
    large = {g for g in running if load(registration_file(g)).memory == "large"}
    if len(running) >= MOST_PAIRS or large or (running and reg.memory == "large"):
        raise SystemExit(f"these pairs are running: {sorted(running)}. At most {MOST_PAIRS} run, and a large graph alone")
    if (free := _free_gb()) < NEEDS_GB[reg.memory] + SPARE_GB:
        raise SystemExit(f"{free:.1f} GB of memory is free; this pair may use {NEEDS_GB[reg.memory]} GB and {SPARE_GB} "
                         "GB is left for other work")
    if (disk := _disk_gb()) > MOST_DISK_GB:
        raise SystemExit(f"the new graphs use {disk:.1f} GB of disk: over {MOST_DISK_GB} GB the operator is asked first")
    _compose(reg, "up", "-d")
    stop = time.monotonic() + 120
    stores = LiveStores(reg, DATA)
    try:
        while True:
            try:
                print({b: stores.count(b) for b in ("neo4j", "gremlin")}, f"free memory {free:.1f} GB, disk {disk:.1f} GB")
                return 0
            except Exception as exc:  # noqa: BLE001 - a store that is still starting fails in several ways
                stores.close()
                if time.monotonic() > stop:
                    raise SystemExit(f"the stores of {reg.name} did not answer in 120 s: {exc}") from None
                time.sleep(2)
    finally:
        stores.close()


def cmd_down(a: argparse.Namespace) -> int:
    """Stop the pair. Neo4j's data stays on its volume."""
    from utils.graph_loader.protocol.registration import load

    _compose(load(registration_file(a.graph)), "stop")
    return 0


def cmd_report(_: argparse.Namespace) -> int:
    """Every registered graph, tried or not, with its first try beside the last."""
    from utils.graph_loader.protocol.registration import load
    from utils.graph_loader.protocol.steps import ARIADNE_STEPS

    beyond: list[str] = []
    described: list[str] = []
    harder: list[str] = []
    print("| Graph | Group | Nodes | Links | Link kinds | Card errors | Probes | Exact, Neo4j | Exact, Gremlin | "
          "First try | Now |")
    print("|---|---|---|---|---|---|---|---|---|---|---|")
    for path in [*sorted(REGISTRATIONS.glob("*.yaml")), *sorted((DATA / "registrations").glob(f"{PRIVATE}*.yaml"))]:
        reg = load(path, listing=True)
        private = reg.name.startswith(PRIVATE)      # only its totals and its scores are shown
        work = DATA / "reports" / reg.name
        tries = [json.loads(x) for x in (work / "attempts.jsonl").read_text().splitlines()] \
            if (work / "attempts.jsonl").exists() else []
        clean = [t for t in tries if not t["code"]["dirty"]]
        s = json.loads((work / "report.json").read_text())["steps"] if tries else {}
        c = (s.get("register") or {}).get("counts") or {}
        loop = s.get("loop") or {}

        def exact(b: str, run: dict[str, Any] = loop) -> str:
            o = run.get(b)
            return "—" if not o else f"{o['outcomes'].get('right', 0)} of {o['n'] - _exits(o)}"

        def said(ts: list[dict[str, Any]], public: bool = reg.publish and not private) -> str:
            # one try may be made in parts, on one version of the code: every failure in it counts
            bad = {k: v for t in ts for k, v in t["failed"].items() if k != "verdict"}
            why = "; ".join(k + (f" ({v[:120]})" if public else "") for k, v in bad.items())
            state = ("held out for Step 15" if reg.held_out and not ts else "not tried" if not ts else "passed" if any(t["passed"] for t in ts) else
                     "stays in, with faults of Ariadne's" if any(t["promoted"] for t in ts) else
                     "left out" if bad and not set(bad) <= set(ARIADNE_STEPS) else "not finished")
            faults = sorted({x[:2] for t in ts for x in t["ariadne_failed"] or []})
            return state + (f": {', '.join(faults)}" if faults else "") + (f"; {why}" if why else "")

        first = [t for t in clean if t["code"] == clean[0]["code"]] if clean else []
        now = [t for t in tries if t["code"] == tries[-1]["code"]][-1:] if tries else []
        print(f"| {reg.name} | {reg.group} | {c.get('nodes', '—')} | {c.get('relationships', '—')} | "
              f"{'—' if private else (s.get('card') or {}).get('link_kinds', '—')} | {len(s['lint'].get('errors') or []) if 'lint' in s else '—'} | "
              f"{(s.get('questions') or {}).get('answerable', '—')} | {exact('neo4j')} | {exact('gremlin')} | "
              f"{said(first)} | {said(now)} |")
        for b in ("neo4j", "gremlin"):
            for form, v in ((loop.get(b) or {}).get("harder") or {}).items():
                wanted = ((s.get("questions") or {}).get("harder_forms") or {}).get(form, {}).get("wanted", v["n"])
                harder.append(f"| {reg.name} | {b} | {form.replace('_', ' ')} | {v['n']} of {wanted} | " + " | ".join(
                    str(v[x]) for x in ("right", "right_among_others", "set_only", "wrong", "no_answer", "on_budget",
                                        "open", "lost")) + " |")
            if o := (loop.get(b) or {}).get("described"):
                u = o.get("outcomes") or {}
                described.append(f"| {reg.name} | {b} | {o['n']} | {u.get('right', 0)} | "
                                 f"{', '.join(f'{k} {v}' for k, v in sorted(u.items()) if k != 'right') or '—'} |")
            beyond += [f"| {reg.name} | {b} | {k.replace('_', ' ')} | " + " | ".join(str(v[x]) for x in
                       ("right", "acceptable", "acceptable_on_budget", "wrong", "open", "unchecked_facts")) + " |"
                       for k, v in ((loop.get(b) or {}).get("beyond") or {}).items()]
    print("\nQuestions that describe an entity from its bare name, up to 8 per graph, never part of the figures above.\n"
          "The model made them from the name and what it knows of the world, and checked that each fits one entity only:\n")
    print("| Graph | Store | Questions | Right | The rest |")
    print("|---|---|---|---|---|")
    print("\n".join(described))
    print("\nHarder questions, never part of the figures above (the rule is in utils/graph_loader/protocol/harder.py):\n")
    print("| Graph | Store | Form | Made | Right | Right among others | Set only, no number | Wrong | No answer | "
          "of these, ended on the budget | Open | Lost |")
    print("|---|---|---|---|---|---|---|---|---|---|---|---|")
    print("\n".join(harder))
    print("\nQuestions beyond the tools, each kind and count apart (the rule is in utils/graph_loader/protocol/beyond.py):\n")
    print("| Graph | Store | Asks for | Right | Acceptable | of these, ended on the budget | Wrong | Open | Facts not checked |")
    print("|---|---|---|---|---|---|---|---|---|")
    print("\n".join(beyond))
    return 0


def cmd_sheet(a: argparse.Namespace) -> int:
    from utils.graph_loader.protocol import handcheck
    from utils.kg_builder.io import read_jsonl

    nodes = list(read_jsonl(DATA / "graphs" / a.graph / "canonical" / "nodes.jsonl"))
    print(handcheck.write((DATA / "reports" / a.graph).resolve(), a.graph, nodes))
    return 0


def cmd_agree(a: argparse.Namespace) -> int:
    from utils.graph_loader.protocol import handcheck

    work = DATA / "reports" / a.graph
    print(json.dumps(handcheck.agreement((work / "check-by-hand.md").read_text(),
                                         json.loads((work / "loop-neo4j.scored.json").read_text()))))
    return 0


def _exits(o: dict[str, Any]) -> int:
    return sum(sum(v.values()) for k, v in o["by_part"].items() if k.startswith("exit:"))


def main(argv: list[str] | None = None) -> int:
    from utils.graph_loader.protocol.steps import STEPS

    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    r.add_argument("graph")
    r.add_argument("--from", dest="first", choices=STEPS, default=STEPS[0])
    r.add_argument("--to", dest="last", choices=STEPS, default=STEPS[-1])
    r.set_defaults(workers=4)
    r.add_argument("--limit", type=int, default=None, help="only this many probes in the loop (a try, not a pass)")
    r.add_argument("--draft", action="store_true")
    r.set_defaults(fn=cmd_run)
    for name, fn in (("up", cmd_up), ("down", cmd_down), ("repeat", cmd_repeat), ("sheet", cmd_sheet), ("agree", cmd_agree)):
        c = sub.add_parser(name)
        c.add_argument("graph")
        c.set_defaults(fn=fn)
    sub.add_parser("report").set_defaults(fn=cmd_report)
    a = ap.parse_args(argv)
    return int(a.fn(a))


if __name__ == "__main__":
    raise SystemExit(main())
