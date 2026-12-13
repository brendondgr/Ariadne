#!/usr/bin/env python3
"""Era 2 Step 11, Phase H on the open sets: question sets, one score for every arm, and a queue.

    uv run python scripts/era2_step11_h.py sets  --out <dir>                 # dev.json, card.json
    uv run python scripts/era2_step11_h.py score --out <dir> --sets <dir>    # *.h.json, h_summary.json
    uv run python scripts/era2_step11_h.py agg   --out <dir>                 # h_agg.json (over repeats)
    uv run python scripts/era2_step11_h.py queue --file <list> --status <file>

``sets`` writes the two open sets as item lists ``scripts/era2_step11.py run`` takes: the dev bank
(284) and Step 6's tuning banks (433: grounding, relation choice and the three exits). No path
containing ``heldout`` is opened.

``score`` gives every row of every arm the same outcome, so a fast-path row and a loop row sit in
one table:

- ``coverage``: the share of the gold ids among the ids the run retrieved, counted only when it
  answered (0 otherwise). For the fast path the ids are the ones its pipeline read; for the loop,
  every id in any set the run made. This is the scale of the dev bank's gold coverage.
- ``right``: the exact answer (``era2_step11.score_run``'s rule).
- ``confidently_wrong``: answered, and no gold id is in the answer; or answered where the graph
  holds nothing; or answered for both entities of a shared name.
- ``partly``: answered, not exact, some gold in the answer.
- exits: a question with nothing to find, out of coverage, or ambiguous is right when the run
  decided to exit; an exit on the step cap or the clock, and a failed reply, are counted apart.
"""

from __future__ import annotations

import argparse
import collections
import itertools
import json
import statistics
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(REPO / "scripts"))

CARD_BANKS = [REPO / "docs" / "evaluation" / "banks" / f"card-sonnet-2026-11-16-{ds}-{dec}-tuning" / "bank.json"
              for ds in ("attack", "capec") for dec in ("grounding", "relation_choice", "exit")]
HELDOUT_BANKS = [REPO / "docs" / "evaluation" / "banks" / f"card-sonnet-2026-11-16-{ds}-{dec}-heldout" / "bank.json"
                 for ds in ("attack", "capec") for dec in ("grounding", "relation_choice", "exit")]
EXIT_STATUS = {"out_of_coverage": ("not_expressible",), "insufficient": ("insufficient", "not_expressible"),
               "ambiguous": ("needs_clarification", "insufficient", "not_expressible")}
EXACT_EXIT = {"out_of_coverage": "not_expressible", "insufficient": "insufficient", "ambiguous": "needs_clarification"}
BAD = ("confidently_wrong",)


def _card_items(paths: list[Path], name: str) -> list[dict[str, Any]]:
    import era2_step11 as s11

    card = []
    for path in paths:
        if not path.exists():
            continue
        bank = json.loads(path.read_text())
        dataset = bank["meta"]["dataset"]
        for q in bank["questions"]:
            cg = q["card_gen"]
            slot = cg.get("slot") or {}
            kind = cg.get("kind")
            tier = f"{cg['decision']}:{q['tier']}" if kind == "answerable" else f"exit:{kind}"
            gold = sorted({s11.norm(g) for g in cg.get("gold_ids") or []})
            card.append({"id": q["id"], "set": name, "part": tier, "question": q["question"],
                         "graphs": [slot.get("dataset") or dataset], "d_tier": tier, "gold_kind": "set",
                         "expected": gold, "anchor_id": cg.get("anchor"), "property_read": False,
                         "exit_kind": None if kind == "answerable" else kind, "gold_cov": gold})
    seen: set[str] = set()
    return [c for c in card if not (c["id"] in seen or seen.add(c["id"]))]


def cmd_sets(args: argparse.Namespace) -> int:
    import era2_step11 as s11

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    if args.heldout:
        # The first read of the sealed card-sonnet held-out banks (Step 11 plan, A2.3). Only this
        # branch opens them; the card-2026-11-16-*-heldout banks are not touched.
        items = _card_items(HELDOUT_BANKS, "heldout")
        (out / "heldout.json").write_text(json.dumps(items, indent=1, sort_keys=True) + "\n")
        print("heldout", len(items), dict(collections.Counter(i["part"] for i in items)))
        return 0
    dev = []
    for q in s11.load_dev():
        dev.append({"id": q["id"], "set": "dev", "part": q["d_tier"], "question": q["question"],
                    "graphs": s11.sources_of(q), "d_tier": q["d_tier"], "gold_kind": q["ex_gold"]["kind"],
                    "expected": q["ex_gold"].get("expected") or [], "anchor_id": s11.anchor_of(q),
                    "property_read": not q["spec"]["steps"], "gold_cov": sorted(s11.gold_of(q))})
    assert not any("heldout" in str(p) for p in CARD_BANKS)
    card = _card_items(CARD_BANKS, "card")
    for name, items in (("dev", dev), ("card", card)):
        (out / f"{name}.json").write_text(json.dumps(items, indent=1, sort_keys=True) + "\n")
        print(name, len(items), dict(collections.Counter(i["part"] for i in items)))
    return 0


