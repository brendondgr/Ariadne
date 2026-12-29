"""Reads C6 and C7 against the limits of PROTOCOL.md. Of private-1 only counts are printed. Usage: python <this file> c6|c7 OUT [metrics.json]"""
import json
import re
import sqlite3
import sys
from collections import defaultdict
from pathlib import Path

from common import BACKENDS, DATA, OUT, too_long
import kitchen


def look(folder: Path, b: str, q: str) -> dict:
    """What the run log says, beside the row."""
    db = sqlite3.connect(f"file:{folder}/loop-{b}/{q}.sqlite?mode=ro", uri=True)
    ev = [(t, json.loads(p)) for t, p in db.execute("select type, payload from events order by seq")]
    env = next((p for t, p in reversed(ev) if t == "envelope"), {})
    return {"env": env, "wide_error": any(t == "tool_result" and "bad parameter count" in json.dumps(p) for t, p in ev),
            "largest": max((len(json.dumps(p.get("content"), ensure_ascii=False)) for t, p in ev if t == "tool_result"), default=0)}


def rounds(out: str) -> list[tuple[str, int, Path, dict]]:
    return [(d.name.rsplit("-", 1)[0], int(d.name.rsplit("-", 1)[1]), d, json.loads((d / "rows.json").read_text())) for d in sorted((OUT / out).iterdir())]


def c6(out: str) -> dict:
    g = kitchen.build()
    qs = {q["id"]: q for q in kitchen.questions(g)}
    src = {e["eid"]: e["properties"] for e in g["entities"]}
    named = {(n := json.loads(line))["name"]: n["id"] for line in open(DATA / "graphs/kitchen/canonical/nodes.jsonl")}
    ids = {e["eid"]: named[e["name"]] for e in g["entities"]}
    R, m = defaultdict(list), {"arms": {}, "long_answers": []}
    for arm, n, d, f in rounds(out):
        for r in f["rows"]:
            q, x = qs[r["case_id"]], look(d, r["backend"], r["case_id"])
            env, ans = x["env"], x["env"].get("answer") or {}
            notes = [k for k in env.get("notices") or [] if k["code"] == "shortened"]
            said = re.split(r"\n\n(?:Only the start of some|A look at )", ans.get("text") or "")[0]       # the sentence was reworded for F11
            vals = {(v["id"], v["property"]): v["value"] for v in ans.get("values") or []}
            o = {"status": env.get("status"), "size_error": too_long(str(env.get("reason") or "")), "wide_error": x["wide_error"], "notice": bool(notes), "largest": x["largest"]}
            if q["asks"] == "short":
                o["right"] = env.get("status") == "answered" and (vals.get((ids[q["entity"]], q["property"])) == q["gold"]
                                                                  or bool(re.search(rf"\b{q['gold']}\b", said)))
            elif q["asks"] == "link":
                o["right"] = env.get("status") == "answered" and {i for s in ans.get("sets") or [] for i in s["ids"]} == {ids[i] for i in q["gold"]}
            else:
                v = vals.get((ids[q["entity"]], q["property"]))
                o["states_the_value"], o["whole"] = v is not None, v is None or v == src[q["entity"]][q["property"]]
                m["long_answers"].append({"arm": arm, "round": n, "database": r["backend"], "question": q["id"], "status": env.get("status"),
                                          "said": said[:1500] or None, "reason": str(env.get("reason") or "")[:600] or None, "notice": bool(notes)})
            R[arm, r["backend"], q["id"]].append(o)
    for arm in sorted({k[0] for k in R}, reverse=True):
        rs = {k[1:]: v for k, v in R.items() if k[0] == arm}
        every = [o for v in rs.values() for o in v]
        short = {k: v for k, v in rs.items() if qs[k[1]]["asks"] != "long"}
        long = [o for k, v in rs.items() if qs[k[1]]["asks"] == "long" for o in v]
        m["arms"][arm] = {"runs": len(every), "largest result of any call, characters": max(o["largest"] for o in every), "ended in the size error": sum(o["size_error"] for o in every), "met the 254-name error": sum(o["wide_error"] for o in every),
                          "pairs about short values and links": len(short), "of them right in most runs": sum(sum(o["right"] for o in v) * 2 > len(v) for v in short.values()),
                          "right runs of them": f"{sum(o['right'] for v in short.values() for o in v)} of {sum(map(len, short.values()))}",
                          "runs about the long value": len(long), "of them with the notice": sum(o["notice"] for o in long),
                          "of them that state the value": sum(o["states_the_value"] for o in long), "stated but not whole": sum(not o["whole"] for o in long),
                          "each question, right of 3": {f"{b} {q}": sum(o["right"] for o in v) for (b, q), v in sorted(short.items())}}
    a = m["arms"]["new"]
    m["limits"] = {} if len(m["arms"]) == 1 else {"no run ends in one of the two errors": a["ended in the size error"] + a["met the 254-name error"] == 0,
                   "at least 11 of the 12 pairs right in most runs": a["of them right in most runs"] >= 11,
                   "all runs about the long value carry the notice": a["of them with the notice"] == a["runs about the long value"],
                   "none denies what it did not read": "read by hand"}
    return m


