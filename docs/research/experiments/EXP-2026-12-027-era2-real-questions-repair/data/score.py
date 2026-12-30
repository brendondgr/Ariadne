"""Scores the rows of ``live.py`` by the rules fixed for these questions. Under model_slots.py (counts in an answer's text and answers beyond the tools are read
by the model, as in the graph protocol):  python <this file> OUT  ->  OUT/scored.json
"""
import json
import os
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from saved import OUT, questions
from scripts.era2_step11 import score_run
from scripts.new_graph import DATA, MODEL
from utils.agent.runner import RegistryModel
from utils.config import load_env
from utils.graph_loader.protocol import beyond, harder
from utils.graph_loader.protocol.probes import items_of
from utils.graph_loader.protocol.steps import read_jsonl
from utils.llm import registry

load_env()
spec = registry.load()[MODEL]
model = RegistryModel(spec, reasoning=spec.reasoning_default)
CH = json.loads((Path(__file__).parent / "chosen.json").read_text())
top, out = OUT / sys.argv[1], []
for gd in sorted(p for p in top.iterdir() if p.is_dir()):
    g = gd.name
    asked = questions(g) if (DATA / "reports" / g).exists() else {}
    items = {i: items_of([q], g)[0] for i, (_, q) in asked.items()}
    items |= {i: {"id": i, "gold_kind": "set", "expected": e, "anchor_id": CH["anchor"].get(i), "property_read": False} for i, e in CH["expected"].items()}
    graph = beyond.Graph(list(read_jsonl(DATA / "graphs" / g / "canonical/nodes.jsonl")), list(read_jsonl(DATA / "graphs" / g / "canonical/relationships.jsonl"))) if asked else None
    general = asked and json.loads((DATA / "source_cards" / f"{g}.json").read_text()).get("audience") == "general"

    def score(x, asked=asked, items=items, graph=graph, general=general):
        r, got = x["row"], None
        q = asked.get(r["case_id"], ("", {}))[1]
        if r["set"] == "probes.harder":
            got = harder.score(q, r, model)["verdict"]
        elif r["set"] != "unknown":
            with tempfile.TemporaryDirectory() as tmp:
                p = Path(tmp) / "x.json"
                p.write_text(json.dumps({"meta": {}, "rows": [r]}))
                got = score_run(p, items)["per_question"][0]["outcome"]
        kind = (q.get("card_gen") or {}).get("kind")
        more = beyond.score(q, r, graph, model, general=general)["verdict"] if kind == "out_of_coverage" else None
        reason = str(r.get("reason") or "")
        return {**{k: x[k] for k in ("graph", "arm", "round")}, "backend": r["backend"], "id": r["case_id"], "set": r["set"], "kind": kind, "status": r["status"],
                "outcome": got, "beyond": more, "no_exit": "spent without an accepted exit" in reason, "calls": r.get("model_calls"),
                "own_words": reason.startswith(("I did not find a full answer", "I found no answer")) and "spent without" not in reason, "lost": "the model call failed" in reason}

    todo = []
    for f in sorted(gd.glob("*/rows.json")):
        j = json.loads(f.read_text())
        todo += [{"graph": g, "arm": j["arm"], "round": j["round"], "row": r} for r in j["rows"]]
    with ThreadPoolExecutor(int(os.environ["ARIADNE_MODEL_SLOTS"])) as pool:
        out += list(pool.map(score, todo))
    print(g, len(todo), flush=True)
(top / "scored.json").write_text(json.dumps(out))