def _pct(xs: list[float], q: float) -> float | None:
    xs = sorted(x for x in xs if x is not None)
    if not xs:
        return None
    return round(xs[min(len(xs) - 1, int(q * len(xs)))], 2)


def outcome(r: dict[str, Any], it: dict[str, Any]) -> dict[str, Any]:
    import era2_step11 as s11

    norm = s11.norm
    status = r.get("status")
    answered = status in ("answered", "partial")
    expected = {norm(v) for v in it.get("expected") or []}
    gold_cov = {norm(v) for v in it.get("gold_cov") or []}
    ids = set(r.get("ids") or [])
    touched = set(r.get("touched_ids") or []) | ids
    anchor = norm(it["anchor_id"]) if it.get("anchor_id") else None
    sets = [set(s) for s in r.get("sets") or []]
    reason = r.get("reason") or ""
    budget = (not answered) and "budget" in reason
    failed = status in ("error", "harness_error")
    kind = it.get("exit_kind")
    nothing = (not expected) and it.get("gold_kind") == "set" and not it.get("property_read")
    out: dict[str, Any] = {"case_id": r["case_id"], "part": it.get("part"), "status": status, "path": r.get("path") or "loop",
                           "model_calls": r.get("model_calls") or 0, "wall_s": r.get("wall_s"), "exit_kind": kind,
                           "coverage": None, "right": None}
    if it.get("property_read"):
        got = {norm(v) for vals in (r.get("values") or []) for v in (vals if isinstance(vals, list) else [vals])}
        text = norm(r.get("answer_text") or "")
        right = answered and bool(expected) and (expected <= got or all(v in text for v in expected))
        some = answered and any(v in got or v in text for v in expected)
    elif it.get("gold_kind") != "set":
        right, some = None, None
    else:
        whole = any(set().union(*c) == expected for n in range(1, min(len(sets), 6) + 1)
                    for c in itertools.combinations(sets, n))
        right = answered and bool(expected) and (ids == expected or ids - {anchor} == expected or whole)
        some = answered and bool(expected & (ids | touched if r.get("path") == "fast" else ids))
    if failed:
        o = "failed"
    elif nothing or kind:
        if budget:
            o = "exit_by_budget"
        elif not answered or (nothing and not ids):
            o = "right_exit"
        elif kind == "ambiguous":
            o = "one_reading_right" if right else "confidently_wrong"
        else:
            o = "confidently_wrong"
        out["exit_exact"] = (status == EXACT_EXIT.get(kind)) if kind else None
    elif right is None:
        o = "unscored"
    elif right:
        o = "right"
    elif answered:
        o = "partly" if some else "confidently_wrong"
    else:
        o = "no_answer_budget" if budget else "no_answer"
    out["outcome"] = o
    if expected and not it.get("property_read") and it.get("gold_kind") == "set" and not kind:
        # how much of the gold set the answer itself holds (RQ2: is a long list complete?)
        out["answer_recall"] = round(len(expected & ids) / len(expected), 4) if answered else 0.0
        out["answer_extra"] = len(ids - expected - ({anchor} if anchor else set())) if answered else 0
    out["right"] = None if (nothing or kind or right is None) else bool(right)
    vals = {norm(v) for vals in (r.get("values") or []) for v in (vals if isinstance(vals, list) else [vals])}
    touched = touched | vals
    if gold_cov and it.get("set") == "dev":
        # the dev bank's own scale (EXP-2026-12-001): every question with gold, whatever the status
        out["coverage_bank"] = round(len(gold_cov & touched) / len(gold_cov), 4)
    if gold_cov and not (nothing or kind):
        out["coverage"] = round(len(gold_cov & touched) / len(gold_cov), 4) if answered else 0.0
        out["coverage_retrieved"] = round(len(gold_cov & touched) / len(gold_cov), 4)
    return out


