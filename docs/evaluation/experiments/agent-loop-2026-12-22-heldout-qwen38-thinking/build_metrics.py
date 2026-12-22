"""Build EXP-2026-12-012's data/metrics.json and POINTERS.md from this directory."""
import hashlib
import json
from pathlib import Path

H = Path(__file__).parent
EXP = H.parents[2] / "research/experiments/EXP-2026-12-012-era2-agent-loop-heldout-qwen38-thinking"
REPO = H.parents[3]
OFF = {"right": 311.8, "confidently_wrong": 40.0, "correct_of_answers_given": 0.8970, "step_cap_exits": 1.6}  # EXP-2026-12-011
QWEN40 = {"right": 320.0, "confidently_wrong": 24.4, "correct_of_answers_given": 0.9473}  # EXP-2026-12-009
out: dict = {"arms": {}, "totals": {}}
vals: dict = {}
runs = rows = tokens = he = 0
wall = 0.0
commits = set()
agg = json.loads((H / "loop" / "h_agg.json").read_text())
assert len(agg) == 1, list(agg)
for key, a in agg.items():
    assert key.split("|")[1:4] == ["qwen38-27b", "ladder", "on"], key
    name = "loop_ladder_thinking_on"
    rights, cw = [], []
    for f in a["files"]:
        run = json.loads((H / "loop" / (f + ".json")).read_text())
        s = json.loads((H / "loop" / (f + ".h.json")).read_text())["summary"]
        assert run["meta"]["v9"] == "on" and run["meta"]["model"] == "qwen38-27b", f
        assert s["model_less_rate"] <= 0.05, f
        rights.append(s["right"])
        cw.append(s["confidently_wrong"])
        runs += 1
        rows += len(run["rows"])
        wall += run["meta"].get("wall_s") or 0
        tokens += sum(r.get("completion_tokens") or 0 for r in run["rows"])
        he += s["harness_errors"]
        commits.add(run["meta"]["commit"])
    a["right_by_run"], a["confidently_wrong_by_run"] = rights, cw
    a["exact_of_answerable"] = round(a["right"]["mean"] / a["right_n"], 4)
    a["exit_exact_status_share"] = round(sum(v["exact_status"] for v in a["exits"].values()) /
                                         sum(v["n"] for v in a["exits"].values()), 4)
    out["arms"][name] = a
    for m in ("right", "confidently_wrong", "confidently_wrong_rate", "correct_of_answers_given", "model_less",
              "step_cap_exits"):
        vals[f"heldout_qwen38_{name}_{m}"] = {"mean": a[m]["mean"], "std": a[m]["sd"], "n": a["repeats"]}
    for m in ("exact_of_answerable", "exit_exact_status_share"):
        vals[f"heldout_qwen38_{name}_{m}"] = {"mean": a[m], "std": 0.0, "n": a["repeats"]}
p = out["arms"]["loop_ladder_thinking_on"]
r, c, g, sc = (p[m]["mean"] for m in ("right", "confidently_wrong", "correct_of_answers_given", "step_cap_exits"))
out["predictions"] = {
    "P1": {"predicted": "within 6 of thinking off's 311.8", "value": r, "difference": round(r - OFF["right"], 2),
           "as_predicted": abs(r - OFF["right"]) <= 6},
    "P2": {"predicted": "below thinking off's 40.0", "value": c, "as_predicted": c < OFF["confidently_wrong"]},
    "P3": {"predicted": "above thinking off's 0.8970", "value": g, "reaches_0_90": g >= 0.90,
           "as_predicted": g > OFF["correct_of_answers_given"]},
    "P4": {"predicted": "above thinking off's 1.6", "value": sc, "as_predicted": sc > OFF["step_cap_exits"]},
}
gap_all = QWEN40["right"] - OFF["right"]
out["gap"] = {"exact_gap_thinking_off_to_qwen40": round(gap_all, 2), "exact_closed_by_thinking": round(r - OFF["right"], 2),
              "exact_left": round(QWEN40["right"] - r, 2),
              "cw_gap_thinking_off_to_qwen40": round(OFF["confidently_wrong"] - QWEN40["confidently_wrong"], 2),
              "cw_closed_by_thinking": round(OFF["confidently_wrong"] - c, 2),
              "cw_left": round(c - QWEN40["confidently_wrong"], 2)}
vals["heldout_qwen38_thinking_on_minus_off_right"] = {"mean": round(r - OFF["right"], 2), "std": 0.0, "n": 5}
vals["heldout_qwen38_thinking_on_minus_off_confidently_wrong"] = {"mean": round(c - OFF["confidently_wrong"], 2), "std": 0.0, "n": 5}
out["totals"] = {"runs": runs, "question_runs": rows, "harness_errors": he, "wall_clock_hours": round(wall / 3600, 2),
                 "completion_tokens": tokens, "commits": sorted(commits)}
vals["harness_errors"] = {"mean": he, "std": 0.0, "n": rows}
out["manifest_values"] = vals
(EXP / "data" / "metrics.json").write_text(json.dumps(out, indent=1, sort_keys=True) + "\n")
lines = ["# POINTERS — EXP-2026-12-012", "", "Large artifacts live outside `docs/research/`. **Every entry needs a hash.**", "",
         "| Artifact | Path (repo-relative) | Bytes | SHA-256 | What it is |", "|---|---|---|---|---|"]
for q in sorted(H.rglob("*")):
    if q.is_file() and q.suffix in (".json", ".py", ".txt", ".status"):
        kind = "held-out run, Qwen 3.8 27B, thinking on" if q.relative_to(H).parts[0] == "loop" else (
            "builds this record's metrics" if q.suffix == ".py" else "the run list or its log")
        if q.name.endswith(".h.json"):
            kind += " (scored)"
        elif q.name.startswith("h_"):
            kind += ": summary of the directory"
        lines.append(f"| {q.relative_to(H)} | {q.relative_to(REPO)} | {q.stat().st_size} | sha256:{hashlib.sha256(q.read_bytes()).hexdigest()} | {kind} |")
(EXP / "data" / "POINTERS.md").write_text("\n".join(lines) + "\n")
print(json.dumps(out["totals"]))
print(json.dumps(out["predictions"]))
print(json.dumps(out["gap"]))
print("\n".join(f"    {k}: {{mean: {v['mean']}, std: {v['std']}, n: {v['n']}}}" for k, v in sorted(vals.items())))
