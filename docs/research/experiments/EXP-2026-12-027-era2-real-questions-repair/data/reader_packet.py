"""The replies one blind reader reads. No arm, round or outcome is shown; the key stays apart.  python <this file> OUT
Read: every reply of the silent and spent pairs in which the model says itself that it has no full answer, every answer beyond the tools that the fixed rule left open,
and, mixed in so that the heading gives nothing away, as many other replies without an answer from the same pairs, both arms (seed 20261229)."""
import json
import random
import sys
from pathlib import Path

from saved import OUT, questions

SAFE = "--safe" in sys.argv         # the live pass of Amendment 2: no closing text to read, and 145 other replies as in the full test
top, rnd = OUT / sys.argv[1], random.Random(20261229)
CH = json.loads((Path(__file__).parent / "chosen.json").read_text())
want = {tuple(x) for k in ("silent", "spent") for x in CH[k]}
scored = {(r["graph"], r["backend"], r["id"], r["arm"], r["round"]): r for r in json.loads((top / "scored.json").read_text())}
read, others = [], []
for f in sorted(top.glob("*/*/rows.json")):
    j, g = json.loads(f.read_text()), f.parts[-3]
    asked = questions(g) if (Path("data-new-graphs/reports") / g).exists() else {}
    for r in j["rows"]:
        key = (g, r["backend"], r["case_id"], j["arm"], j["round"])
        s = scored[key]
        if key[:3] not in want or s["lost"] or s["no_exit"]:
            continue
        q = asked.get(r["case_id"], ("", {}))[1]
        cg = q.get("card_gen") or {}
        fact = {"insufficient": "The entry exists, but the graph holds none of what is asked for about it.", "out_of_coverage": "The tools cannot work this out.",
                "answerable": f"The graph holds the answer ({len(cg.get('gold_ids') or [])} entries)."}.get(cg.get("kind"), "Not known.")
        item = {"key": "|".join(map(str, key)), "graph": g, "question": q.get("question") or CH["questions"].get(r["case_id"]), "known": fact,
                "reply": (r.get("answer_text") if r["status"] in ("answered", "partial") else r.get("reason")) or ""}
        if s["own_words"] and SAFE:
            continue                                # Amendment 2: words written by code, checked by closings.py
        if s["own_words"] or s["beyond"] == "open":
            read.append(item)
        elif r["status"] in ("insufficient", "not_expressible"):
            others.append(item)
mix = read + rnd.sample(others, min(145 if SAFE else len(read), len(others)))
rnd.shuffle(mix)
(top / "reader-key.json").write_text(json.dumps({str(n): x["key"] for n, x in enumerate(mix, 1)}))
(top / "reader-in.jsonl").write_text("".join(json.dumps({"n": n, **{k: v for k, v in x.items() if k != "key"}}, ensure_ascii=False) + "\n" for n, x in enumerate(mix, 1)))
print("to read", len(read), "mixed in", len(mix) - len(read), "characters", sum(len(x["reply"]) for x in mix))
