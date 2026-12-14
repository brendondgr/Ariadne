"""Build EXP-2026-12-010's data/metrics.json and POINTERS.md from this directory."""
import collections
import hashlib
import json
from pathlib import Path

H = Path(__file__).parent
EXP = H.parents[2] / "research/experiments/EXP-2026-12-010-era2-agent-loop-heldout-v9-control"
REPO = H.parents[3]
out: dict = {"part_a": {}, "part_b": {}, "part_c": {}, "totals": {}}
vals: dict = {}
runs = rows = tokens = he = 0
wall = 0.0
commits = set()


def load(d, f):
    global runs, rows, tokens, wall, he
    run = json.loads((H / d / (f + ".json")).read_text())
    scored = json.loads((H / d / (f + ".h.json")).read_text())
    runs += 1
    rows += len(run["rows"])
    wall += run["meta"].get("wall_s") or 0
    tokens += sum(r.get("completion_tokens") or 0 for r in run["rows"])
    he += scored["summary"]["harness_errors"]
    commits.add(run["meta"]["commit"])
    return run, scored


for arm in ("off", "on"):
    a = next(iter(json.loads((H / arm / "h_agg.json").read_text()).values()))
    fired = with_gold = 0
    rights, cw = [], []
    for f in a["files"]:
        run, scored = load(arm, f)
        assert run["meta"]["v9"] == arm, f
        assert scored["summary"]["model_less_rate"] <= 0.05, f
        pq = scored["per_question"]
        outcome = {q["case_id"]: q["outcome"] for q in (pq.values() if isinstance(pq, dict) else pq)}
        rights.append(scored["summary"]["right"])
        cw.append(scored["summary"]["confidently_wrong"])
        for r in run["rows"]:
            if any(v.get("rule") == "V9" for v in r.get("verdicts") or []):
                fired += 1
                with_gold += outcome[r["case_id"]] != "right_exit"
    a["right_by_run"], a["confidently_wrong_by_run"] = rights, cw
    a["v9_fired"], a["v9_fired_on_a_question_with_an_answer"] = fired, with_gold
    a["exit_exact_status_share"] = round(sum(v["exact_status"] for v in a["exits"].values()) /
                                         sum(v["n"] for v in a["exits"].values()), 4)
    out["part_a"]["v9_" + arm] = a
    for m in ("right", "confidently_wrong", "correct_of_answers_given", "model_less", "step_cap_exits"):
        vals[f"heldout_ladder_v9_{arm}_{m}"] = {"mean": a[m]["mean"], "std": a[m]["sd"], "n": a["repeats"]}
    vals[f"heldout_ladder_v9_{arm}_exit_insufficient_exact_status"] = {
        "mean": a["exits"]["insufficient"]["exact_status"], "std": 0.0, "n": a["repeats"]}
    vals[f"heldout_ladder_v9_{arm}_exit_exact_status_share"] = {"mean": a["exit_exact_status_share"], "std": 0.0,
                                                                "n": a["repeats"]}
off, on = out["part_a"]["v9_off"], out["part_a"]["v9_on"]
d_right = round(off["right"]["mean"] - on["right"]["mean"], 4)
d_ins = round(on["exits"]["insufficient"]["exact_status"] - off["exits"]["insufficient"]["exact_status"], 4)
d_cw = round(off["confidently_wrong"]["mean"] - on["confidently_wrong"]["mean"], 4)
vals["heldout_right_off_minus_on"] = {"mean": d_right, "std": 0.0, "n": 5}
vals["heldout_confidently_wrong_off_minus_on"] = {"mean": d_cw, "std": 0.0, "n": 5}

probe: dict = {}
for arm in ("off", "on"):
    per = collections.defaultdict(lambda: {"right": 0, "n": 0, "status": collections.Counter(), "calls": [], "v9_fired": 0,
                                           "first_call": collections.Counter()})
    for p in sorted((H / f"probe_{arm}").glob("*.h.json")):
        run, scored = load(f"probe_{arm}", p.name[:-7])
        assert run["meta"]["v9"] == arm, p
        pq = scored["per_question"]
        for q in (pq.values() if isinstance(pq, dict) else pq):
            per[q["case_id"]]["n"] += 1
            per[q["case_id"]]["right"] += q["outcome"] == "right"
        for r in run["rows"]:
            e = per[r["case_id"]]
            e["status"][r.get("status")] += 1
            e["calls"].append(r.get("model_calls") or 0)
            e["v9_fired"] += any(v.get("rule") == "V9" for v in r.get("verdicts") or [])
            tc = r.get("tool_calls") or []
            e["first_call"][json.dumps(tc[0], sort_keys=True) if tc else "none"] += 1
    for c, e in per.items():
        probe.setdefault(c, {})["v9_" + arm] = {
            "right": e["right"], "n": e["n"], "status": dict(e["status"]), "v9_fired": e["v9_fired"],
            "mean_model_calls": round(sum(e["calls"]) / len(e["calls"]), 2),
            "distinct_first_calls": len(e["first_call"]), "modal_first_call_runs": e["first_call"].most_common(1)[0][1],
            "modal_first_call": e["first_call"].most_common(1)[0][0]}
        vals[f"probe_{c}_v9_{arm}_right"] = {"mean": e["right"], "std": 0.0, "n": e["n"]}
