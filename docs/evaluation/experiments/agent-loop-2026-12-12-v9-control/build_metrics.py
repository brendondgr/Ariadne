"""Build EXP-2026-12-008's data/metrics.json and POINTERS.md from this directory."""
import hashlib
import json
from pathlib import Path

H = Path(__file__).parent
EXP = H.parents[2] / "research/experiments/EXP-2026-12-008-era2-agent-loop-v9-control"
REPO = H.parents[3]
out: dict = {"arms": {}, "first_six": {}, "v9": {}, "totals": {}}
vals: dict = {}
runs = rows = tokens = 0
wall = 0.0
for arm in ("off", "on"):
    a = next(iter(json.loads((H / arm / "h_agg.json").read_text()).values()))
    fired = with_gold = 0
    rights = []
    for f in a["files"]:
        run = json.loads((H / arm / (f + ".json")).read_text())
        assert run["meta"]["v9"] == arm, (f, run["meta"]["v9"])
        scored = json.loads((H / arm / (f + ".h.json")).read_text())
        pq = scored["per_question"]
        outcome = {q["case_id"]: q["outcome"] for q in (pq.values() if isinstance(pq, dict) else pq)}
        rights.append(scored["summary"]["right"])
        runs += 1
        rows += len(run["rows"])
        wall += run["meta"].get("wall_s") or 0
        tokens += sum(r.get("completion_tokens") or 0 for r in run["rows"])
        for r in run["rows"]:
            if any(v.get("rule") == "V9" for v in r.get("verdicts") or []):
                fired += 1
                with_gold += outcome[r["case_id"]] != "right_exit"
    a["right_by_run"] = rights
    a["harness_errors"] = sum(1 for f in a["files"] for r in json.loads((H / arm / (f + ".json")).read_text())["rows"]
                              if r.get("status") == "harness_error")
    a["exit_exact_status_share"] = round(sum(v["exact_status"] for v in a["exits"].values()) /
                                         sum(v["n"] for v in a["exits"].values()), 4)
    out["arms"]["v9_" + arm] = a
    out["first_six"]["v9_" + arm] = round(sum(rights[:3]) / 3, 4)
    out["v9"]["v9_" + arm] = {"fired": fired, "fired_on_a_question_with_an_answer": with_gold}
    for m in ("right", "confidently_wrong", "correct_of_answers_given", "model_less", "step_cap_exits"):
        vals[f"card_ladder_v9_{arm}_{m}"] = {"mean": a[m]["mean"], "std": a[m]["sd"], "n": a["repeats"]}
    vals[f"card_ladder_v9_{arm}_right_first_three"] = {"mean": out["first_six"]["v9_" + arm], "std": 0.0, "n": 3}
    vals[f"card_ladder_v9_{arm}_exit_exact_status_share"] = {"mean": a["exit_exact_status_share"], "std": 0.0,
                                                             "n": a["repeats"]}
    vals[f"card_ladder_v9_{arm}_exit_insufficient_exact_status"] = {
        "mean": a["exits"]["insufficient"]["exact_status"], "std": 0.0, "n": a["repeats"]}
vals["v9_on_fired_with_answer"] = {"mean": out["v9"]["v9_on"]["fired_on_a_question_with_an_answer"], "std": 0.0, "n": 5}
d6 = round(out["first_six"]["v9_off"] - out["first_six"]["v9_on"], 4)
d10 = round(out["arms"]["v9_off"]["right"]["mean"] - out["arms"]["v9_on"]["right"]["mean"], 4)
out["hypotheses"] = {"H1": {"bound": "V9-on exact no more than 3 below V9-off, first six runs", "drop": d6, "held": d6 <= 3},
                     "all_ten_runs_drop": d10}
vals["right_drop_first_six"] = {"mean": d6, "std": 0.0, "n": 3}
vals["right_drop_all_ten"] = {"mean": d10, "std": 0.0, "n": 5}
he = sum(a["harness_errors"] for a in out["arms"].values())
out["totals"] = {"model_runs": runs, "question_runs": rows, "harness_errors": he,
                 "wall_clock_hours": round(wall / 3600, 2), "completion_tokens": tokens}
vals["harness_errors"] = {"mean": he, "std": 0.0, "n": rows}
out["manifest_values"] = vals
(EXP / "data" / "metrics.json").write_text(json.dumps(out, indent=1, sort_keys=True) + "\n")
lines = ["# POINTERS — EXP-2026-12-008", "", "Large artifacts live outside `docs/research/`. **Every entry needs a hash.**", "",
         "| Artifact | Path (repo-relative) | Bytes | SHA-256 | What it is |", "|---|---|---|---|---|"]
for p in sorted(H.rglob("*")):
    if p.is_file() and p.suffix in (".json", ".py", ".txt", ".status"):
        d = p.relative_to(H).parts[0]
        kind = {"off": "tuning-bank run, V9 off", "on": "tuning-bank run, V9 on"}.get(
            d, "builds this record's metrics" if p.suffix == ".py" else "a run list or its log")
        if p.name.endswith(".h.json"):
            kind += " (scored)"
        elif p.name.startswith("h_"):
            kind += ": summary of the directory"
        lines.append(f"| {p.relative_to(H)} | {p.relative_to(REPO)} | {p.stat().st_size} | sha256:{hashlib.sha256(p.read_bytes()).hexdigest()} | {kind} |")
(EXP / "data" / "POINTERS.md").write_text("\n".join(lines) + "\n")
print(json.dumps(out["totals"]), json.dumps(out["hypotheses"]), json.dumps(out["v9"]))
for k in ("v9_off", "v9_on"):
    a = out["arms"][k]
    print(k, a["right_by_run"], a["right"]["mean"], a["confidently_wrong"]["mean"], a["correct_of_answers_given"]["mean"],
          a["step_cap_exits"]["mean"], a["exit_exact_status_share"], json.dumps(a["exits"]))
print("\n".join(f"    {k}: {{mean: {v['mean']}, std: {v['std']}, n: {v['n']}}}" for k, v in sorted(vals.items())))
