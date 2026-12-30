"""The runs with the model. Under model_slots.py:

    python <this file> OUT --rounds 3 [--arms old,new] [--small] [--only GRAPH,GRAPH] [--keep]

Every chosen pair once per round and arm; the arms of a round follow each other, and the one that goes first alternates. For each graph its two
containers are started, loaded, compared with the graph's files and stopped again. A run that lost the model server is asked again, up to three times,
and counted. OUT is below data-new-graphs/real-questions/, not in git. Prints counts only.
"""
import argparse
import json
import os
import subprocess
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from saved import BACKENDS, OUT, questions
from arms import version
from scripts.new_graph import DATA, MODEL, provenance, registration_file
from utils.config import load_env
from utils.graph_loader.protocol import probes as P
from utils.graph_loader.protocol.registration import load
from utils.graph_loader.protocol.steps import LiveStores, Run, name_lookup

ap = argparse.ArgumentParser()
ap.add_argument("out")
ap.add_argument("--rounds", type=int, default=3)
ap.add_argument("--arms", default="old,new")
ap.add_argument("--small", action="store_true", help="the small proof: up to four pairs of each group from two graphs")
ap.add_argument("--only", default="")
ap.add_argument("--pairs", help="a file with the pairs to ask in place of the chosen ones")
a = ap.parse_args()
CH = json.loads((Path(__file__).parent / "chosen.json").read_text())


def pairs_of() -> dict[str, list[tuple[str, str]]]:
    out: dict[str, dict[tuple[str, str], None]] = {}
    small = ("northwind", "attack-objects")
    for group in ("spent", "silent", "touched", "untouched"):
        taken = Counter()
        for g, b, i in json.loads(Path(a.pairs).read_text()) if a.pairs else CH[group]:
            if (a.only and g not in a.only.split(",")) or (a.small and (g not in small or taken[g] == 4)):
                continue
            taken[g] += 1
            out.setdefault(g, {})[b, i] = None
    return {g: sorted(v) for g, v in out.items()}


def item_of(graph: str, asked: dict, i: str) -> dict:
    if i in asked:
        return {**P.items_of([asked[i][1]], graph)[0], "set": asked[i][0]}
    return {"id": i, "part": "exit:unknown" if i not in CH["expected"] else "answerable:tuning", "exit_kind": None, "question": CH["questions"][i],
            "graphs": [graph], "gold_kind": "set", "expected": CH["expected"].get(i, []), "anchor_id": CH["anchor"].get(i), "set": "live" if i in CH["expected"] else "unknown"}


def ready():
    from utils.agent.runner import RegistryModel
    from utils.llm import registry

    load_env()
    code = provenance()
    if code["dirty"] or code["v11"] or any(os.environ.get(k) for k in ("ARIADNE_AGENT_CLARIFY", "ARIADNE_GROUND_LADDER", "ARIADNE_UNTRUSTED_WRAP")):
        raise SystemExit("commit the code first, and leave every switch of the loop at its default")
    spec = registry.load()[MODEL]
    return code, RegistryModel(spec, reasoning=spec.reasoning_default)     # checks who is serving


def sitting(graph: str, pairs, one) -> None:
    """All rounds and arms of one graph. ``one(backend, item, folder)`` runs one question."""
    asked = questions(graph) if (DATA / "reports" / graph).exists() else {}
    jobs = [(b, item_of(graph, asked, i)) for b, i in pairs]
    arms = a.arms.split(",")
    for n in range(1, a.rounds + 1):
        for arm in arms if n % 2 else arms[::-1]:
            folder, t, again = OUT / a.out / graph / f"{arm}-{n}", time.monotonic(), []

            def ask(job, folder=folder, again=again):
                b, item = job
                (folder / b).mkdir(parents=True, exist_ok=True)
                for k in range(4):
                    row = one(b, item, folder / b)
                    if "the model call failed" not in str(row.get("reason") or "") or k == 3:
                        return {**row, "backend": b, "set": item["set"]}
                    again.append(item["id"])
                    time.sleep(60)

            folder.mkdir(parents=True)
            with version(arm), ThreadPoolExecutor(int(os.environ["ARIADNE_MODEL_SLOTS"])) as pool:
                rows = list(pool.map(ask, jobs))
            (folder / "rows.json").write_text(json.dumps({"code": code, "model": model.served_model, "arm": arm, "round": n, "slots": os.environ["ARIADNE_MODEL_SLOTS"],
                                                          "asked_again": len(again), "rows": rows}, default=str))
            print(graph, arm, n, len(rows), "runs", round(time.monotonic() - t), "s", dict(Counter(r["status"] for r in rows)), "asked again", len(again), flush=True)


def new_graph(graph: str, pairs) -> None:
    def containers(what):
        subprocess.run([".venv/bin/python", "scripts/new_graph.py", what, graph], check=True, capture_output=True)

    containers("up")
    stores = LiveStores(reg := load(registration_file(graph)), DATA)
    try:
        run = Run(reg, DATA, stores, model=model, judge=model, provenance=code)
        got = run._load(json.loads((DATA / "reports" / graph / "report.json").read_text()))
        assert all(x["compared"]["same"] for x in got.values())
        with name_lookup(DATA, graph):
            held = {b: (run.catalog(b), stores.exact(b, run.catalog(b))) for b in BACKENDS}
            sitting(graph, pairs, lambda b, item, folder: run._one(item, *held[b], folder))
    finally:
        stores.close()
        containers("down")


def live_graph(graph: str, pairs) -> None:
    from scripts.era2_step11 import REPO, clients, run_one
    from utils.agent.catalog import catalog_for
    from utils.planner.cards import load_source_cards

    cats, cl = {k: catalog_for(v) for k, v in load_source_cards(REPO / "data").items()}, clients(pool=16)
    try:
        sitting(graph, pairs, lambda b, item, folder: run_one(item, model, cats, cl, folder, 16, 600.0, "validator"))
    finally:
        for c in cl.values():
            getattr(c, "close", lambda: None)()


code, model = ready()
for graph, pairs in sorted(pairs_of().items()):
    (new_graph if (DATA / "reports" / graph).exists() else live_graph)(graph, pairs)