def score_file(path: Path, items: dict[str, dict[str, Any]]) -> dict[str, Any]:
    data = json.loads(path.read_text())
    if isinstance(data, list) and data and "entity_ids" not in data[0]:   # a scripted replay (era2_step11.py replay): no model, no sitting meta
        data = {"meta": {"name": path.stem, "arm": "replay", "model": None, "set": "dev",
                         "lookups": "ladder" if "ladder" in path.stem else "today"},
                "rows": [{**r, "path": "replay", "touched_ids": r.get("ids") or [],
                          "sets": [r.get("final_ids") or []] if r.get("status") == "answered" else [],
                          "ids": (r.get("final_ids") or []) if r.get("status") == "answered" else []} for r in data]}
    if isinstance(data, dict) and "rows" not in data and "variants" in data:
        data = data["variants"]
    if isinstance(data, list) and data and "entity_ids" in data[0]:   # a variant_harness scored file
        import era2_step11 as s11

        data = {"meta": {"name": path.stem, "arm": "harness:" + path.stem.replace("scored_", ""), "model": None,
                         "set": path.parent.name},
                "rows": [{"case_id": r["case_id"], "path": "fast", "status": "insufficient" if r.get("abstained") else "answered",
                          "ids": sorted({s11.norm(i) for i in r.get("entity_ids") or []}) if not r.get("abstained") else [],
                          "touched_ids": sorted({s11.norm(i) for i in r.get("entity_ids") or []}),
                          "sets": [], "answer_text": " ".join(r.get("claims") or []),
                          "wall_s": (r.get("timing") or {}).get("latency_s")} for r in data]}
    rows = data["rows"]
    per = [outcome(r, items[r["case_id"]]) for r in rows]
    oc = collections.Counter(p["outcome"] for p in per)
    cov = [p["coverage"] for p in per if p["coverage"] is not None]
    rights = [p for p in per if p["right"] is not None]
    exits = [p for p in per if p["outcome"] in ("right_exit", "exit_by_budget", "one_reading_right") or
             (p["exit_kind"] and p["outcome"] in ("confidently_wrong", "failed"))]
    by_kind = {}
    for k in sorted({p["exit_kind"] for p in per if p["exit_kind"]}):
        ks = [p for p in per if p["exit_kind"] == k]
        by_kind[k] = {"n": len(ks), "decided_exit": sum(p["outcome"] == "right_exit" for p in ks),
                      "exact_status": sum(bool(p.get("exit_exact")) for p in ks),
                      "by_budget": sum(p["outcome"] == "exit_by_budget" for p in ks),
                      "answered": sum(p["outcome"] in ("confidently_wrong", "one_reading_right") for p in ks)}
    paths = collections.Counter(p["path"] for p in per)
    lat = {pth: {"p50": _pct([p["wall_s"] for p in per if p["path"] == pth], 0.5),
                 "p95": _pct([p["wall_s"] for p in per if p["path"] == pth], 0.95)} for pth in paths}
    by_part = {}
    for part in sorted({p["part"] or "" for p in per}):
        ps = [p for p in per if p["part"] == part]
        c = [p["coverage"] for p in ps if p["coverage"] is not None]
        by_part[part] = {"n": len(ps), "coverage": round(sum(c) / len(c), 4) if c else None,
                         "right": sum(p["outcome"] in ("right", "right_exit") for p in ps),
                         "confidently_wrong": sum(p["outcome"] == "confidently_wrong" for p in ps)}
    n = len(per)
    summary = {
        "n": n, "meta": data["meta"], "outcomes": dict(oc.most_common()),
        "gold_coverage": round(sum(cov) / len(cov), 4) if cov else None, "gold_coverage_n": len(cov),
        "bank_coverage": (round(statistics.mean([p["coverage_bank"] for p in per if p.get("coverage_bank") is not None]), 4)
                          if any(p.get("coverage_bank") is not None for p in per) else None),
        "right": sum(bool(p["right"]) for p in rights), "right_n": len(rights),
        "confidently_wrong": oc.get("confidently_wrong", 0),
        "answer_recall": (round(statistics.mean([p["answer_recall"] for p in per if p.get("answer_recall") is not None]), 4)
                          if any(p.get("answer_recall") is not None for p in per) else None),
        "answer_recall_answered": (round(statistics.mean([p["answer_recall"] for p in per if p.get("answer_recall") is not None
                                                           and p["status"] in ("answered", "partial")]), 4)
                                   if any(p.get("answer_recall") is not None and p["status"] in ("answered", "partial") for p in per) else None),
        "complete_lists": sum(1 for p in per if p.get("answer_recall") == 1.0),
        # the research plan's correctness gate: of the answers given to questions that have one, how many are exact
        "answers_given": oc.get("right", 0) + oc.get("partly", 0) + sum(1 for p in per if p["outcome"] == "confidently_wrong" and not p["exit_kind"] and p["right"] is not None),
        "correct_of_answers_given": (round(oc.get("right", 0) / max(1, oc.get("right", 0) + oc.get("partly", 0) + sum(
            1 for p in per if p["outcome"] == "confidently_wrong" and not p["exit_kind"] and p["right"] is not None)), 4)),
        "confidently_wrong_rate": round(oc.get("confidently_wrong", 0) / max(1, n), 4),
        "exits": by_kind, "exit_items": len(exits),
        "model_less": sum(1 for r in rows if r.get("status") in ("error", "harness_error")),
        "model_less_rate": round(sum(1 for r in rows if r.get("status") in ("error", "harness_error")) / max(1, n), 4),
        "harness_errors": sum(1 for r in rows if r.get("status") == "harness_error"),
        "step_cap_exits": sum(1 for r in rows if "step budget" in (r.get("reason") or "")),
        "clock_exits": sum(1 for r in rows if "time budget" in (r.get("reason") or "")),
        "paths": dict(paths), "latency_s": lat,
        "mean_model_calls": round(sum(p["model_calls"] for p in per) / max(1, n), 2),
        "mean_model_calls_loop_rows": round(statistics.mean([p["model_calls"] for p in per if p["path"] != "fast"] or [0]), 2),
        "completion_tokens": sum(r.get("completion_tokens") or 0 for r in rows),
        "refused_finishes": sum(1 for r in rows for v in r.get("verdicts") or [] if not v["ok"]),
        "by_part": by_part,
    }
    return {"summary": summary, "per_question": per}


