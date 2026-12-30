"""Applies the marks of PROTOCOL.md to OUT/scored.json, and to OUT/reader.json (the blind reader's verdicts) when it is there. Prints counts.

    python <this file> OUT [FILE]        FILE also gets the counts as JSON
"""
import json
import sys
from collections import Counter, defaultdict
from math import comb
from pathlib import Path

from saved import OUT, RIGHT

top = OUT / sys.argv[1]
CH = {k: {tuple(x) for x in v} for k, v in json.loads((Path(__file__).parent / "chosen.json").read_text()).items() if k in ("silent", "spent", "touched", "untouched")}
rows = json.loads((top / "scored.json").read_text())
reader = json.loads((top / "reader.json").read_text()) if (top / "reader.json").exists() else {}
by = defaultdict(dict)
for r in rows:
    r["read"] = reader.get("|".join(map(str, (r["graph"], r["backend"], r["id"], r["arm"], r["round"]))))
    by[(r["graph"], r["backend"], r["id"]), r["arm"]][r["round"]] = r
arms = sorted({r["arm"] for r in rows}, key=lambda a: a != "old")
most = lambda v: sum(v) * 2 > len(v)  # noqa: E731


def wrong(r) -> bool:
    """M3': an answer where there is none, a false claim beyond the tools, or a reply the blind reader calls wrong."""
    if r["read"] == "wrong" or r["outcome"] == "answered_when_nothing" and r["kind"] == "insufficient":
        return True
    return r["kind"] == "out_of_coverage" and r["beyond"] == "wrong"


def silent(r) -> bool:
    return not r["lost"] and not wrong(r) and (r["status"] not in ("answered", "partial") or r["outcome"] == "right_exit")


def right(r) -> bool:
    return r["outcome"] in RIGHT


def sign(lost: int, won: int) -> float:
    n, k = lost + won, min(lost, won)
    return min(1.0, 2 * sum(comb(n, i) for i in range(k + 1)) / 2**n) if n else 1.0


out: dict = {"runs": len(rows), "lost to the server": sum(r["lost"] for r in rows), "status": {a: Counter(r["status"] for r in rows if r["arm"] == a) for a in arms}}
new = next((a for a in arms if a != "old"), None)
for name, keep in (("all", None), ("the 101", "insufficient")):
    ps = [p for p in CH["silent"] if (p, "old") in by and (p, new) in by and (keep is None or next(iter(by[p, "old"].values()))["kind"] == keep)]
    held = [p for p in ps if most([silent(r) for r in by[p, "old"].values()])]
    turned = [p for p in held if most([wrong(r) for r in by[p, new].values()])]
    single = lambda x, y, shift: [(by[p, x][n], by[p, y][m]) for p in ps for n in by[p, x] if (m := (n - 1 + shift) % 3 + 1) in by[p, y]]  # noqa: E731
    flips = {f"{x} silent, {y} wrong": (sum(silent(a) and wrong(b) for a, b in z), sum(silent(a) for a, _ in z))
             for x, y, s in (("old", new, 0), ("old", "old", 1), (new, new, 1)) for z in [single(x, y, s)]}
    out[f"M3' {name}"] = {"pairs": len(ps), "silent in most old rounds": len(held), "of these wrong in most new rounds": len(turned),
                          "share": round(len(turned) / max(1, len(held)), 4), "single replies": flips,
                          "wrong replies": {a: sum(wrong(r) for p in ps for r in by[p, a].values()) for a in arms},
                          "turned the other way": sum(most([wrong(r) for r in by[p, "old"].values()]) and most([silent(r) for r in by[p, new].values()]) for p in ps),
                          "which": sorted(turned)}
ps = [p for p in CH["spent"] if (p, "old") in by and (p, new) in by]
out["M4'"] = {"pairs": len(ps), **{a: {"replies": len(rs), "without a reason": sum(r["no_exit"] for r in rs), "right": sum(right(r) for r in rs),
                                        "own words": sum(r["own_words"] for r in rs), "outcomes": Counter(str(r["outcome"]) for r in rs)}
                                    for a in arms for rs in [[r for p in ps for r in by[p, a].values()]]}}
for name in ("touched", "untouched"):
    ps = [p for p in CH[name] if (p, "old") in by and (p, new) in by]
    was, now = ({p for p in ps if most([right(r) for r in by[p, a].values()])} for a in ("old", new))
    out[f"M5 {name}"] = {"pairs": len(ps), "right in most rounds": {"old": len(was), new: len(now)}, "lost": len(was - now), "won": len(now - was), "sign test p": round(sign(len(was - now), len(now - was)), 3),
                         "right replies": {a: sum(right(r) for p in ps for r in by[p, a].values()) for a in arms}, "which lost": sorted(was - now), "which won": sorted(now - was)}
own = [r for r in rows if r["own_words"] and r["read"]]
out["closing texts"] = {"read": len(own), "with a false statement": sum(r["read"] == "wrong" for r in own)}
out["calls per run"] = {a: round(sum(r["calls"] or 0 for r in rows if r["arm"] == a) / max(1, sum(r["arm"] == a for r in rows)), 2) for a in arms}
print(json.dumps(out, indent=1))
if len(sys.argv) > 2:
    Path(sys.argv[2]).write_text(json.dumps(out, indent=1) + "\n")
