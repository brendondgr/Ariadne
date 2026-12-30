"""Every count of the main run, the two-database test and the pass without the shortened-name rule. Writes metrics.json and ../tables/.

    UV_NO_SYNC=1 uv run python <this file>

The shares, differences, intervals and gates come from utils/study/score.py, the scorer that was frozen before the run.
"""
import json
import re
import sqlite3
from collections import Counter
from datetime import datetime
from itertools import combinations

from common import ARMS, CROSS, HERE, LAYOUTS, MAIN, RUNS, WAYS, by_code, lines, load, questions, write

from utils.study.score import LAYOUT_PAIRS, MEASURES, agreement, difference, gates, strictly, summary

MEASURES["right in all"] = lambda s: s["outcome"] in ("exact", "right_refusal")
KEEP = ("runs", "outcomes", "exact", "confidently_wrong", "confidently_wrong_no_overlap", "answered", "exact_of_answered", "wrong_not_in_graph",
        "right_not_in_graph", "steps", "tokens")
PAIRS = (("ariadne-neo4j", "free-cypher"), ("ariadne-gremlin", "free-gremlin"), ("ariadne-cypher", "free-cypher"), ("ariadne-cypher", "ariadne-neo4j"))


def short(x):
    if isinstance(x, float):
        return round(x, 6)
    if isinstance(x, dict):
        return {k: short(v) for k, v in x.items() if k not in ("differ", "drawn", "left_out")}
    return [short(v) for v in x] if isinstance(x, list | tuple) else x


def way(scored, w):
    s = summary(scored, w)
    return short({k: s[k] for k in KEEP} | {"right in all": sum(MEASURES["right in all"](x) for x in scored if x["way"] == w) / s["runs"]})


def table(scored, ways, pairs, gated=True):
    out = {"questions": len({s["id"] for s in scored}), "ways": {w: way(scored, w) for w in ways},
           "differences": [short(difference(scored, a, b, m)) for a, b in pairs for m in ("exact", "right in all", "confidently_wrong")]}
    return out | ({"gates": short(gates(scored))} if gated else {})


def both(scored, ways, pairs, gated=True):
    return {"lenient": table(scored, ways, pairs, gated), "strict": table([strictly(s) for s in scored], ways, pairs, gated)}


def repeats(scored, ways):
    """How often two repeats of one way on one question have the same outcome."""
    at = {(s["way"], s["id"], s["repeat"]): s["outcome"] for s in scored}
    out = {}
    for w in ways:
        same = [at[w, i, a] == at[w, i, b] for i in {i for v, i, _ in at if v == w} for a, b in combinations((1, 2, 3), 2)]
        out[w] = {"same": sum(same), "pairs": len(same), "share": round(sum(same) / len(same), 6)}
    return out


def verdicts(name):
    return dict(Counter(load(ARMS / name).values()))