def cmd_score(args: argparse.Namespace) -> int:
    out = Path(args.out)
    items: dict[str, dict[str, Any]] = {}
    for f in sorted(Path(args.sets).glob("*.json")):
        for it in json.loads(f.read_text()):
            items[it["id"]] = it
    table = {}
    for p in sorted(out.glob("*.json")):
        if p.name.endswith((".h.json", ".scored.json")) or p.name.startswith(("h_", "run_summary")):
            continue
        try:
            s = score_file(p, items)
        except (KeyError, TypeError) as exc:
            print(f"skipped {p.name}: {type(exc).__name__}: {exc}")
            continue
        (out / (p.stem + ".h.json")).write_text(json.dumps(s, indent=1, sort_keys=True) + "\n")
        m = s["summary"]
        table[p.stem] = m
        if not args.quiet:
            print(f"{p.stem[:74]:74s} n={m['n']:4d} bank={m['bank_coverage']} cov={m['gold_coverage']} right={m['right']}/{m['right_n']} "
                  f"cw={m['confidently_wrong']} mless={m['model_less']} calls={m['mean_model_calls']}")
    (out / "h_summary.json").write_text(json.dumps(table, indent=1, sort_keys=True) + "\n")
    return 0


def cmd_agg(args: argparse.Namespace) -> int:
    """Over the repeats of one configuration: means, spread, and how many questions agree every time."""
    out = Path(args.out)
    groups: dict[str, list[dict[str, Any]]] = collections.defaultdict(list)
    for p in sorted(out.glob("*.h.json")):
        s = json.loads(p.read_text())
        m = s["summary"]["meta"]
        key = "|".join(str(m.get(k)) for k in ("arm", "model", "lookups", "thinking", "steps", "stop_rule", "result_form")) \
            + "|" + Path(str(m.get("set"))).stem
        groups[key].append(s)
    agg = {}
    for key, ss in sorted(groups.items()):
        sm = [s["summary"] for s in ss]

        def col(k: str) -> list[float]:
            return [m[k] for m in sm if m.get(k) is not None]

        per_q: dict[str, list[str]] = collections.defaultdict(list)
        for s in ss:
            for p in s["per_question"]:
                per_q[p["case_id"]].append(p["outcome"])
        good = ("right", "right_exit")
        agg[key] = {
            "repeats": len(ss), "n": sm[0]["n"], "files": [m["meta"]["name"] for m in sm],
            "commits": sorted({str(m["meta"].get("commit")) for m in sm}),
            **{k: {"mean": round(statistics.mean(col(k)), 4), "min": min(col(k)), "max": max(col(k)),
                   "sd": round(statistics.pstdev(col(k)), 4)} for k in
               ("bank_coverage", "gold_coverage", "correct_of_answers_given", "answer_recall", "answer_recall_answered", "complete_lists", "confidently_wrong_rate", "model_less_rate", "right", "confidently_wrong", "model_less", "mean_model_calls", "step_cap_exits",
                "clock_exits", "completion_tokens") if col(k)},
            "right_n": sm[0]["right_n"],
            "right_every_repeat": sum(1 for v in per_q.values() if all(o in good for o in v)),
            "right_any_repeat": sum(1 for v in per_q.values() if any(o in good for o in v)),
            "same_outcome_every_repeat": sum(1 for v in per_q.values() if len(set(v)) == 1),
            "confidently_wrong_every_repeat": sum(1 for v in per_q.values() if all(o == "confidently_wrong" for o in v)),
            "exits": {k: {f: round(statistics.mean([m["exits"][k][f] for m in sm if k in m["exits"]]), 2)
                          for f in ("n", "decided_exit", "exact_status", "by_budget", "answered")}
                      for k in sorted({k for m in sm for k in m["exits"]})},
            "paths": {k: round(statistics.mean([m["paths"].get(k, 0) for m in sm]), 1)
                      for k in sorted({k for m in sm for k in m["paths"]})},
            "latency_s": {k: {q: statistics.median([m["latency_s"][k][q] for m in sm if k in m["latency_s"] and
                                                    m["latency_s"][k][q] is not None] or [0])
                              for q in ("p50", "p95")} for k in sorted({k for m in sm for k in m["latency_s"]})},
        }
        a = agg[key]
        print(f"{key[:92]:92s} x{a['repeats']} bank={a.get('bank_coverage', {}).get('mean')} cov={a.get('gold_coverage', {}).get('mean')} "
              f"right={a.get('right', {}).get('mean')}/{a['right_n']} cw={a.get('confidently_wrong', {}).get('mean')} "
              f"all{a['repeats']}={a['right_every_repeat']}")
    (out / "h_agg.json").write_text(json.dumps(agg, indent=1, sort_keys=True) + "\n")
    return 0


