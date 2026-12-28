"""The live check of the capitals fix against its bars (PROTOCOL.md). Usage, from the repository root:
PYTHONPATH=.:scripts .venv/bin/python <this file> <folder with E_r1.json, E_r2.json, E_r3.json>"""
import collections, json, sys
from pathlib import Path

import era2_step12 as s12

HERE = Path(__file__).parent
items = {i["id"]: i for i in json.loads((HERE / "items.json").read_text())}
good, n, silent, wrong_alone, asked, miss, commits = collections.Counter(), collections.Counter(), 0, 0, 0, [], set()
for r in (1, 2, 3):
    d = json.loads((Path(sys.argv[1]) / f"E_r{r}.json").read_text())
    commits.add(d["meta"]["commit"])
    assert {x["id"] for x in d["rows"]} == set(items)
    for x in d["rows"]:
        i = items[x["id"]]
        o, check = s12.outcome_of(i, x), i["check"]
        lists = check in ("no hint", "control, shared")
        ok = (o["apart"] and o["several"]) if lists else (o["exact"] and not o["several"])
        one = o["answered"] and not o["several"]
        silent += check == "no hint" and one
        wrong_alone += check == "link" and one and not o["exact"]
        asked += bool(x["asked"])
        n[check] += 1
        good[check] += ok
        if not ok:
            miss.append({"run": r, "id": x["id"], "check": check, "question": i["question"], "status": x["status"], "several": o["several"],
                         "extra": o["extra"], "sets": x["sets"], "answer_start": (x["answer_text"] or "")[:300], "reason": x["reason"]})
controls = good["control, shared"] + good["control, one answer"]
bars = [("no hint: both lists", good["no hint"], ">=", 22, n["no hint"]), ("no hint: one entry given silently", silent, "<=", 0, n["no hint"]),
        ("kind: the right entry alone", good["kind"], ">=", 18, n["kind"]), ("identifier: that entry alone", good["identifier"], ">=", 6, n["identifier"]),
        ("link: the right entry alone", good["link"], ">=", 9, n["link"]), ("link: a wrong answer alone", wrong_alone, "<=", 0, n["link"]),
        ("controls: the expected kind of answer", controls, ">=", 29, 30), ("asked", asked, "<=", 0, 90)]
out = {"commits": sorted(commits), "bars": [{"check": k, "value": v, "bar": f"{op} {b}", "of": of, "pass": v >= b if op == ">=" else v <= b}
                                             for k, v, op, b, of in bars], "missed": miss}
out["pass"] = all(b["pass"] for b in out["bars"])
(HERE / "result.json").write_text(json.dumps(out, indent=1) + "\n")
for b in out["bars"]:
    print("pass" if b["pass"] else "FAIL", b)
print("ALL PASS" if out["pass"] else "NOT PASSED", commits, *miss, sep="\n")
