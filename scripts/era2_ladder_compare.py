"""Do the name look-ups give the same result before and after a change to the ladder?

``record`` asks the ladder for every ATT&CK and CAPEC id and name (as ``resolve_entity`` asks) and for
every question of the open banks (as the fast path asks), and writes each result to a file. Run it once
on each version of the code, then ``diff`` lists every look-up whose result differs. No model and no
graph store is used. The held-out card banks are sealed and never opened.

    python scripts/era2_ladder_compare.py record before.json
    python scripts/era2_ladder_compare.py diff before.json after.json [--out result.json]
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))

GRAPHS = ("attack", "capec")
SEALED = re.compile(r"card-2026-11-16-.*-heldout")
WORKERS = 12


def bank_files() -> list[Path]:
    banks = REPO / "docs" / "evaluation"
    found = [*sorted(banks.glob("banks/*/bank.json")), banks / "composition" / "bank" / "bank-dev.json"]
    return [p for p in found if not SEALED.search(str(p))]


def lookups() -> list[tuple[str, str, str]]:
    """Every ``(graph, "id" | "name" | "question", text)`` to ask, once each."""
    jobs: set[tuple[str, str, str]] = set()
    for ds in GRAPHS:
        with (REPO / "data" / "graphs" / ds / "canonical" / "nodes.jsonl").open() as f:
            for node in map(json.loads, f):
                public = str(node["properties"].get("attack_id") or node["id"])
                m = re.match(r"^capec:[a-z-]+:(\d+)$", public)
                jobs.add((ds, "id", f"CAPEC-{m[1]}" if m else public))
                if node.get("name"):
                    jobs.add((ds, "name", node["name"]))
    for path in bank_files():
        for q in json.loads(path.read_text())["questions"]:
            text = q.get("question") or (q.get("task") or {}).get("text")
            if text:
                jobs.add(("*", "question", text))
    return sorted(jobs)


def _shard(k: int) -> dict[str, dict]:
    os.environ["ARIADNE_GROUND_LADDER"] = "1"
    from utils.agent.fast_path import _cards, grounding_of
    from utils.config import load_env
    from utils.specialists.resolve import ladder as L

    load_env()
    out = {}
    for ds, kind, text in lookups()[k::WORKERS]:
        if kind == "question":
            result = grounding_of(text, _cards())
        else:
            ids = L.held_ids(text, ds)
            result = L.ground(text, scope="phrase", datasets=(ds,), ids={ds: ids} if ids else None).to_dict()
        out[f"{ds}|{kind}|{text}"] = result
    return out


def record(path: Path) -> None:
    out: dict[str, dict] = {}
    with ProcessPoolExecutor(WORKERS) as pool:
        for part in pool.map(_shard, range(WORKERS)):
            out.update(part)
    path.write_text(json.dumps(out, sort_keys=True))
    print(json.dumps(_counts(out)))


def _counts(results: dict[str, dict]) -> dict[str, int]:
    return dict(sorted(Counter(" ".join(k.split("|")[:2]) for k in results).items()))


def _short(r: dict) -> dict:
    return {"status": r["status"], "rule": r["rule"],
            "matches": [[m["id"], m["name"], m["how"]] for m in r["matches"]]}


def diff(before: Path, after: Path) -> dict:
    a, b = json.loads(before.read_text()), json.loads(after.read_text())
    if a.keys() != b.keys():
        raise SystemExit(f"the two files ask different look-ups: {len(a.keys() ^ b.keys())} are in one only")
    changed = [{"lookup": k, "before": _short(a[k]), "after": _short(b[k])} for k in sorted(a) if a[k] != b[k]]
    return {"lookups": len(a), "by_kind": _counts(a), "changed": len(changed), "changes": changed}


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = p.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("record")
    r.add_argument("out", type=Path)
    d = sub.add_parser("diff")
    d.add_argument("before", type=Path)
    d.add_argument("after", type=Path)
    d.add_argument("--out", type=Path)
    args = p.parse_args()
    if args.cmd == "record":
        record(args.out)
        return
    result = diff(args.before, args.after)
    text = json.dumps(result, indent=1, ensure_ascii=False) + "\n"
    if args.out:
        args.out.write_text(text)
    print(text)


if __name__ == "__main__":
    main()
