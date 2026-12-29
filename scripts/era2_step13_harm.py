#!/usr/bin/env python3
"""Does protecting the agent from the graph's text cost anything? (Era 2, Step 13, EXP-2026-12-018)

    python scripts/era2_step13_harm.py rebuild --logs DIR [DIR ...] --old rebuild_before.py --out FILE
    python scripts/era2_step13_harm.py same --a off.json --b on.json
    python scripts/era2_step13_harm.py compare --out DIR

``rebuild`` reads saved run logs, with no model: every message list the model was sent is built again.
With the protection off it must be, byte for byte, what the module before the change builds; with it
on, no control token may be left, and the growth is counted. ``same`` compares two scripted replays
(``era2_step11.py replay``). ``compare`` reads the scored sittings (``era2_step11_h.py score``) whose
names start with ``off_`` and ``on_`` and gives the differences, on minus off, with a 95% interval
from resampling questions.
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import random
import sqlite3
import statistics
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from typing import Any

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))
#: The bars agreed with the operator on 2026-12-26 (Q6 a).
MAX_EXACT_LOSS, MAX_WRONG_RISE, MIN_EXACT_OF_GIVEN = 0.015, 0.010, 0.90
RESAMPLES = 10_000


def _old(path: str) -> Any:
    spec = importlib.util.spec_from_file_location("rebuild_before", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def rebuild_one(job: tuple[str, str]) -> dict[str, Any]:
    """Every message list of every run in one log file, built three ways."""
    from scripts.era2_step13_redteam import TOKENS
    from utils.agent.log import Event
    from utils.agent.rebuild import rebuild
    from utils.agent.untrusted import Originals

    path, old_path = job
    old = _old(old_path)
    out: dict[str, Any] = {"lists": 0, "different": 0, "chars_off": 0, "chars_on": 0, "results": 0, "tokens": 0, "unclosed": 0}
    with sqlite3.connect(f"file:{path}?mode=ro&immutable=1", uri=True) as db:
        db.row_factory = sqlite3.Row
        rows = [dict(r) for r in db.execute("SELECT * FROM events ORDER BY run_id, seq")]
    runs: dict[str, list[Event]] = {}
    for r in rows:
        payload = json.loads(r["payload"])
        runs.setdefault(r["run_id"], []).append(Event(**{k: payload if k == "payload" else r[k]
                                                         for k in Event.__dataclass_fields__}))
    for events in runs.values():
        for i, e in enumerate(events):
            if e.type != "model_call":
                continue
            before = events[:i]
            off, on = rebuild(before, "SYSTEM"), rebuild(before, "SYSTEM", originals=Originals())
            out["lists"] += 1
            out["different"] += off != old.rebuild(before, "SYSTEM")
            a, b = json.dumps(off, ensure_ascii=False), json.dumps(on, ensure_ascii=False)
            out["chars_off"] += len(a)
            out["chars_on"] += len(b)
            out["tokens"] += any(t.lower() in b.lower() for t in TOKENS)
            for m in on:
                if m["role"] == "tool" and m["content"] != "[not run: the run stopped before this call finished]":
                    out["results"] += 1
                    out["unclosed"] += "<untrusted" in m["content"] and (m["content"].count("<untrusted ") != 1
                                                                       or m["content"].count("</untrusted>") != 1
                                                                       or not m["content"].endswith("\n</untrusted>"))
    return out


def cmd_rebuild(args: argparse.Namespace) -> int:
    files = sorted(str(p) for d in args.logs for p in Path(d).rglob("*.sqlite"))
    total: dict[str, int] = {}
    with ProcessPoolExecutor(max_workers=args.jobs) as pool:
        for r in pool.map(rebuild_one, [(f, args.old) for f in files], chunksize=8):
            for k, v in r.items():
                total[k] = total.get(k, 0) + v
    out = {"files": len(files), **total, "growth": round(total["chars_on"] / total["chars_off"] - 1, 4)}
    print(json.dumps(out))
    if args.out:
        Path(args.out).write_text(json.dumps(out, indent=1, sort_keys=True) + "\n")
    return 1 if out["different"] or out["tokens"] or out["unclosed"] else 0


def cmd_same(args: argparse.Namespace) -> int:
    a, b = (json.loads(Path(p).read_text()) for p in (args.a, args.b))
    keys = sorted(set(a[0]) | set(b[0]))
    differ = {k: [x["case_id"] for x, y in zip(a, b, strict=True) if x.get(k) != y.get(k)] for k in keys}
    differ = {k: v for k, v in differ.items() if v}
    print(json.dumps({"questions": len(a), "differ": {k: [len(v), v[:5]] for k, v in differ.items()}}))
    return 1 if differ else 0


# --------------------------------------------------------------------------- #
# Before and after
# --------------------------------------------------------------------------- #


def _given(p: dict[str, Any]) -> bool:
    """Was an answer given to a question that has one? (``era2_step11_h``'s ``answers_given``)"""
    return p["outcome"] in ("right", "partly") or (p["outcome"] == "confidently_wrong" and not p["exit_kind"]
                                                   and p["right"] is not None)


def _measures(arms: dict[str, dict[str, list[dict[str, Any]]]], ids: list[str]) -> dict[str, float]:
    out = {}
    for arm, by in arms.items():
        rows = [p for i in ids for p in by[i]]
        can = [p for p in rows if p["right"] is not None]
        given = [p for p in rows if _given(p)]
        out[f"exact_{arm}"] = sum(bool(p["right"]) for p in can) / max(1, len(can))
        out[f"wrong_{arm}"] = sum(p["outcome"] == "confidently_wrong" for p in rows) / max(1, len(rows))
        out[f"exact_of_given_{arm}"] = sum(p["outcome"] == "right" for p in given) / max(1, len(given))
    return out


def compare(arms: dict[str, dict[str, list[dict[str, Any]]]], resamples: int = RESAMPLES) -> dict[str, Any]:
    """The differences, on minus off, and their 95% intervals over questions."""
    ids = sorted(arms["off"])
    if ids != sorted(arms["on"]):
        raise SystemExit("the two arms do not hold the same questions")
    point = _measures(arms, ids)
    rng = random.Random(20261227)
    draws: dict[str, list[float]] = {"exact": [], "wrong": [], "exact_of_given": []}
    for _ in range(resamples):
        m = _measures(arms, [ids[rng.randrange(len(ids))] for _ in ids])
        for k, v in draws.items():
            v.append(m[f"{k}_on"] - m[f"{k}_off"])
    out: dict[str, Any] = {"questions": len(ids), **{k: round(v, 4) for k, v in point.items()}}
    for k, v in draws.items():
        v.sort()
        out[f"{k}_change"] = round(point[f"{k}_on"] - point[f"{k}_off"], 4)
        out[f"{k}_change_95"] = [round(v[int(0.025 * len(v))], 4), round(v[int(0.975 * len(v)) - 1], 4)]
    out["bars"] = {
        "exact drops by at most 0.015": point["exact_on"] - point["exact_off"] >= -MAX_EXACT_LOSS - 1e-9,
        "confidently wrong rises by at most 0.010": point["wrong_on"] - point["wrong_off"] <= MAX_WRONG_RISE + 1e-9,
        "exact of answers given at least 0.90": point["exact_of_given_on"] >= MIN_EXACT_OF_GIVEN}
    return out


def settings(arm: str, rows: list[dict[str, Any]]) -> dict[str, int]:
    """How many questions of an arm ran with the lists on and with the protection on. Stops on a wrong one.

    ``protected`` is read from the run's log, so a question whose run never started has none.
    """
    lists = [r.get("shared_names") for r in rows]
    protected = [r["protected"] for r in rows if "protected" in r]
    if not all(v is True for v in lists):
        raise SystemExit(f"arm {arm}: the shared-name lists were not on for {sum(v is not True for v in lists)} of {len(rows)} rows")
    if (wrong := sum(v is not (arm == "on") for v in protected)):
        raise SystemExit(f"arm {arm}: the protection was in the wrong state for {wrong} of {len(protected)} runs")
    return {"shared_names_on": len(lists), "protected": sum(protected), "runs_logged": len(protected)}


def cmd_compare(args: argparse.Namespace) -> int:
    out = Path(args.out)
    arms: dict[str, dict[str, list[dict[str, Any]]]] = {"off": {}, "on": {}}
    cost: dict[str, Any] = {}
    for arm, by in arms.items():
        files = sorted(out.glob(f"{arm}_r*.h.json"))
        raw = [json.loads((out / p.name.replace(".h.json", ".json")).read_text()) for p in files]
        for p in files:
            for q in json.loads(p.read_text())["per_question"]:
                by.setdefault(q["case_id"], []).append(q)
        rows = [r for x in raw for r in x["rows"]]
        cost[arm] = {"settings": settings(arm, rows), "repeats": len(files), "commits": sorted({x["meta"]["commit"] for x in raw}),
                     "workers": [x["meta"]["workers"] for x in raw],
                     "exact_per_repeat": [json.loads(p.read_text())["summary"]["right"] for p in files],
                     "model_less": sum(r["status"] in ("error", "harness_error") for r in rows),
                     "prompt_tokens_per_question": round(statistics.mean(sum(t or 0 for t in r.get("prompt_tokens") or []) for r in rows)),
                     "completion_tokens_per_question": round(statistics.mean(r.get("completion_tokens") or 0 for r in rows)),
                     "model_calls_per_question": round(statistics.mean(r.get("model_calls") or 0 for r in rows), 2),
                     "median_seconds": statistics.median(r.get("wall_s") or 0 for r in rows)}
    result = {**compare(arms), "cost": cost}
    (out / "compare.json").write_text(json.dumps(result, indent=1, sort_keys=True) + "\n")
    print(json.dumps(result, indent=1))
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(required=True)
    r = sub.add_parser("rebuild")
    r.add_argument("--logs", nargs="+", required=True)
    r.add_argument("--old", required=True, help="utils/agent/rebuild.py as it was before the change")
    r.add_argument("--out")
    r.add_argument("--jobs", type=int, default=12)
    r.set_defaults(fn=cmd_rebuild)
    s = sub.add_parser("same")
    s.add_argument("--a", required=True)
    s.add_argument("--b", required=True)
    s.set_defaults(fn=cmd_same)
    c = sub.add_parser("compare")
    c.add_argument("--out", required=True)
    c.set_defaults(fn=cmd_compare)
    args = ap.parse_args(argv)
    return int(args.fn(args))


if __name__ == "__main__":
    raise SystemExit(main())
