"""M6: each repair on the invented kitchen, on both databases, with a scripted model. Its containers have to be up:  python <this file>"""
import json
import tempfile
from pathlib import Path

from saved import BACKENDS
from arms import version
from scripts.new_graph import DATA, registration_file
from utils.agent import agent, loop
from utils.agent.contracts import AgentRequest, Budget
from utils.agent.log import RunLog
from utils.agent.tests.scripted import ScriptedModel
from utils.config import load_env
from utils.graph_loader.protocol.registration import load
from utils.graph_loader.protocol.steps import LiveStores, Run, name_lookup

load_env()
stores = LiveStores(reg := load(registration_file("kitchen")), DATA)
run = Run(reg, DATA, stores)
nodes = [json.loads(x) for x in (DATA / "graphs/kitchen/canonical/nodes.jsonl").open()]
long = max(nodes, key=lambda n: len(json.dumps(n["properties"])))
hit = next((n, v) for n in nodes if n is not long for k, v in n["properties"].items() if isinstance(v, str) and k != "description" and len(v.split()) == 3)
words = hit[1]
look = [("describe", {"target": long["id"]})]
part = [("finish", {"answer": "I did not find a full answer. Found: an entry. Not found: the rest.", "handles": []})]


def ask(b, steps, budget):
    with tempfile.TemporaryDirectory() as tmp:
        env = agent.ask(AgentRequest(question="What is known?", graph="kitchen", budget=Budget(steps=budget, seconds=120)), ScriptedModel(steps),
                        {"kitchen": run.catalog(b)}, {"kitchen": stores._client(b)}, f"{tmp}/r.sqlite")
        with RunLog(f"{tmp}/r.sqlite") as log:
            return env, [e.payload["content"] for e in log.events(env.run_id) if e.type == "tool_result"]


with name_lookup(DATA, "kitchen"):
    for arm in ("old", "new"):
        for b in BACKENDS:
            with version(arm):
                nothing = [("not_expressible", {"part": "a", "needs": "b"})]
                env, got = ask(b, [[("find_schema", {"text": words})], [("resolve_entity", {"text": words})], look, nothing], 16)
                a = hit[0]["id"] in [e["id"] for e in got[0].get("entries", [])]
                found = hit[0]["id"] in [e["id"] for e in got[1].get("in_texts", [])]
                other, _ = ask(b, [look + [("resolve_entity", {"text": hit[0]["name"]})], [("finish", {"answer": "This one.", "handles": ["set:1"]})]], 16)
                d = other.status == "answered" and bool(other.notices) and "only the start" not in other.answer.text and "only the start" in env.reason
                env, _ = ask(b, [[("resolve_entity", {"text": f"zzz {i}"})] for i in range(6)] + [part], 8)
                c = env.status == "insufficient" and env.reason.startswith(loop.NOT_FULL) and "I looked for" in env.reason
                print(arm, b, {"A names the entry": a, "B finds it by its text": found, "C ends with what was found": c, "D an answer about another entry is left alone": d})
stores.close()
