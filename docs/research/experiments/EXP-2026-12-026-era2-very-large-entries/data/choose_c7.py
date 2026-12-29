"""Which questions of private-1 C7 asks: the two that ended in the size error, and every pair of question and database whose saved run read an
entry above 20,000 characters and ended right in most of its runs. Writes ids to a file that is not in git; prints counts."""
import glob
import json
import sqlite3
from collections import Counter, defaultdict
from pathlib import Path

import common as C

runs, large = defaultdict(list), set()
for base in ("data-new-graphs/reports/private-1/", *sorted(glob.glob("data-new-graphs/shortname/full/private-1/*/"))):
    if "/off-" in base:             # the code without rule L12 is not today's
        continue
    for b in C.BACKENDS:
        said = {}
        for f in ("scored", "harder.scored", "described.scored", "beyond"):
            if not Path(path := f"{base}loop-{b}.{f}.json").exists():       # the test of L12 asked no question of this line
                continue
            j = json.load(open(path))
            for x in j["per_question"] if isinstance(j, dict) else j:
                said[x["case_id"]] = x.get("outcome") or x.get("verdict")
        for f in glob.glob(f"{base}loop-{b}/*.sqlite"):
            q = f.split("/")[-1][:-7]
            for (p,) in sqlite3.connect(f"file:{f}?mode=ro", uri=True).execute("select payload from events where type='tool_result'"):
                c = json.loads(p).get("content")
                if isinstance(c, dict) and c.get("kind") == "entity" and C.tools._size(c["properties"]) > C.tools.ENTITY_CHARS:
                    large.add((b, q))
            if q in said:
                runs[b, q].append(said[q])
pairs = []
for k in sorted(large):
    v = runs[k]
    if "open" in v:
        pairs.append([*k, "error"])
    elif sum(x in ("right", "right_exit") for x in v) * 2 > len(v):
        pairs.append([*k, "right"])
C.OUT.mkdir(parents=True, exist_ok=True)
(C.OUT / "c7.json").write_text(json.dumps({"pairs": pairs}))
print(len(large), "pairs read a large entry; chosen:", dict(Counter(f"{b} {w}" for b, _, w in pairs)))
