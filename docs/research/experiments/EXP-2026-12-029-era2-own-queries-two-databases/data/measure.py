"""Every figure of this experiment, from the scores of the run. Writes metrics.json and ../tables/tab-four-ways.md.

    UV_NO_SYNC=1 uv run python <this file>

The scores come from the scorer frozen before the run (tag era2-step-15-four-ways-freeze). The files hold sealed material and are not in git;
this writes counts only.
"""
import json
import sys
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[4]
sys.path.insert(0, str(ROOT))
from utils.study.score import difference, summary  # noqa: E402

RUNS = ROOT / "logs/step15"
READ = Path.home() / ".local/share/ariadne-study/arms"
WAYS = {"A": "free-two-engines", "B": "two-engines", "C": "free-one-database", "D": "one-database"}
PAIRS = (("B", "A"), ("B", "D"), ("D", "C"), ("A", "C"))
SHARES = ("right in all", "exact", "confidently_wrong")
KEEP = ("runs", "outcomes", "right", "exact", "confidently_wrong", "answered", "exact_of_answered", "right_not_in_graph", "steps", "tokens", "seconds")


def load(p):
    return json.loads(p.read_text())


def short(x):
    if isinstance(x, dict):
        return {k: short(v) for k, v in x.items() if k not in ("differ", "drawn", "left_out")}
    return round(x, 6) if isinstance(x, float) else x


def part(t):
    """One table of the scorer: the four ways and the four differences."""
    d = {(x["a"], x["b"], x["measure"]): x for x in t["differences"]}
    return {"ways": {k: short({m: t["ways"][w][m] for m in KEEP}) for k, w in WAYS.items()},
            "differences": {f"{a} minus {b}": {m: [round(d[WAYS[a], WAYS[b], m][v], 6) for v in ("difference", "low", "high")] for m in SHARES} for a, b in PAIRS}}


def both(lenient, strict):
    return {"lenient": part(lenient), "strict": part(strict)}


def run():
    s = load(RUNS / "four/scores.json")
    scored, after = s["scored"], s["after_second_reading"]
    assert s["final"] and not after["unread"]
    # the table on file, worked out once more from the single runs
    again = difference(scored, WAYS["B"], WAYS["A"], "right in all")
    assert all(again[k] == s["main"]["needed"][k] for k in ("difference", "low", "high"))
    assert all(summary(scored, w)["outcomes"] == s["main"]["ways"][w]["outcomes"] for w in WAYS.values())
    right = Counter((x["way"], x["id"]) for x in scored if x["outcome"] in ("exact", "right_refusal"))
    gap = [right[WAYS["B"], i] - right[WAYS["A"], i] for i in {x["id"] for x in scored}]
    with (RUNS / "four/rows.jsonl").open() as fh:
        rows = [json.loads(x) for x in fh]
    twice = [r for r in rows if r["try"] == 2]
    lost = [r for r in rows if r["try"] == 1 and any((r["way"], r["repeat"], r["id"]) == (t["way"], t["repeat"], t["id"]) for t in twice)]
    slow = max(rows, key=lambda r: r["seconds"] or 0)
    others = sorted(r["at"] for r in rows if r["try"] == 1 and r is not slow)
    small = load(RUNS / "four1/scores.json")
    return {
        "runs": {"counted": len(scored), "questions": len({x["id"] for x in scored}), "expected": dict(Counter({x["id"]: x["expected_exit"] for x in scored}.values())),
                 "repeated once": len(twice), "way of the repeated run": [k for k, w in WAYS.items() for t in twice if t["way"] == w], "lost after that": sum(x["outcome"] == "lost" for x in scored),
                 "longest run, seconds": slow["seconds"], "the longest run is the one that was repeated": slow in lost, "second longest run, seconds": sorted(r["seconds"] or 0 for r in rows)[-2],
                 "minutes from the last other run to the end of the longest": round((slow["at"] - others[-1]) / 60, 1)},
        "mark": {"asked": "B minus A, right in all, lenient, low end above 0, before and after the second reading",
                 "as scored": short(s["main"]["needed"]), "after the second reading": short(after["needed"]), "met": s["main"]["needed"]["holds"] and after["needed"]["holds"],
                 "strict, as scored": short(s["strict"]["needed"]), "strict, after the second reading": short(after["strict"]["needed"])},
        "questions on which B has more right repeats than A, as many, fewer": [sum(g > 0 for g in gap), sum(g == 0 for g in gap), sum(g < 0 for g in gap)],
        "first reading": dict(Counter(load(READ / "four-v1.json").values())),
        "second reading": {"misses read": sum(sum(v.values()) for v in after["verdicts"].values()), "verdicts": {k: after["verdicts"][w] for k, w in WAYS.items()},
                           "exact controls": {k: after["controls"][w] for k, w in WAYS.items()}},
        "as scored": both(s["main"], s["strict"]), "after the second reading": both(after, after["strict"]),
        **{f"asked by {k}": {"questions": v["questions"], "as scored": both(*(v["by_the_rule"][r] for r in ("lenient", "strict"))),
                             "after the second reading": both(*(v["after_second_reading"][r] for r in ("lenient", "strict")))} for k, v in s["asked_by"].items()},
        "exact by kind of answer": {t: {k: short({m: v[w][m] for m in ("runs", "exact")}) for k, w in WAYS.items()} for t, v in s["by_answer_type"].items()},
        "tokens and seconds between": {f"{a} minus {b}": {x["measure"]: [x["difference"], x["low"], x["high"]] for x in s["seconds_between"] if (x["a"], x["b"]) == (WAYS[a], WAYS[b])} for a, b in PAIRS},
        "small try, no result": {"runs": len(small["scored"]), "questions": len({x["id"] for x in small["scored"]}),
                                 "outcomes": {k: dict(Counter(x["outcome"] for x in small["scored"] if x["way"] == w)) for k, w in WAYS.items()}}}


def table(m):
    pct, pts = (lambda x: f"{100 * x:.1f}%"), (lambda d: "{:+.1f} ({:+.1f} to {:+.1f})".format(*(100 * x + 0.0 for x in d)))
    groups = {f"{g}, {when}": t[when] for g, t in (("all 60", m), ("by name", m["asked by name"]), ("by code", m["asked by code"])) for when in ("as scored", "after the second reading")}
    out = ["<!-- generated by data/measure.py -->", "", "| Questions | Rule | Way | Right in all | Exact | Confidently wrong |", "|---|---|---|---|---|---|"]
    out += [f"| {g} | {r} | {w} | {pct(v['right'])} | {pct(v['exact'])} | {pct(v['confidently_wrong'])} |" for g, two in groups.items() for r, t in two.items() for w, v in t["ways"].items()]
    out += ["", "Differences in points, with 95% intervals.", "", "| Questions | Rule | Ways | Right in all | Exact | Confidently wrong |", "|---|---|---|---|---|---|"]
    out += [f"| {g} | {r} | {p} | " + " | ".join(pts(d[s]) for s in SHARES) + " |" for g, two in groups.items() for r, t in two.items() for p, d in t["differences"].items()]
    (HERE.parent / "tables/tab-four-ways.md").write_text("\n".join(out) + "\n")


if __name__ == "__main__":
    m = run()
    (HERE / "metrics.json").write_text(json.dumps(m, indent=1) + "\n")
    table(m)
