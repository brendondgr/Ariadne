"""Build EXP-2026-12-011's data/metrics.json and POINTERS.md from this directory."""
import hashlib
import json
from pathlib import Path

H = Path(__file__).parent
EXP = H.parents[2] / "research/experiments/EXP-2026-12-011-era2-agent-loop-heldout-second-model"
REPO = H.parents[3]
QWEN40 = {"exact_of_answerable": 0.8914, "right": 320.0, "right_today": 280.6}  # EXP-2026-12-009
out: dict = {"arms": {}, "totals": {}}
vals: dict = {}
runs = rows = tokens = he = 0
wall = 0.0
commits = set()
agg = json.loads((H / "loop" / "h_agg.json").read_text())
for key, a in agg.items():
    name = "loop_" + key.split("|")[2]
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
p, t = out["arms"]["loop_ladder"], out["arms"]["loop_today"]
gap = round(QWEN40["exact_of_answerable"] - p["exact_of_answerable"], 4)
out["predictions"] = {
    "P1": {"predicted": ">= 0.80 and within 0.05 of Qwen 4.0 35B's 0.8914", "value": p["exact_of_answerable"], "gap": gap,
           "as_predicted": p["exact_of_answerable"] >= 0.80 and abs(gap) <= 0.05},
    "P2": {"predicted": "<= 0.12", "value": p["confidently_wrong_rate"]["mean"],
           "as_predicted": p["confidently_wrong_rate"]["mean"] <= 0.12},
    "P3": {"predicted": ">= 0.90", "value": p["correct_of_answers_given"]["mean"],
           "as_predicted": p["correct_of_answers_given"]["mean"] >= 0.90},
    "P4": {"predicted": "ladder above today's look-up on exact answers", "ladder": p["right"]["mean"],
           "today": t["right"]["mean"], "as_predicted": p["right"]["mean"] > t["right"]["mean"]},
}
vals["heldout_qwen38_gap_to_qwen40"] = {"mean": gap, "std": 0.0, "n": 5}
out["totals"] = {"runs": runs, "question_runs": rows, "harness_errors": he, "wall_clock_hours": round(wall / 3600, 2),
                 "completion_tokens": tokens, "commits": sorted(commits)}
vals["harness_errors"] = {"mean": he, "std": 0.0, "n": rows}
out["manifest_values"] = vals
(EXP / "data" / "metrics.json").write_text(json.dumps(out, indent=1, sort_keys=True) + "\n")
lines = ["# POINTERS — EXP-2026-12-011", "", "Large artifacts live outside `docs/research/`. **Every entry needs a hash.**", "",
         "| Artifact | Path (repo-relative) | Bytes | SHA-256 | What it is |", "|---|---|---|---|---|"]
for q in sorted(H.rglob("*")):
    if q.is_file() and q.suffix in (".json", ".py", ".txt", ".status"):
        kind = "held-out run, Qwen 3.8 27B" if q.relative_to(H).parts[0] == "loop" else (
            "builds this record's metrics" if q.suffix == ".py" else "the run list or its log")
        if q.name.endswith(".h.json"):
            kind += " (scored)"
        elif q.name.startswith("h_"):
            kind += ": summary of the directory"
        lines.append(f"| {q.relative_to(H)} | {q.relative_to(REPO)} | {q.stat().st_size} | sha256:{hashlib.sha256(q.read_bytes()).hexdigest()} | {kind} |")
(EXP / "data" / "POINTERS.md").write_text("\n".join(lines) + "\n")
print(json.dumps(out["totals"]))
print(json.dumps(out["predictions"]))
print("\n".join(f"    {k}: {{mean: {v['mean']}, std: {v['std']}, n: {v['n']}}}" for k, v in sorted(vals.items())))
