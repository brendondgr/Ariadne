"""The live test: the chosen questions of one graph, rule off and on, both databases (EXP-2026-12-025).

    python3 ~/.cache/ariadne-locks/model_slots.py --chat step14 -- .venv/bin/python <this file> GRAPH OUT --rounds 3 [--small]

Runs and scores exactly as the graph protocol does (``Run._loop``), on the graph's two containers, with the default
settings. "Off" replaces the rule's one function by one that finds nothing; everything else is the same code. The two
arms of a round follow each other, and the arm that goes first alternates. A run that lost the model server is asked
again, up to three times, and counted. Everything is written below OUT, which is not in git; prints counts only.
"""
import argparse, json, os, sys, time
from pathlib import Path

sys.path.insert(0, ".")
from scripts.new_graph import DATA, MODEL, provenance, registration_file
from utils.agent.runner import RegistryModel
from utils.config import load_env
from utils.graph_loader.protocol import harder as H
from utils.graph_loader.protocol import probes as P
from utils.graph_loader.protocol.registration import load
from utils.graph_loader.protocol.steps import LiveStores, Run, StepFailed
from utils.llm import registry
from utils.specialists.resolve import ladder

ap = argparse.ArgumentParser()
ap.add_argument("graph"); ap.add_argument("out"); ap.add_argument("--rounds", type=int, default=3); ap.add_argument("--small", action="store_true")
a = ap.parse_args()
load_env()
code, slots = provenance(), int(os.environ["ARIADNE_MODEL_SLOTS"])
if code["dirty"] or code["v11"]:
    raise SystemExit("commit the code first, and leave V11 off")
if any(os.environ.get(k) for k in ("ARIADNE_AGENT_CLARIFY", "ARIADNE_GROUND_LADDER")):
    raise SystemExit("a switch of the loop is set: this test is of the defaults")
ch = json.loads((DATA / "shortname" / "chosen.json").read_text())[a.graph]
ids = set(ch["touched"]) | set(ch["untouched"][:2] if a.small else ch["untouched"])
source = DATA / "reports" / a.graph


class Chosen(Run):
    """The protocol's own loop step over the chosen questions, writing to a folder of its own."""

    folder: Path = Path()
    lost = 0

    @property
    def work(self) -> Path:
        return self.folder

    def _probes(self):
        return [q for q in json.loads((source / "probes.json").read_text()) if q["id"] in ids]

    def _line(self, name):
        return [q for q in json.loads((source / f"probes.{H.LINE}.json").read_text()) if q["id"] in ids] if name == H.LINE else []

    def _one(self, item, catalog, exact, logs):
        for n in range(4):
            row = super()._one(item, catalog, exact, logs)
            if "the model call failed" not in str(row.get("reason") or "") or n == 3:
                return row
            type(self).lost += 1
            time.sleep(60)


spec = registry.load()[MODEL]
model = RegistryModel(spec, reasoning=spec.reasoning_default)      # checks who is serving, first
reg = load(registration_file(a.graph))
stores = LiveStores(reg, DATA)
rule = ladder.longer_names
try:
    for n in range(1, a.rounds + 1):
        for arm in (("off", "on") if n % 2 else ("on", "off")):
            run = Chosen(reg, DATA, stores, model=model, judge=model, provenance=code, workers=slots, slots=str(slots))
            run.folder = Path(a.out) / a.graph / f"{arm}-{n}"
            run.folder.mkdir(parents=True)
            ladder.longer_names = rule if arm == "on" else (lambda question, match: ())
            t = time.monotonic()
            try:
                out = run._loop({})
            except StepFailed as exc:
                out = {"failed": str(exc)}
            (run.folder / "summary.json").write_text(json.dumps({**out, "arm": arm, "round": n, "code": code, "slots": slots,
                                                                 "model": model.served_model, "asked_again": Chosen.lost}, default=str))
            print(a.graph, arm, n, "seconds", round(time.monotonic() - t), "failed" if "failed" in out else "ok", flush=True)
finally:
    ladder.longer_names = rule
    stores.close()
