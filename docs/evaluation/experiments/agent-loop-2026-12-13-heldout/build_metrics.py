"""Build EXP-2026-12-009's data/metrics.json and POINTERS.md from this directory."""
import hashlib
import json
from pathlib import Path

H = Path(__file__).parent
EXP = H.parents[2] / "research/experiments/EXP-2026-12-009-era2-agent-loop-heldout"
REPO = H.parents[3]
TUNING_RECALL = 0.9016  # EXP-2026-12-008, V9 on, exact of answerable (346.2 / 384)

NAMES = {
    "loop|qwen40-35b|ladder|on|16|validator|views|heldout": "loop_ladder",
    "loop|qwen40-35b|today|on|16|validator|views|heldout": "loop_today",
    "loop|qwen40-35b|ladder|on|16|validator+decision|views|heldout": "loop_ladder_decision",
    "loop|qwen40-35b|today|on|16|validator+decision|views|heldout": "loop_today_decision",
    "fast_then_loop|qwen40-35b|ladder|on|16|validator|views|heldout": "fast_then_loop_ladder",
    "fast_then_loop|qwen40-35b|today|on|16|validator|views|heldout": "fast_then_loop_today",
    "planned|qwen40-35b|ladder|on|16|validator|views|heldout": "planned_ladder",
    "planned|qwen40-35b|today|on|16|validator|views|heldout": "planned_today",
}
out: dict = {"arms": {}, "model_free": {}, "totals": {}}
vals: dict = {}
runs = rows = tokens = he = decision_errors = decisions = 0
wall = 0.0
agg = json.loads((H / "loop" / "h_agg.json").read_text())
assert set(agg) == set(NAMES), set(agg) ^ set(NAMES)
for key, name in NAMES.items():
    a = agg[key]
    rights, cw, commits = [], [], []
    for f in a["files"]:
        run = json.loads((H / "loop" / (f + ".json")).read_text())
        scored = json.loads((H / "loop" / (f + ".h.json")).read_text())["summary"]
        assert run["meta"].get("v9", "on") == "on", f
        assert scored["model_less_rate"] <= 0.05, (f, scored["model_less_rate"])
        assert not any("error" in d for r in run["rows"] for d in r.get("decisions") or []), f
        rights.append(scored["right"])
        cw.append(scored["confidently_wrong"])
        commits.append(run["meta"]["commit"])
        runs += 1
        rows += len(run["rows"])
        wall += run["meta"].get("wall_s") or 0
        tokens += sum(r.get("completion_tokens") or 0 for r in run["rows"])
        he += scored["harness_errors"]
        for r in run["rows"]:
            for d in r.get("decisions") or []:
                decisions += 1
                decision_errors += "error" in d
    a["right_by_run"], a["confidently_wrong_by_run"] = rights, cw
    a["exact_of_answerable"] = round(a["right"]["mean"] / a["right_n"], 4)
    vals[f"heldout_{name}_exact_of_answerable"] = {"mean": a["exact_of_answerable"], "std": 0.0, "n": a["repeats"]}
    a["exit_exact_status_share"] = round(sum(v["exact_status"] for v in a["exits"].values()) /
                                         sum(v["n"] for v in a["exits"].values()), 4)
    out["arms"][name] = a
    for m in ("right", "answer_recall", "confidently_wrong", "confidently_wrong_rate", "correct_of_answers_given",
              "model_less", "step_cap_exits"):
        vals[f"heldout_{name}_{m}"] = {"mean": a[m]["mean"], "std": a[m]["sd"], "n": a["repeats"]}
    vals[f"heldout_{name}_exit_exact_status_share"] = {"mean": a["exit_exact_status_share"], "std": 0.0, "n": a["repeats"]}
for posture, name in (("off", "rules_only"), ("fast0", "fast_path_today"), ("fast_ladder", "fast_path_ladder")):
    s = json.loads((H / "nomodel" / f"fast-{posture}_heldout.h.json").read_text())["summary"]
    s = {k: v for k, v in s.items() if k not in ("by_part", "meta")}
    s["exact_of_answerable"] = round(s["right"] / s["right_n"], 4)
    out["model_free"][name] = s
    he += s["harness_errors"]
    rows += s["n"]
    for m in ("right", "answer_recall", "confidently_wrong", "confidently_wrong_rate", "correct_of_answers_given"):
        vals[f"heldout_{name}_{m}"] = {"mean": s[m], "std": 0.0, "n": 1}