def c7(out: str) -> dict:
    why = {(b, q): w for b, q, w in json.loads((OUT / "c7.json").read_text())["pairs"]}
    d0 = DATA / "reports/private-1"
    from scripts.era2_step11 import score_run
    from utils.graph_loader.protocol import probes as P
    import tempfile

    qs = [q for f in ("probes", "probes.harder") for q in json.loads((d0 / f"{f}.json").read_text())]
    items = {i["id"]: i for i in P.items_of(qs, "private-1")}
    right, errors, wide, runs, status = defaultdict(list), 0, 0, 0, defaultdict(int)
    for _, _, d, f in rounds(out):
        for b in BACKENDS:
            rows = [r for r in f["rows"] if r["backend"] == b]
            with tempfile.TemporaryDirectory() as t:
                (Path(t) / "r.json").write_text(json.dumps({"meta": {}, "rows": [r for r in rows if why[b, r["case_id"]] == "right"]}))
                said = {x["case_id"]: x["outcome"] for x in score_run(Path(t) / "r.json", items)["per_question"]}
            for r in rows:
                x = look(d, b, r["case_id"])
                runs, errors, wide = runs + 1, errors + too_long(str(x["env"].get("reason") or "")), wide + x["wide_error"]
                status[f"{why[b, r['case_id']]}: {x['env'].get('status')}"] += 1
                if why[b, r["case_id"]] == "right":
                    right[b, r["case_id"]].append(said[r["case_id"]] in ("right", "right_exit"))
    m = {"runs": runs, "ended in the size error": errors, "met the 254-name error": wide, "status by group": dict(status),
         "questions that were right": len(right), "still right in most runs": sum(sum(v) * 2 > len(v) for v in right.values()),
         "right runs": f"{sum(map(sum, right.values()))} of {sum(map(len, right.values()))}"}
    m["limits"] = {"no size error": errors == 0, "each question that was right is right in most runs": m["still right in most runs"] == len(right)}
    return m


if __name__ == "__main__":
    what, out = sys.argv[1:3]
    m = {"c6": c6, "c6-long": c6, "c7": c7}[what](out)
    f = [x[3] for x in rounds(out)]
    m |= {"commit": sorted({x["code"]["commit"] for x in f}), "model": sorted({x["model"] for x in f}), "asked_again_after_a_lost_server": sum(x["asked_again"] for x in f)}
    print(json.dumps(m, indent=1, ensure_ascii=False))
    if len(sys.argv) > 3:
        p = Path(sys.argv[3])
        p.write_text(json.dumps((json.loads(p.read_text()) if p.exists() else {}) | {what: m}, indent=1, ensure_ascii=False) + "\n")
