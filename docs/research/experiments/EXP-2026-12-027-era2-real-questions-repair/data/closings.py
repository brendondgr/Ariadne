"""Amendment 2, checks 2 and 3: are the closing replies of the live runs of OUT closed as X12 says?  python <this file> OUT [FILE]

Also M4' and the runs lost to the server. It computes and prints nothing about M3'.
"""
import json
import sqlite3
import sys
from collections import Counter
from pathlib import Path

from recount import is_closing, model_words, problems
from saved import OUT, RIGHT
from utils.agent.contracts import AnswerEnvelope
from utils.agent.log import RunLog

top = OUT / sys.argv[1]
CH = {tuple(x) for x in json.loads((Path(__file__).parent / "chosen.json").read_text())["spent"]}
rows = json.loads((top / "scored.json").read_text())
seen: Counter = Counter()
for r in rows:
    name = r["id"].replace("-", "_") if r["backend"] == "live" else r["id"]
    path = top / r["graph"] / f"{r['arm']}-{r['round']}" / r["backend"] / f"{name}.sqlite"
    assert sqlite3.connect(f"file:{path}?mode=ro", uri=True).execute("select count(*) from runs").fetchone()[0] >= 1
    log = RunLog(path, commit="read")
    for run in log.runs():
        events = log.events(run["id"])
        calls = [e for e in events if e.type == "model_call"]
        kept = any(e.type == "unchecked_text" for e in events)
        if r["arm"] == "old":
            seen["old runs with an unchecked_text event"] += kept
            continue
        closing = bool(calls) and is_closing(calls[-1].payload)
        seen["closing replies"] += closing
        seen["an unchecked_text event without a closing reply"] += kept and not closing
        seen["a closing reply that was not taken"] += any(is_closing(c.payload) for c in calls[:-1])
        if closing:
            env = AnswerEnvelope.model_validate(events[-1].payload if events[-1].type == "envelope" else next(e.payload for e in reversed(events) if e.type == "envelope"))
            for b in problems(env, events):
                seen[b] += 1
            told = " ".join(model_words(calls[-1].payload).split())
            tail = told.split(".", 1)[-1].strip()                       # what follows the fixed first sentence
            seen["the model's words are in the envelope"] += len(tail) > 20 and tail[:60] in " ".join(json.dumps(env.model_dump(mode="json"), ensure_ascii=False).split())
    log.close()
out: dict = {"runs": len(rows), "lost to the server": sum(r["lost"] for r in rows), "check 1": dict(seen), "M4'": {}}
for arm in ("old", "new"):
    rs = [r for r in rows if r["arm"] == arm and (r["graph"], r["backend"], r["id"]) in CH]
    out["M4'"][arm] = {"replies": len(rs), "without a reason": sum(r["no_exit"] for r in rs), "right": sum(r["outcome"] in RIGHT for r in rs)}
print(json.dumps(out, indent=1))
if len(sys.argv) > 2:
    Path(sys.argv[2]).write_text(json.dumps(out, indent=1) + "\n")
