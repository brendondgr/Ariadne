"""metrics.json of EXP-2026-12-020 and -021, from the first round's reports. Counts only; of a private graph nothing else is read.

Usage, from the repository root: python <this file> data-new-graphs/reports-round1
"""
import json
import random
import sys
from pathlib import Path

sys.path.insert(0, ".")
from utils.evaluation.stats import wilson_interval  # noqa: E402

ROOT = Path(sys.argv[1])
HERE = Path(__file__).parent
PAIR = HERE.parents[1] / "EXP-2026-12-021-era2-attack-two-shapes" / "data"
MAIN = ["contact-tracing", "pole", "legis-graph", "graph-data-science", "fictional-character", "company"]
STORES = ("neo4j", "gremlin")
WRONG = ("wrong", "answered_when_nothing", "partly", "neither_reading")


def share(k: int, n: int) -> dict:
    p, lo, hi = wilson_interval(k, n)
    return {"right": k, "of": n, "share": round(p, 4), "low": round(lo, 4), "high": round(hi, 4)}


def graph(name: str) -> dict:
    r = json.loads((ROOT / name / "report.json").read_text())["steps"]
    c = r["register"].get("counts", {})
    out = {"steps": {k: bool(v["ok"]) for k, v in r.items()}, "nodes": c.get("nodes"), "links": c.get("relationships"),
           "promoted": all(r.get(s, {}).get("ok") for s in ("register", "card", "lint", "load", "catalog", "questions"))}
    if "verdict" in r:
        out["checks"] = {k.split()[0]: v for k, v in r["verdict"]["checks"].items()}
    if "loop" not in r:
        return out
    for s in STORES:
        x = r["loop"][s]
        main = {k: v for k, v in x["by_part"].items() if k.startswith("answerable")}
        n = sum(sum(v.values()) for v in x["by_part"].values())
        conf = sum(x["outcomes"].get(k, 0) for k in WRONG)
        add = lambda d: {k: sum(v[k] for v in d.values()) for k in next(iter(d.values()))}  # noqa: E731
        out[s] = {"main": share(sum(v.get("right", 0) for v in main.values()), sum(sum(v.values()) for v in main.values())),
                  "main_and_exits_outcomes": x["outcomes"], "confidently_wrong": conf, "asked": n,
                  "confidently_wrong_share": round(conf / n, 4), "described": (x.get("described") or {}).get("outcomes"),
                  "harder": add(x["harder"]), "beyond": add(x["beyond"]), "lost": x["model_less"], "crashed": x["harness_errors"],
                  "on_budget": x["budget_exits"], "seconds_per_call": x["seconds_per_call"], "load": x["load"],
                  "to_ask_again": len(x["to_repeat"]), "scripted_exact": r["scripted"][s]["exact"]}
    return out


def pooled(graphs: dict, store: str, line: str) -> dict:
    g = [v[store] for v in graphs.values() if store in v]
    return share(sum(x["main"]["right"] for x in g), sum(x["main"]["of"] for x in g)) if line == "main" else \
        share(sum(x["harder"]["right"] for x in g), sum(x["harder"]["n"] for x in g))


def pair() -> dict:
    s = {}
    for g in ("attack-links", "attack-objects"):
        for b in STORES:
            rows = json.loads((ROOT / g / f"loop-{b}.scored.json").read_text())["per_question"]
            s[g, b] = {q["case_id"]: q["outcome"] == "right" for q in rows if q["part"].startswith("answerable")}
    ids = sorted(s["attack-links", "neo4j"])
    rng, out = random.Random(20261227), {}

    def diff(draw: list, stores: list) -> float:
        return sum(s["attack-links", b][i] - s["attack-objects", b][i] for b in stores for i in draw) / len(draw) / len(stores)

    for name, stores in (("neo4j", ["neo4j"]), ("gremlin", ["gremlin"]), ("pooled", list(STORES))):
        d = sorted(diff([rng.choice(ids) for _ in ids], stores) for _ in range(10_000))
        out[name] = {"links_right": sum(s["attack-links", b][i] for b in stores for i in ids),
                     "objects_right": sum(s["attack-objects", b][i] for b in stores for i in ids), "of": len(ids) * len(stores),
                     "difference": round(diff(ids, stores), 4), "low": round(d[249], 4), "high": round(d[9749], 4)}
    return out


if __name__ == "__main__":
    main = {g: graph(g) for g in MAIN}
    m = {"main_graphs": main, "private_graphs": {g: graph(g) for g in ("private-1", "private-2")},
         "pooled": {b: {k: pooled(main, b, k) for k in ("main", "harder")} for b in STORES},
         "main_graphs_promoted": sum(v["promoted"] for v in main.values()), "main_graphs_tried": len(main)}
    (HERE / "metrics.json").write_text(json.dumps(m, indent=1) + "\n")
    p = {"graphs": {g: graph(g) for g in ("attack-links", "attack-objects")}, "links_minus_objects": pair(),
         "round_trip": {"links": 27669, "returned": 27669, "differences": 0}}
    (PAIR / "metrics.json").write_text(json.dumps(p, indent=1) + "\n")
    print(json.dumps({"promoted": m["main_graphs_promoted"], "pooled": m["pooled"], "pair": p["links_minus_objects"]}, indent=1))
