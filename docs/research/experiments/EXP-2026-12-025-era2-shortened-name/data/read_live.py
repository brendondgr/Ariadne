"""Reads the live test against the limits of PROTOCOL.md. Counts only, except the ids of the public graph's questions.

    .venv/bin/python <this file> OUT [metrics.json]
"""
import glob, json, os, sqlite3, sys
from collections import Counter, defaultdict
from math import comb

out, chosen = sys.argv[1], json.load(open("data-new-graphs/shortname/chosen.json"))
right, spoke, outcomes = defaultdict(list), defaultdict(list), defaultdict(list)       # (arm, graph, backend, question) -> one entry per round
for d in sorted(glob.glob(f"{out}/*/*-*/")):
    g, arm = d.split("/")[-3], d.split("/")[-2].split("-")[0]
    for b in ("neo4j", "gremlin"):
        o = {x["case_id"]: x["outcome"] for x in json.load(open(f"{d}loop-{b}.scored.json"))["per_question"]}
        o |= {x["case_id"]: x["verdict"] for x in json.load(open(f"{d}loop-{b}.harder.scored.json"))}
        for q, v in o.items():
            db = sqlite3.connect(f"file:{d}loop-{b}/{q}.sqlite?mode=ro", uri=True)
            n = sum(json.loads(p).get("content", {}).get("rule") == "L12" for (p,) in db.execute("select payload from events where type='tool_result'")
                    if isinstance(json.loads(p).get("content"), dict))
            k = (arm, g, b, q)
            right[k].append(v in ("right", "right_exit")); outcomes[k].append(v); spoke[k].append(n > 0)


def most(k): return sum(right[k]) * 2 > len(right[k])


def group(g, b, q):
    if [b, q] in chosen[g]["misses"]: return "known miss"
    return "touched" if q in chosen[g]["touched"] else "untouched"


pairs = sorted({k[1:] for k in right})
m = {"rounds": sorted({len(v) for v in right.values()}), "groups": {}}
for name in ("known miss", "touched", "untouched"):
    for g in (*chosen, "all"):
        ks = [p for p in pairs if group(*p) == name and g in (p[0], "all")]
        if not ks: continue
        r = {"pairs of question and database": len(ks), "runs per arm": sum(len(right[("on", *p)]) for p in ks)}
        for arm in ("off", "on"):
            r[arm] = {"right runs": sum(sum(right[(arm, *p)]) for p in ks), "right in most runs": sum(most((arm, *p)) for p in ks),
                      "rule spoke in runs": sum(sum(spoke[(arm, *p)]) for p in ks), "outcomes": dict(Counter(v for p in ks for v in outcomes[(arm, *p)]))}
        r["won in most runs"] = sum(most(("on", *p)) and not most(("off", *p)) for p in ks)
        r["lost in most runs"] = sum(most(("off", *p)) and not most(("on", *p)) for p in ks)
        up = sum(sum(right[("on", *p)]) > sum(right[("off", *p)]) for p in ks); down = sum(sum(right[("on", *p)]) < sum(right[("off", *p)]) for p in ks)
        n = up + down
        r["more, fewer right runs, sign test p"] = [up, down, round(min(1.0, 2 * sum(comb(n, i) for i in range(min(up, down) + 1)) / 2 ** n), 4) if n else 1.0]
        m["groups"][f"{name} | {g}"] = r
a = m["groups"]
m["limits"] = {
    "at least 4 of the 5 known misses right in most runs": a["known miss | all"]["on"]["right in most runs"] >= 4,
    "no touched question right without the rule is lost": a["known miss | all"]["lost in most runs"] + a["touched | all"]["lost in most runs"] == 0,
    "untouched questions differ by no more than chance": a["untouched | all"]["more, fewer right runs, sign test p"][2] >= 0.05}
s = [json.load(open(f)) for f in glob.glob(f"{out}/*/*-*/summary.json")]
m |= {"runs": sum(map(len, right.values())), "model": sorted({x["model"] for x in s}), "commit": sorted({x["code"]["commit"] for x in s}),
      "slots": sorted({x["slots"] for x in s}), "steps_failed": sum("failed" in x for x in s),
      "asked_again_after_a_lost_server": sum(max(json.load(open(f))["asked_again"] for f in glob.glob(f"{out}/{g}/*-*/summary.json"))
                                             for g in chosen if glob.glob(f"{out}/{g}/*-*/summary.json"))}
print(json.dumps(m, indent=1))
if len(sys.argv) > 2:
    json.dump(m, open(sys.argv[2], "w"), indent=1)
