"""Build EXP-2026-12-006's data/metrics.json and POINTERS.md from this directory."""
import collections
import hashlib
import json
import statistics
from pathlib import Path

H = Path(__file__).parent
EXP = H.parents[2] / "research/experiments/EXP-2026-12-006-era2-agent-loop-qwen40-planned"
REPO = H.parents[3]
out: dict = {"arms": {}, "totals": {}}
vals: dict = {}
runs = rows = fallback = harness = 0
wall = 0.0
agg = json.loads((H / "dev" / "h_agg.json").read_text())
for key, a in agg.items():
    look = key.split("|")[2]
    n = f"dev_planned_qwen40_{look}"
    files = [json.loads((H / "dev" / (f + ".json")).read_text()) for f in a["files"]]
    fb = []
    for f in files:
        c = collections.Counter(str(r.get("drafter")) for r in f["rows"])
        fb.append(len(f["rows"]) - c["OpenAICompatibleDrafter"])
        runs += 1
        rows += len(f["rows"])
        wall += f["meta"].get("wall_s") or 0
        harness += sum(1 for r in f["rows"] if r.get("status") == "harness_error")
    fallback += sum(fb)
    a["plan_from_rules"] = {"mean": round(statistics.mean(fb), 4), "min": min(fb), "max": max(fb),
                            "sd": round(statistics.pstdev(fb), 4)}
    a["p50_all_rows_s"] = round(statistics.mean(
        statistics.median(r["wall_s"] for r in f["rows"] if r.get("wall_s") is not None) for f in files), 3)
    out["arms"][n] = a
    for m in ("bank_coverage", "right", "confidently_wrong", "correct_of_answers_given", "plan_from_rules"):
        vals[f"{n}_{m}"] = {"mean": a[m]["mean"], "std": a[m]["sd"], "n": a["repeats"]}
out["totals"] = {"model_runs": runs, "question_runs": rows, "harness_errors": harness,
                 "plans_from_rules": fallback, "plans_from_rules_share": round(fallback / rows, 4),
                 "wall_clock_hours": round(wall / 3600, 2)}
vals["harness_errors"] = {"mean": harness, "std": 0.0, "n": rows}
vals["plans_from_rules"] = {"mean": fallback, "std": 0.0, "n": rows}
vals["model_runs"] = {"mean": runs, "std": 0.0, "n": 1}
out["manifest_values"] = vals
(EXP / "data").mkdir(exist_ok=True)
(EXP / "data" / "metrics.json").write_text(json.dumps(out, indent=1, sort_keys=True) + "\n")
lines = ["# POINTERS — EXP-2026-12-006", "", "Large artifacts live outside `docs/research/`. **Every entry needs a hash.**", "",
         "| Artifact | Path (repo-relative) | Bytes | SHA-256 | What it is |", "|---|---|---|---|---|"]
for p in sorted(H.rglob("*")):
    if p.is_file() and p.suffix in (".json", ".py", ".txt", ".status"):
        kind = "dev run" if p.parent.name == "dev" else "queue and builder"
        if p.name.endswith(".h.json"):
            kind += " (scored)"
        elif p.name.startswith("h_"):
            kind = "summary of the dev runs"
        lines.append(f"| {p.relative_to(H)} | {p.relative_to(REPO)} | {p.stat().st_size} | sha256:{hashlib.sha256(p.read_bytes()).hexdigest()} | {kind} |")
(EXP / "data" / "POINTERS.md").write_text("\n".join(lines) + "\n")
print(json.dumps(out["totals"]))
print("\n".join(f"    {k}: {{mean: {v['mean']}, std: {v['std']}, n: {v['n']}}}" for k, v in sorted(vals.items())))
