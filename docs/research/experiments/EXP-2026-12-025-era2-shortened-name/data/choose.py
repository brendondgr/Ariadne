"""Which questions the live test asks, fixed before any of them is asked. No model.

    .venv/bin/python <this file>        (from the repository root; writes data-new-graphs/shortname/chosen.json, not in git)

Touched: every question of wwc and private-1 in which the rule speaks in a saved run (found by the replay in
logs/step14/shortname). Misses: the five saved runs the rule was written for. Untouched: ten of each graph's
answerable main questions in which it never spoke, drawn with a fixed seed. Prints counts only.
"""
import glob, json, os, random
from collections import Counter
exec(open("docs/research/experiments/EXP-2026-12-025-era2-shortened-name/data/measure.py").read())
out = {}
for g in ("wwc", "private-1"):
    touched, misses, names = {}, [], {}
    for rnd in ("reports-round1", "reports"):
        d = f"data-new-graphs/{rnd}/{g}"
        for b in ("neo4j", "gremlin"):
            f = f"{d}/loop-{b}.scored.json"
            if not os.path.exists(f):
                continue
            main = {x["case_id"]: x["outcome"] for x in json.load(open(f))["per_question"]}
            for p in glob.glob(f"{d}/loop-{b}/*.sqlite"):
                cid = os.path.basename(p)[:-7]
                for _, _, q, ev in runs_of(p):
                    if look(g, q, ev, Counter()):
                        touched[cid] = q
                        names.setdefault((b, cid), main.get(cid))
    probes = json.load(open(f"data-new-graphs/reports/{g}/probes.json"))
    kind = {q["id"]: q["card_gen"]["kind"] for q in probes}
    if g == "private-1":
        misses = sorted([b, c] for (b, c), o in names.items() if kind.get(c) == "answerable" and o != "right")
    free = sorted(q["id"] for q in probes if q["card_gen"]["kind"] == "answerable" and q["id"] not in touched)
    out[g] = {"touched": sorted(touched), "misses": misses, "untouched": sorted(random.Random(20261228).sample(free, 10))}
    print(g, {k: len(v) for k, v in out[g].items()}, "touched kinds", Counter(kind.get(c, "harder") for c in touched))
os.makedirs("data-new-graphs/shortname", exist_ok=True)
json.dump(out, open("data-new-graphs/shortname/chosen.json", "w"), indent=1)