for c, e in probe.items():
    e["same_modal_first_call"] = e["v9_off"]["modal_first_call"] == e["v9_on"]["modal_first_call"]
out["part_b"] = probe
tot_off = sum(e["v9_off"]["right"] for e in probe.values())
tot_on = sum(e["v9_on"]["right"] for e in probe.values())
vals["probe_right_v9_off"] = {"mean": tot_off, "std": 0.0, "n": 60}
vals["probe_right_v9_on"] = {"mean": tot_on, "std": 0.0, "n": 60}

dec = []
for p in sorted((H / "decision").glob("*.h.json")):
    run, scored = load("decision", p.name[:-7])
    ds = [d for r in run["rows"] for d in r.get("decisions") or []]
    assert not any("error" in d for d in ds), p
    s = scored["summary"]
    dec.append({"file": p.name[:-7], "right": s["right"], "confidently_wrong": s["confidently_wrong"],
                "correct_of_answers_given": s["correct_of_answers_given"], "model_less": s["model_less"],
                "decisions": len(ds), "decision_errors": 0})
out["part_c"] = {"runs": dec, "exp_009_runs_1_to_3_right": [296, 288, 287],
                 "all_five_right_mean": round((296 + 288 + 287 + sum(d["right"] for d in dec)) / 5, 4)}
vals["heldout_loop_today_decision_right_r4_r5"] = {"mean": round(sum(d["right"] for d in dec) / len(dec), 4), "std": 0.0, "n": len(dec)}
vals["heldout_loop_today_decision_right_five"] = {"mean": out["part_c"]["all_five_right_mean"], "std": 0.0, "n": 5}

out["predictions"] = {
    "P1": {"predicted": "off minus on, exact, between 0 and 9", "value": d_right, "as_predicted": 0 <= d_right <= 9},
    "P2": {"predicted": "nothing-in-graph exact status, on at least 4 above off", "value": d_ins, "as_predicted": d_ins >= 4},
    "P3": {"predicted": "confidently wrong, on below off", "value": d_cw, "as_predicted": d_cw > 0},
    "P4": {"predicted": "each probe question right more often with V9 off",
           "value": {c: [e["v9_off"]["right"], e["v9_on"]["right"]] for c, e in probe.items()},
           "as_predicted": all(e["v9_off"]["right"] > e["v9_on"]["right"] for e in probe.values())},
}
out["totals"] = {"runs": runs, "question_runs": rows, "harness_errors": he, "wall_clock_hours": round(wall / 3600, 2),
                 "completion_tokens": tokens, "commits": sorted(commits)}
vals["harness_errors"] = {"mean": he, "std": 0.0, "n": rows}
out["manifest_values"] = vals
(EXP / "data" / "metrics.json").write_text(json.dumps(out, indent=1, sort_keys=True) + "\n")
lines = ["# POINTERS — EXP-2026-12-010", "", "Large artifacts live outside `docs/research/`. **Every entry needs a hash.**", "",
         "| Artifact | Path (repo-relative) | Bytes | SHA-256 | What it is |", "|---|---|---|---|---|"]
for q in sorted(H.rglob("*")):
    if q.is_file() and q.suffix in (".json", ".py", ".txt", ".status"):
        d = q.relative_to(H).parts[0]
        kind = {"off": "held-out run, V9 off", "on": "held-out run, V9 on", "probe_off": "three-question probe, V9 off",
                "probe_on": "three-question probe, V9 on", "decision": "held-out run, decision stop rule, today's look-up"}.get(
            d, "builds this record's metrics" if q.suffix == ".py" else "the run list or its log")
        if q.name.endswith(".h.json"):
            kind += " (scored)"
        elif q.name.startswith("h_"):
            kind += ": summary of the directory"
        lines.append(f"| {q.relative_to(H)} | {q.relative_to(REPO)} | {q.stat().st_size} | sha256:{hashlib.sha256(q.read_bytes()).hexdigest()} | {kind} |")
(EXP / "data" / "POINTERS.md").write_text("\n".join(lines) + "\n")
print(json.dumps(out["totals"]))
print(json.dumps(out["predictions"]))
for k in ("v9_off", "v9_on"):
    a = out["part_a"][k]
    print(k, a["right_by_run"], a["right"], a["confidently_wrong_by_run"], a["confidently_wrong"]["sd"],
          a["correct_of_answers_given"]["mean"], a["step_cap_exits"]["mean"], a["exit_exact_status_share"], a["v9_fired"],
          a["v9_fired_on_a_question_with_an_answer"], json.dumps(a["exits"]))
print(json.dumps({c: {k: (v if not isinstance(v, dict) else {x: v[x] for x in v if x != "modal_first_call"}) for k, v in e.items()} for c, e in probe.items()}))
print(json.dumps(out["part_c"]))
print("\n".join(f"    {k}: {{mean: {v['mean']}, std: {v['std']}, n: {v['n']}}}" for k, v in sorted(vals.items())))
