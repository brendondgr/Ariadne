"""C6 and C7, the runs with the model. Under model_slots.py, with the graph's containers up:

    python <this file> c6 OUT --rounds 3        eight questions on the invented graph, old and new code, both databases
    python <this file> c6 OUT --rounds 3 --long the two questions about the long value once more, new code
    python <this file> c7 OUT --rounds 3        the chosen questions of private-1, new code; nothing of them is printed

The two arms of a round follow each other and the one that goes first alternates. OUT is below data-new-graphs/large/, not in git.
"""
import argparse
import json
import time

from common import BACKENDS, DATA, OUT, ask, ready, version
import kitchen

ap = argparse.ArgumentParser()
ap.add_argument("what", choices=("c6", "c7")); ap.add_argument("out"); ap.add_argument("--rounds", type=int, default=3)
ap.add_argument("--long", action="store_true", help="c6: only the two questions about the long value, new code only (after F11)")
a = ap.parse_args()
code, model = ready()
item = lambda q: {"id": q["id"], "part": q.get("asks", ""), "exit_kind": None, "question": q["question"]}  # noqa: E731
if a.what == "c6":
    graph, arms = "kitchen", ("old", "new")
    pairs = [(b, item(q)) for b in BACKENDS for q in kitchen.questions(kitchen.build()) if not a.long or q["asks"] == "long"]
    arms = ("new",) if a.long else arms
else:
    graph, arms = "private-1", ("new",)
    d = DATA / "reports" / graph
    text = {q["id"]: q for f in ("probes", "probes.harder", "probes.described") for q in json.loads((d / f"{f}.json").read_text())}
    pairs = [(b, item(text[q])) for b, q, _ in json.loads((OUT / "c7.json").read_text())["pairs"]]
for n in range(1, a.rounds + 1):
    for arm in arms if n % 2 else arms[::-1]:
        folder, t = OUT / a.out / f"{arm}-{n}", time.monotonic()
        folder.mkdir(parents=True)
        with version(arm):
            ask(graph, pairs, folder, code, model)
        print(a.what, arm, n, len(pairs), "runs", round(time.monotonic() - t), "s", flush=True)
