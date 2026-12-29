"""The second round's main questions and questions with nothing to find, scored with answer check V11 on and off.

"Off" is what the same run would have answered without the rule, which its row holds; the scorer is the same. Writes v11.json beside this file.
Counts only. The described and harder lines are not in it: their scorers were not run again without V11.
Usage, from the repository root: python <this file> data-new-graphs/reports
"""
import json
import statistics
import sys
import tempfile
from pathlib import Path

sys.path[:0] = [".", str(Path(__file__).parent)]
import build_metrics as M  # noqa: E402

from scripts.era2_step11 import score_run  # noqa: E402
from utils.graph_loader.protocol import probes as P  # noqa: E402


def outcomes(g: str, store: str, off: bool) -> dict:
    qs = json.loads((M.ROOT / g / "probes.json").read_text())
    rows = json.loads((M.ROOT / g / f"loop-{store}.json").read_text())["rows"]
    rows = [{**r, **((r.get("without_v11") or {}) if off else {})} for r in rows]
    with tempfile.TemporaryDirectory() as t:
        p = Path(t) / "rows.json"
        p.write_text(json.dumps({"meta": {}, "rows": rows}))
        return {x["case_id"]: x["outcome"] for x in score_run(p, {i["id"]: i for i in P.items_of(qs, g)})["per_question"]}


def tell(g: str, store: str) -> dict:
    main = {q["id"] for q in json.loads((M.ROOT / g / "probes.json").read_text()) if q["card_gen"]["kind"] == "answerable"}
    out = {"asked": 0, "main": len(main)}
    on, off = outcomes(g, store, False), outcomes(g, store, True)
    out["asked"] = len(on)
    for k, o in (("on", on), ("off", off)):
        out[k] = {"main_right": sum(o[i] == "right" for i in main), "exits_right": sum(v == "right_exit" for v in o.values()),
                  "confidently_wrong": sum(v in M.WRONG for v in o.values())}
    out["changed"] = {}
    for i in on:
        if on[i] != off[i]:
            k = f"{off[i]} -> {on[i]}"
            out["changed"][k] = out["changed"].get(k, 0) + 1
    return out


def total(rows: list[dict]) -> dict:
    return {"asked": sum(r["asked"] for r in rows), "main": sum(r["main"] for r in rows),
            **{a: {k: sum(r[a][k] for r in rows) for k in rows[0][a]} for a in ("on", "off")}}


if __name__ == "__main__":
    m = json.loads((M.HERE / "metrics.json").read_text())["second_round"]
    r = {g: {b: tell(g, b) for b in M.STORES} for g in (*M.MAIN, "private-1", "private-2")}
    secs = {b: sorted(s for g in M.MAIN for s in m["main_graphs"][g][b]["v11_seconds"]) for b in M.STORES}
    every = sorted(secs["neo4j"] + secs["gremlin"])
    for g in r:                                     # the same counts as metrics.json, or stop
        for b in M.STORES:
            held = (m["main_graphs"] | m["private_graphs"])[g][b]
            assert r[g][b]["on"]["main_right"] == held["main"]["right"] and r[g][b]["on"]["confidently_wrong"] == held["confidently_wrong"]
            assert r[g][b]["off"]["main_right"] == held["main_v11_off"]["right"]
    out = {"graphs": r, "six": {b: total([r[g][b] for g in M.MAIN]) for b in M.STORES},
           "seconds": {"six_all": {"asked": len(every), "median": round(statistics.median(every), 1), "most": every[-1]},
                       **{b: {"asked": len(v), "median": round(statistics.median(v), 1), "most": v[-1]} for b, v in secs.items()}}}
    (M.HERE / "v11.json").write_text(json.dumps(out, indent=1) + "\n")
    print(json.dumps({"six": out["six"], "seconds": out["seconds"]}), *(f"\n{g} {b} {json.dumps(v[b])}" for g, v in r.items() for b in v))