p = out["arms"]["loop_ladder"]
ro = out["model_free"]["rules_only"]
h1, h2, h3 = p["exact_of_answerable"], p["confidently_wrong_rate"]["mean"], p["correct_of_answers_given"]["mean"]
out["hypotheses"] = {
    "H1": {"bound": ">= 0.80", "value": h1, "held": h1 >= 0.80},
    "H2": {"bound": "<= 0.12 and not above rules-only", "value": h2, "rules_only": ro["confidently_wrong_rate"],
           "held": h2 <= 0.12 and h2 <= ro["confidently_wrong_rate"]},
    "H3": {"bound": ">= 0.90 (0.85 to 0.90: gate missed, inside tolerance)", "value": h3, "held": h3 >= 0.90},
    "H4": {"bound": f"within 0.10 of {TUNING_RECALL}", "value": h1, "gap": round(TUNING_RECALL - h1, 4),
           "held": h1 >= round(TUNING_RECALL - 0.10, 4)},
    "H5": {"predicted": "0.30 to 0.65", "value": p["exit_exact_status_share"],
           "inside": 0.30 <= p["exit_exact_status_share"] <= 0.65},
    "H6": {"predicted": "planned arm lower on exact answers", "loop": p["right"]["mean"],
           "planned": out["arms"]["planned_ladder"]["right"]["mean"],
           "as_predicted": out["arms"]["planned_ladder"]["right"]["mean"] < p["right"]["mean"]},
}
vals["heldout_gap_to_tuning"] = {"mean": out["hypotheses"]["H4"]["gap"], "std": 0.0, "n": 5}
retaken = sorted(q.name for q in (H / "retaken").rglob("*.json") if not q.name.endswith(".h.json"))
out["totals"] = {"model_runs": runs, "model_free_runs": 3, "question_runs": rows, "harness_errors": he,
                 "wall_clock_hours": round(wall / 3600, 2), "completion_tokens": tokens,
                 "decisions": decisions, "decision_errors": decision_errors, "retaken": retaken}
vals["harness_errors"] = {"mean": he, "std": 0.0, "n": rows}
vals["decision_errors"] = {"mean": decision_errors, "std": 0.0, "n": decisions}
out["manifest_values"] = vals
(EXP / "data" / "metrics.json").write_text(json.dumps(out, indent=1, sort_keys=True) + "\n")
lines = ["# POINTERS — EXP-2026-12-009", "", "Large artifacts live outside `docs/research/`. **Every entry needs a hash.**", "",
         "| Artifact | Path (repo-relative) | Bytes | SHA-256 | What it is |", "|---|---|---|---|---|"]
for q in sorted(H.rglob("*")):
    if q.is_file() and q.suffix in (".json", ".py", ".txt", ".status"):
        d = q.relative_to(H).parts[0]
        kind = {"loop": "held-out run, a model arm", "nomodel": "held-out run, a model-free arm",
                "sets": "the held-out set file", "retaken": "a first take set aside (model-less rows over 5%)"}.get(
            d, "builds this record's metrics" if q.suffix == ".py" else "a run list or its log")
        if q.name.endswith(".h.json"):
            kind += " (scored)"
        elif q.name.startswith("h_"):
            kind += ": summary of the directory"
        lines.append(f"| {q.relative_to(H)} | {q.relative_to(REPO)} | {q.stat().st_size} | sha256:{hashlib.sha256(q.read_bytes()).hexdigest()} | {kind} |")
(EXP / "data" / "POINTERS.md").write_text("\n".join(lines) + "\n")
print(json.dumps(out["totals"]))
print(json.dumps(out["hypotheses"], indent=1))
for k, a in out["arms"].items():
    print(k, a["right_by_run"], a["right"]["mean"], a["exact_of_answerable"], a["confidently_wrong_by_run"],
          a["confidently_wrong_rate"]["mean"], a["correct_of_answers_given"]["mean"], a["exit_exact_status_share"],
          a["step_cap_exits"]["mean"], a["model_less"]["max"], sorted(set(a["commits"])), json.dumps(a["exits"]))
for k, s in out["model_free"].items():
    print(k, s["right"], s["exact_of_answerable"], s["confidently_wrong"], s["confidently_wrong_rate"], s["correct_of_answers_given"])
print("\n".join(f"    {k}: {{mean: {v['mean']}, std: {v['std']}, n: {v['n']}}}" for k, v in sorted(vals.items())))
