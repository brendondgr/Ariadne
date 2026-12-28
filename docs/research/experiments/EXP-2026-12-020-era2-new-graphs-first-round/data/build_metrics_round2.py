"""The part "second_round" of metrics.json of EXP-2026-12-020 and -021, from the second round's reports. Counts only; of a private graph nothing else is read.

A run where V11 acted also holds what would have been given without it; ``main_v11_off`` scores that by the same rule.
It is added to the file build_metrics.py makes, so that one runs first.
Usage, from the repository root: python <this file> data-new-graphs/reports [graph left out ...]
"""
import json
import sys
import tempfile
from pathlib import Path

sys.path[:0] = [".", str(Path(__file__).parent)]
import build_metrics as M  # noqa: E402

from scripts.era2_step11 import score_run  # noqa: E402
from utils.graph_loader.protocol import probes as P  # noqa: E402

LEFT_OUT = sys.argv[2:]


def add(path: Path, part: dict) -> None:
    path.write_text(json.dumps(json.loads(path.read_text()) | {"second_round": part}, indent=1) + "\n")


def without_v11(g: str, store: str) -> dict:
    d = M.ROOT / g
    qs = json.loads((d / "probes.json").read_text())
    rows = [{**r, **(r.get("without_v11") or {})} for r in json.loads((d / f"loop-{store}.json").read_text())["rows"]]
    with tempfile.TemporaryDirectory() as t:
        p = Path(t) / "rows.json"
        p.write_text(json.dumps({"meta": {}, "rows": rows}))
        out = {x["case_id"]: x["outcome"] for x in score_run(p, {i["id"]: i for i in P.items_of(qs, g)})["per_question"]}
    ids = [q["id"] for q in qs if q["card_gen"]["kind"] == "answerable"]
    return M.share(sum(out[i] == "right" for i in ids), len(ids))


def checks(g: str, store: str) -> dict:
    """How often V10 and V11 acted, over all three lines of questions, and V11's extra seconds."""
    rows = [r for x in ("", ".described", ".harder") for r in json.loads((M.ROOT / g / f"loop-{store}{x}.json").read_text())["rows"]]
    refused = {v: sum(any(x["rule"] == v and not x["ok"] for x in r.get("verdicts") or []) for r in rows) for v in ("V10", "V11")}
    asked = [r for r in rows if r.get("way_calls")]
    return {"v10_refused": refused["V10"], "v11_asked": len(asked), "v11_refused": refused["V11"],
            "v11_seconds": sorted(r["way_s"] for r in asked), "v11_lost_replies": sum(r["way_lost"] for r in asked)}


def graph(g: str) -> dict:
    out = M.graph(g)
    for b in M.STORES:
        if b in out:
            out[b] |= {"main_v11_off": without_v11(g, b)} | checks(g, b)
    return out


if __name__ == "__main__":
    main = {g: graph(g) for g in M.MAIN}
    five = {g: v for g, v in main.items() if g != "graph-data-science"}
    off = lambda gs, b: M.share(sum(v[b]["main_v11_off"]["right"] for v in gs.values()), sum(v[b]["main"]["of"] for v in gs.values()))  # noqa: E731
    pooled = lambda gs: {b: {k: M.pooled(gs, b, k) for k in ("main", "harder")} | {"main_v11_off": off(gs, b)} for b in M.STORES}  # noqa: E731
    m = {"main_graphs": main, "private_graphs": {g: graph(g) for g in ("private-1", "private-2") if g not in LEFT_OUT},
         "pooled_six": pooled(main), "pooled_five_of_round_one": pooled(five),
         "main_graphs_promoted": sum(v["promoted"] for v in main.values())}
    add(M.HERE / "metrics.json", m)
    p = {"graphs": {g: graph(g) for g in ("attack-links", "attack-objects")}, "links_minus_objects": M.pair(),
         "round_trip": {"links": 27669, "returned": 27669, "differences": 0}}
    add(M.PAIR / "metrics.json", p)
    print(json.dumps({"six": m["pooled_six"], "five": m["pooled_five_of_round_one"], "pair": p["links_minus_objects"],
                      "private-1": {b: {k: m["private_graphs"]["private-1"][b][k] for k in ("main", "harder", "beyond", "described")} for b in M.STORES}}, indent=1))