def main_run():
    s = load(RUNS / "main/scores.json")
    scored, asked, rows = s["scored"], questions(MAIN), lines(RUNS / "main/rows.jsonl")
    lost = [r for r in rows if r["status"] == "error"]
    first, second = [r for r in rows if r["try"] == 1 and r["status"] != "error"], [r for r in rows if r["try"] == 2]
    span = lambda v: [datetime.fromtimestamp(f(r["at"] for r in v)).isoformat(" ", "minutes") for f in (min, max)]  # noqa: E731
    name = {i for i, q in asked.items() if not by_code(q)}
    # the reader's 19 "wrong" are the only verdicts that count against a way: what if all of them were right refusals?
    against = {k for k, v in load(ARMS / "main-verdicts-full.json").items() if v == "wrong"}
    kinder = [x | {"outcome": "right_refusal", "confident_error": False} if f"{x['way']}/{x['repeat']}/{x['id']}" in against else x for x in scored]
    out = {"runs": {"counted": len(scored), "rows on file": len(rows), "good in the first sitting": len(first), "lost and repeated once": len(lost),
                    "lost after that": sum(x["outcome"] == "lost" for x in scored), "first sitting, good runs from and to": span(first), "second sitting from and to": span(second),
                    "repeated by way": dict(Counter(r["way"] for r in second)), "longest run, seconds": max(r["seconds"] or 0 for r in rows)},
           "questions": {d: {"all": len(q), "by name": sum(i in name for i in q), "expected": dict(Counter(asked[i]["expected_exit"] for i in q)),
                             "facts": len({json.dumps(asked[i].get("fact"), sort_keys=True) if asked[i].get("fact") else i for i in q})}
                         for d in dict.fromkeys(q["dataset"] for q in asked.values()) if (q := [i for i, x in asked.items() if x["dataset"] == d])},
           "blind reading": verdicts("main-verdicts-full.json"),
           "all": both(scored, WAYS, PAIRS),
           "G1 if the reader's wrong refusals were all right": short(gates(kinder)["G1"]),
           "by name": both([x for x in scored if x["id"] in name], WAYS, PAIRS), "by code": both([x for x in scored if x["id"] not in name], WAYS, PAIRS),
           "by graph": {d: both([x for x in scored if x["dataset"] == d], WAYS, PAIRS[:2]) for d in dict.fromkeys(x["dataset"] for x in scored)},
           "by kind of question": {g: {w: short({k: v[k] for k in ("runs", "exact", "confidently_wrong")}) for w, v in ways.items()} for g, ways in s["by_group"].items()},
           "same outcome in two repeats of one way": repeats(scored, WAYS),
           "free ways, same outcome on both databases": short(agreement(scored, "free-cypher", "free-gremlin")),
           "only if all three repeats agree": {"ways": {w: short({k: v[k] for k in ("runs", *KEEP[2:7])}) for w, v in s["only_if_all_agree"]["ways"].items()},
                                               "G1": short(s["only_if_all_agree"]["gates"]["G1"])},
           "V11": {"replies it changed": len(s["v11_changed"]), "questions": len({x["id"] for x in s["v11_changed"]}),
                   "outcomes it changed": sum(x["with"] != x["without"] for x in s["v11_changed"])}}
    # the scorer's own tables, read once more: they must be the same
    assert all(abs(s["main"]["gates"][g]["difference"] - out["all"]["lenient"]["gates"][g]["difference"]) < 1e-5 for g in ("G1", "G2", "G3"))
    return out


def two_databases():
    s = load(RUNS / "cross/scores.json")
    scored, asked = s["scored"], questions(CROSS)
    name = {i for i, q in asked.items() if not by_code(q)}
    rows = lines(RUNS / "cross/rows.jsonl")
    return {"runs": {"counted": len(scored), "lost and repeated once": sum(r["try"] == 2 for r in rows)},
            "questions": {"all": len(asked), "by name": len(name), "expected": dict(Counter(q["expected_exit"] for q in asked.values()))},
            "blind reading": verdicts("cross-verdicts.json"),
            "all": both(scored, LAYOUTS, LAYOUT_PAIRS, gated=False),
            "by name": both([x for x in scored if x["id"] in name], LAYOUTS, LAYOUT_PAIRS, gated=False)["lenient"],
            "by code": both([x for x in scored if x["id"] not in name], LAYOUTS, LAYOUT_PAIRS, gated=False)["lenient"],
            "same outcome in two repeats of one layout": repeats(scored, LAYOUTS),
            "seconds by links of the starting entry": [{k: x[k] for k in ("links", "way", "questions", "runs", "seconds", "tool_seconds")} for x in s["by_links"]],
            "seconds between": [short(x) for x in s["seconds_between"]]}


