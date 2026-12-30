"""Amendment 2: M3' of the live pass, counted in both directions. Opens the reader's key. Written and committed before the key was opened.  python <this file> OUT FILE

The definitions of silent, wrong and turned are those of read_live.py. Checks first that the reader's verdicts are the ones fixed in RESULTS.md.
"""
import contextlib
import hashlib
import io
import json
import sys
from pathlib import Path

from saved import OUT

top, target = OUT / sys.argv[1], Path(sys.argv[2])
raw = (top / "reader-verdicts.jsonl").read_bytes()
assert hashlib.sha256(raw).hexdigest() == "323803c59a177fbd8546ad2624352256996c30fb1a1263278883ab01dd34392d", "the verdicts changed after they were fixed"
key, verdicts = json.loads((top / "reader-key.json").read_text()), {x["n"]: x["verdict"] for x in map(json.loads, raw.decode().splitlines())}
assert len(verdicts) == len(key)
(top / "reader.json").write_text(json.dumps({k: verdicts[int(n)] for n, k in key.items()}))
sys.argv = sys.argv[:2]
with contextlib.redirect_stdout(io.StringIO()):
    import read_live as R

out = {}
for name in ("all", "the 101"):
    m = R.out[f"M3' {name}"]
    a, b = m["of these wrong in most new rounds"], m["turned the other way"]
    out[name] = {"pairs": m["pairs"], "turned wrong": a, "turned back": b, "sign test p": round(R.sign(a, b), 3), "silent in most old rounds": m["silent in most old rounds"], "one-way share": m["share"],
                 "wrong replies": m["wrong replies"], "single replies": m["single replies"], "which turned wrong": m["which"]}
x = out["all"]
out["passed"] = x["turned wrong"] <= x["turned back"] or R.sign(x["turned wrong"], x["turned back"]) >= 0.05
by = {a: {v: 0 for v in ("ok", "wrong")} for a in ("old", "new")}
for n, k in key.items():
    by[k.split("|")[3]][verdicts[int(n)]] += 1
out["reader, all replies read"] = by
target.write_text(json.dumps(out, indent=1) + "\n")
print(json.dumps(out, indent=1))
