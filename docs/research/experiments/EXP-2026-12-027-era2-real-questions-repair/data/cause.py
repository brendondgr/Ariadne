"""Why M3' came out as it did, without a model.  python <this file> OUT [FILE]

1. For every pair that turned: did any repair show the model anything in its wrong new replies? Read from the stored events.
2. How often would as many pairs turn if old and new were the same? The six replies of each pair are dealt out again at random, three to each arm (10,000 times, seed 20261229).
   Once with the blind reader's verdicts and once without, because the old code writes no text that a reader could call wrong when the steps are spent.
3. What the reader found in the closing texts of X12 and in the other replies, by severity (reader-classes.jsonl).
4. Of the answers to questions of the 101: how many cite only the entry that the question names (the words say "none", the form says "answered")?
"""
import json
import random
import sqlite3
import sys
from collections import defaultdict
from pathlib import Path

import read_live as R
from saved import OUT, questions

top = OUT / sys.argv[1]
MARKS = {"A": "not the entries", "B": '"in_texts"', "C": '"final": true'}


def spoke(p, arm, n):
    db = sqlite3.connect(f"file:{top / p[0] / f'{arm}-{n}' / p[1] / (p[2] + '.sqlite')}?mode=ro", uri=True)
    text = "\n".join(x for x, in db.execute("select payload from events")).replace('\\"', '"').replace('":true', '": true')
    return {k for k, v in MARKS.items() if v in text}


pairs = sorted(R.CH["silent"])
S = {p: [(R.silent(r), R.wrong(r)) for a in ("old", "new") for r in R.by[p, a].values()] for p in pairs}
kind = {p: next(iter(R.by[p, "old"].values()))["kind"] for p in pairs}
rows = {}
for f in top.glob("*/*/rows.json"):
    for r in json.loads(f.read_text())["rows"]:
        rows[f.parts[-3], r["backend"], r["case_id"], *f.parts[-2].rsplit("-", 1)] = r

out = defaultdict(dict)
for p in pairs:
    if sum(x[0] for x in S[p][:3]) > 1 and sum(x[1] for x in S[p][3:]) > 1:
        out["turned"]["|".join(p)] = {"kind": kind[p], "wrong of 3, old and new": [sum(x[1] for x in S[p][:3]), sum(x[1] for x in S[p][3:])],
                                      "repairs that spoke in the wrong new replies": [sorted(spoke(p, "new", n)) for n, r in sorted(R.by[p, "new"].items()) if R.wrong(r)]}


def share(ps, deal):
    held = turned = 0
    for p in ps:
        x = deal(S[p])
        if sum(v[0] for v in x[:3]) > 1:
            held += 1
            turned += sum(v[1] for v in x[3:]) > 1
    return turned, held


rnd = random.Random(20261229)
for name, ps in (("all", pairs), ("the 101", [p for p in pairs if kind[p] == "insufficient"])):
    t, h = share(ps, lambda v: v)
    sims = [share(ps, lambda v: rnd.sample(v, 6)) for _ in range(10000)]
    out["same code"][name] = {"seen": [t, h], "turned on average": round(sum(x for x, _ in sims) / 1e4, 2), "as many or more": round(sum(x >= t for x, _ in sims) / 1e4, 3),
                              "over 5%": round(sum(x > 0.05 * y for x, y in sims) / 1e4, 3)}
if (top / "reader-classes.jsonl").exists():
    key, c = json.loads((top / "reader-key.json").read_text()), defaultdict(int)
    cl = {x["n"]: x["class"] for x in map(json.loads, (top / "reader-classes.jsonl").read_text().splitlines())}
    for n, k in key.items():
        g, b, i, a, r = k.split("|")
        own = R.by[(g, b, i), a][int(r)]["own_words"]
        c[f"{a}, {'closing text' if own else 'other reply'}: {cl.get(int(n), 'ok')}"] += 1
    out["read"] = dict(sorted(c.items()))
for arm in ("old", "new"):
    c = defaultdict(int)
    for p in pairs:
        if kind[p] != "insufficient":
            continue
        q = questions(p[0])[p[2]][1]
        anchor = (q.get("card_gen") or {}).get("anchor")
        for n, r in R.by[p, arm].items():
            if r["outcome"] == "answered_when_nothing":
                ids = set(rows[(*p, arm, str(n))]["ids"] or [])
                c["answers"] += 1
                c["cite one entry" if len(ids) == 1 else "cite none" if not ids else "cite several"] += 1
                c["cite the asked entry only"] += bool(anchor) and ids == {anchor}
                c["no repair spoke"] += not spoke(p, arm, n)
    out["answers to the 101"][arm] = dict(c)
print("CAUSE", json.dumps(out, indent=1))
if len(sys.argv) > 2:
    Path(sys.argv[2]).write_text(json.dumps(out, indent=1) + "\n")