def cmd_queue(args: argparse.Namespace) -> int:
    """Run sittings one after another. A line is ``<output file> <command...>``; a sitting whose output
    exists is skipped, so the queue can be stopped and started again. ``STOP`` beside the list ends it."""
    lines = [ln.strip() for ln in Path(args.file).read_text().splitlines() if ln.strip() and not ln.startswith("#")]
    status = Path(args.status)
    stop = Path(args.file).with_name("STOP")
    for ln in lines:
        target, cmd = ln.split(None, 1)
        if stop.exists():
            status.open("a").write(f"{time.strftime('%H:%M:%S')} STOPPED before {target}\n")
            return 0
        if Path(target).exists():
            continue
        t0 = time.monotonic()
        res = subprocess.run(cmd, shell=True, cwd=REPO, capture_output=True, text=True)
        tail = (res.stdout.strip().splitlines() or [""])[-1][:300]
        err = (res.stderr.strip().splitlines() or [""])[-1][:300] if res.returncode else ""
        status.open("a").write(f"{time.strftime('%H:%M:%S')} rc={res.returncode} {time.monotonic() - t0:7.0f}s "
                               f"{Path(target).name} | {tail} {err}\n")
    status.open("a").write(f"{time.strftime('%H:%M:%S')} QUEUE_DONE {args.file}\n")
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("sets")
    s.add_argument("--out", required=True)
    s.add_argument("--heldout", action="store_true", help="write heldout.json from the sealed card-sonnet held-out banks; this opens them")
    sc = sub.add_parser("score")
    sc.add_argument("--out", required=True)
    sc.add_argument("--sets", required=True)
    sc.add_argument("--quiet", action="store_true")
    a = sub.add_parser("agg")
    a.add_argument("--out", required=True)
    q = sub.add_parser("queue")
    q.add_argument("--file", required=True)
    q.add_argument("--status", required=True)
    args = ap.parse_args(argv)
    return {"sets": cmd_sets, "score": cmd_score, "agg": cmd_agg, "queue": cmd_queue}[args.cmd](args)


if __name__ == "__main__":
    raise SystemExit(main())