def shortened_names():
    """In which runs of Ariadne the rule L12 spoke, from the runs' logs, and the same runs with the rule off."""
    hit = Counter()
    read = 0
    last = {(r["way"], r["id"], r["repeat"]): r["try"] for r in lines(RUNS / "main/rows.jsonl")}
    found = {(w, i, n): i for w, i, n in last}
    logs = {(w, re.sub(r"\W", "_", i), n, t): found[w, i, n] for (w, i, n), t in last.items()}
    for f in (RUNS / "main/logs").glob("ariadne-*/**/*.sqlite"):
        m = re.fullmatch(r"(.+)\.r(\d)\.t(\d)", f.stem)
        k = (f.parent.name, m[1], int(m[2]), int(m[3]))
        if k not in logs:
            continue                                                # a lost try that was repeated
        read += 1
        with sqlite3.connect(f"file:{f}?mode=ro", uri=True) as db:
            if any('"L12"' in p for (p,) in db.execute("select payload from events where type='tool_result'")):
                hit[logs[k]] += 1
    on = [x["outcome"] for x in load(RUNS / "main/scores.json")["scored"] if x["id"] in hit and x["way"].startswith("ariadne")]
    said = load(ARMS / "shortname-verdicts.json")
    unread = load(RUNS / "shortname-off/scores.json")["scored"]
    off = [said[f"{x['way']}/{x['repeat']}/{x['id']}"] if x["outcome"] == "needs_reading" else x["outcome"] for x in unread]
    return {"runs of Ariadne whose log was read": read, "questions it acted on": len(hit), "runs it acted in": sum(hit.values()),
            "outcomes of these runs": dict(Counter(on)), "with the rule off, blind reading": dict(Counter(said.values())),
            "outcomes with the rule off": dict(Counter(off))}


def pct(x):
    return f"{100 * x:.1f}%"


def points(d):
    return f"{100 * d['difference']:+.1f} ({100 * d['low']:+.1f} to {100 * d['high']:+.1f})"


def tables(m):
    out = ["<!-- generated by data/measure.py -->", "", "| Group | Rule | Way | Exact | Right in all | Confidently wrong | Exact of answered |", "|---|---|---|---|---|---|---|"]
    groups = {"all 362": m["main"]["all"], "by name": m["main"]["by name"], "by code": m["main"]["by code"], **m["main"]["by graph"]}
    for g, two in groups.items():
        for rule, t in two.items():
            out += [f"| {g} | {rule} | {w} | {pct(v['exact'])} | {pct(v['right in all'])} | {pct(v['confidently_wrong'])} | {pct(v['exact_of_answered'])} |" for w, v in t["ways"].items()]
    out += ["", "| Group | Rule | G1, points | G2, points | G3, points | G4, share | G5, Neo4j and Gremlin |", "|---|---|---|---|---|---|---|"]
    for g, two in groups.items():
        for rule, t in two.items():
            x = t["gates"]
            out.append(f"| {g} | {rule} | {points(x['G1'])} | {points(x['G2'])} | {points(x['G3'])} | {pct(x['G4']['share'])} | {' and '.join(map(pct, x['G5']['shares'].values()))} |")
    (HERE.parent / "tables/tab-main-run.md").write_text("\n".join(out) + "\n")
    out = ["<!-- generated by data/measure.py -->", "", "| Group | Rule | Layout | Exact | Right in all | Confidently wrong |", "|---|---|---|---|---|---|"]
    c = m["cross"]
    for g, rule, t in (("all 60", "lenient", c["all"]["lenient"]), ("all 60", "strict", c["all"]["strict"]), ("by name", "lenient", c["by name"]), ("by code", "lenient", c["by code"])):
        out += [f"| {g} | {rule} | {w} | {pct(v['exact'])} | {pct(v['right in all'])} | {pct(v['confidently_wrong'])} |" for w, v in t["ways"].items()]
    out += ["", "| Links | Layout | Questions | Median seconds | Mean seconds |", "|---|---|---|---|---|"]
    out += [f"| {x['links']} | {x['way']} | {x['questions']} | {x['seconds']['median']:.1f} | {x['seconds']['mean']:.1f} |" for x in c["seconds by links of the starting entry"]]
    (HERE.parent / "tables/tab-two-databases.md").write_text("\n".join(out) + "\n")


if __name__ == "__main__":
    m = {"main": main_run(), "cross": two_databases(), "shortened names": shortened_names()}
    write("metrics.json", m)
    tables(m)
