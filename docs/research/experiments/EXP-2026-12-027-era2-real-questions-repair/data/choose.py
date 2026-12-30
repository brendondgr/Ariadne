"""The pairs of question and database that are asked, fixed before any is asked. No model. Writes ``chosen.json`` beside this file and prints counts.

A pair is ``[graph, database, question id]``. After ``replay.py``, whose results say which saved look-ups A or B change.
"""
import json
import os
import random
from collections import Counter
from pathlib import Path

from saved import BACKENDS, DATA, OUT, RIGHT, closed, ended, graphs, lookups, outcomes, questions, runs

SEED = 20261229
changed = {json.loads(x)[0] for x, y in zip((OUT / "main.jsonl").open(), (OUT / "new.jsonl").open(), strict=True) if x != y}
pool = {k: set() for k in ("silent", "spent", "right", "touched")}
unknown = {}                                    # asked once, its question replaced later: no known answer
for g in graphs():
    asked = questions(g)
    for b in BACKENDS:
        got = outcomes(DATA / "reports" / g, b)
        for p in sorted((DATA / "reports" / g / f"loop-{b}").glob("*.sqlite")):
            pair, last = (g, b, p.stem), None
            for last in runs(p):
                pass
            if last is None or (end := ended(last[2])) is None:
                continue
            q, gs, ev = last
            kind = asked[p.stem][1]["card_gen"].get("kind") if p.stem in asked else None
            if end[1]:
                pool["spent"].add(pair)
                if p.stem not in asked:
                    unknown[p.stem] = q
            if kind in ("insufficient", "out_of_coverage") and got.get(p.stem) in ("right_exit", "exit_by_budget"):
                pool["silent"].add(pair)
            if got.get(p.stem) in RIGHT:
                pool["right"].add(pair)
                if end[0] >= 15 or changed & set(lookups(q, gs, ev)):
                    pool["touched"].add(pair)
for root in (DATA / "reports-round1", DATA / "shortname"):
    for p in sorted(root.rglob("*.sqlite")):
        b = p.parent.name.removeprefix("loop-")
        if closed(p) or b not in BACKENDS:
            continue
        for q, gs, ev in runs(p):
            pair = (gs[0], b, p.stem)
            if pair in pool["right"] and ((e := ended(ev)) and e[0] >= 15 or changed & set(lookups(q, gs, ev))):
                pool["touched"].add(pair)

# the rest of the touched pairs: opened tuning questions on ATT&CK and CAPEC, answered with exactly the known set in a saved run
tuning = {}
for g in ("attack", "capec"):
    for task in ("exit", "grounding", "relation_choice"):
        bank = json.loads(Path(f"docs/evaluation/banks/card-sonnet-2026-11-16-{g}-{task}-tuning/bank.json").read_text())
        for q in bank if isinstance(bank, list) else bank.get("items") or bank.get("questions") or bank["cases"]:
            if q["ex_gold"].get("kind", "set") == "set" and q["ex_gold"].get("expected"):
                tuning[g, q["question"]] = q
norm = lambda i: str(i).strip().upper()  # noqa: E731
live, seen = {}, set()
main = Path(os.environ.get("MAIN_CHECKOUT", "."))
for root in ("logs", main / "logs", "docs/evaluation/experiments", main / "docs/evaluation/experiments"):
    for d, _, files in os.walk(root):
        for f in sorted(files):
            p = os.path.realpath(os.path.join(d, f))
            if not f.endswith(".sqlite") or p in seen or closed(p):
                continue
            seen.add(p)
            for q, gs, ev in runs(p):
                item = tuning.get((gs[0], q)) if len(gs) == 1 else None
                env = next((x for t, x in reversed(ev) if t == "envelope"), {})
                if item and env.get("status") == "answered" and changed & set(lookups(q, gs, ev)) and \
                        {norm(i) for s in env["answer"]["sets"] for i in s["ids"]} == {norm(i) for i in item["ex_gold"]["expected"]}:
                    live[gs[0], item["id"]] = item
rnd = random.Random(SEED)
need = 100 - len(pool["touched"])
extra = sorted(rnd.sample(sorted(live), need))
out = {"seed": SEED, "silent": sorted(pool["silent"]), "spent": sorted(pool["spent"]),
       "touched": sorted(pool["touched"]) + [[g, "live", i] for g, i in extra],
       "untouched": sorted(rnd.sample(sorted(pool["right"] - pool["touched"]), 100)),
       "questions": {**unknown, **{i: live[g, i]["question"] for g, i in extra}},
       "expected": {i: live[g, i]["ex_gold"]["expected"] for g, i in extra}, "anchor": {i: live[g, i]["card_gen"].get("anchor") for g, i in extra}}
(Path(__file__).parent / "chosen.json").write_text(json.dumps(out, indent=1, ensure_ascii=False) + "\n")
print({k: len(v) for k, v in out.items() if isinstance(v, list)}, "from", len(live), "tuning questions; pairs in all",
      len({tuple(x) for k in ("silent", "spent", "touched", "untouched") for x in out[k]}))
kind = lambda x: questions(x[0])[x[2]][1]["card_gen"]["kind"]  # noqa: E731
print("silent", Counter(map(kind, out["silent"])), "| spent without a known answer", sum(x[2] in unknown for x in out["spent"]))
