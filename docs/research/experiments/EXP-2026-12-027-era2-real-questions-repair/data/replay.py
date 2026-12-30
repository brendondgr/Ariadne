"""M1 (and the marks A and B leave in saved runs): every saved look-up through the code of one checkout, with no store and no model.

    python replay.py collect                    look-ups of all opened saved runs -> OUT/lookups.json
    PYTHONHASHSEED=0 python replay.py run ROOT FILE [ARM]   the code below ROOT (this checkout, or an export of main), its answers -> FILE
    python replay.py compare OLD NEW            counts

The hash seed is fixed because find_schema orders matches with equal scores by it, in main's code as well.
"""
import collections
import contextlib
import json
import os
import sys
from pathlib import Path

HERE = Path.cwd()
CALLS = HERE / "data-new-graphs/real-questions/lookups.json"


def collect():
    from saved import DATA, closed, lookups, runs

    calls, seen, n = collections.Counter(), set(), 0
    main = Path(os.environ.get("MAIN_CHECKOUT", HERE))
    for root in (DATA / "reports", DATA / "reports-round1", DATA / "shortname", HERE / "logs", main / "logs",
                 HERE / "docs/evaluation/experiments", main / "docs/evaluation/experiments"):
        for d, _, files in os.walk(root):
            for f in files:
                p = os.path.realpath(os.path.join(d, f))
                if f.endswith(".sqlite") and p not in seen and not closed(p):
                    seen.add(p)
                    for q, gs, ev in runs(p):
                        n += 1
                        calls.update(lookups(q, gs, ev))
    CALLS.parent.mkdir(parents=True, exist_ok=True)
    CALLS.write_text(json.dumps(calls))
    print("runs", n, "look-ups", sum(calls.values()), "different", len(calls))


def run(root, out, arm="new"):
    import tempfile

    here, out = HERE / "data-new-graphs", Path(out).resolve()
    os.chdir(root)
    sys.path[:0] = [root]
    from utils.agent.catalog import catalog_for
    from utils.agent.handles import HandleStore
    from utils.agent.tools import Tools
    from utils.graph_loader.protocol.steps import name_lookup
    from utils.planner.cards import SourceCardView, load_source_cards

    by, none = collections.defaultdict(list), collections.Counter()
    for k in json.loads(CALLS.read_text()):
        by[json.loads(k)[0]].append(k)
    with contextlib.ExitStack() as stack, out.open("w") as fh:
        if arm != "new":
            from arms import version

            stack.enter_context(version(arm))
        for g in sorted(by):
            card = here / "source_cards" / f"{g}.json"
            if card.exists():
                view, names = SourceCardView.from_card_dict({**json.loads(card.read_text()), "runtime_backend": "neo4j"}), name_lookup(here, g)
            elif g in (cards := load_source_cards(HERE / "data")):
                view, names = cards[g], contextlib.nullcontext()
            else:
                none[g] += len(by[g])
                continue
            with names, tempfile.TemporaryDirectory() as tmp:
                cat = catalog_for(view)
                for i, k in enumerate(by[g]):
                    _, q, name, a = json.loads(k)
                    t = Tools(cat, None, HandleStore(f"{tmp}/{i // 500}.sqlite", f"r{i}"), for_loop=True, question=q)
                    fh.write(json.dumps([k, t.call(name, a)], default=str) + "\n")
                    t.handles.close()
    print("not replayed, no card:", dict(none))


def compare(old, new):
    calls, kinds, times = json.loads(CALLS.read_text()), collections.Counter(), collections.Counter()
    for x, y in zip(open(old), open(new), strict=True):
        (k, o), (k2, n) = json.loads(x), json.loads(y)
        assert k == k2
        kind = "CHANGED"
        if o == n:
            kind = "the same"
        elif n.get("code") == "not_in_card":
            rest = {a: b for a, b in n.items() if a not in ("entries", "detail", "fix")}
            if rest == {a: b for a, b in o.items() if a not in ("detail", "fix")} and n["detail"].startswith(o["detail"]) \
                    and n["fix"].startswith(o["fix"].removesuffix("or try other words")):
                kind = "A speaks, with entries" if n.get("entries") else "A speaks, without entries"
        elif {a: b for a, b in n.items() if a not in ("in_texts", "in_texts_note")} == o and list(n)[:len(o)] == list(o) and n.get("in_texts"):
            kind = f"B speaks after {o.get('status') or o.get('code')}"
        kinds[json.loads(k)[2], kind] += 1
        times[json.loads(k)[2], kind] += calls[k]
    for k in sorted(kinds):
        print(*k, "| different", kinds[k], "| all", times[k])


if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    {"collect": collect, "run": run, "compare": compare}[sys.argv[1]](*sys.argv[2:])
