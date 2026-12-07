"""Build EXP-2026-12-004's data/metrics.json, the manifest's metric block and POINTERS.md from phase_h."""
import hashlib
import json
import statistics
from pathlib import Path

H = Path(__file__).parent
EXP = H.parents[3] / "research/experiments/EXP-2026-12-004-era2-agent-loop-open-sets"
REPO = H.parents[4]
out: dict = {"arms": {}, "no_model": {}, "totals": {}}
vals: dict = {}


def short(key: str) -> str:
    arm, model, look, _think, _steps, stop, form, st = key.split("|")
    m = "qwen" if model.startswith("qwen") else "gemma"
    name = f"{st}_{arm}_{m}_{look}"
    if stop != "validator":
        name += "_stop_" + stop.replace("+", "_")
    if form != "views" or st == "overcap":
        name += "_form_" + form
    return name


runs = rows = tokens = 0
wall = 0.0
for st in ("dev", "card", "overcap"):
    agg = json.loads((H / st / "h_agg.json").read_text())
    for key, a in agg.items():
        n = short(key)
        files = [json.loads((H / st / (f + ".json")).read_text()) for f in a["files"]]
        p50 = []
        for f in files:
            w = sorted(r["wall_s"] for r in f["rows"] if r.get("wall_s") is not None)
            p50.append(statistics.median(w))
            runs += 1
            rows += len(f["rows"])
            wall += f["meta"].get("wall_s") or 0
            tokens += sum(r.get("completion_tokens") or 0 for r in f["rows"])
        a["p50_all_rows_s"] = round(statistics.mean(p50), 3)
        a["harness_errors"] = sum(1 for f in files for r in f["rows"] if r.get("status") == "harness_error")
        out["arms"][n] = a
        for m in ("bank_coverage", "right", "confidently_wrong", "correct_of_answers_given", "model_less",
                  "complete_lists", "answer_recall"):
            if isinstance(a.get(m), dict) and (m not in ("complete_lists", "answer_recall") or st == "overcap"):
                vals[f"{n}_{m}"] = {"mean": a[m]["mean"], "std": a[m]["sd"], "n": a["repeats"]}
        if st == "card":
            ex = a["exits"]
            tot = sum(v["n"] for v in ex.values())
            share = round(sum(v["exact_status"] for v in ex.values()) / tot, 4)
            a["exit_exact_status_share"] = share
            a["exact_answer_share"] = round(a["right"]["mean"] / a["right_n"], 4)
            vals[f"{n}_exit_exact_status_share"] = {"mean": share, "std": 0.0, "n": a["repeats"]}
for k, v in json.loads((H / "nomodel" / "h_summary.json").read_text()).items():
    out["no_model"][k] = {m: v.get(m) for m in ("n", "right_n", "bank_coverage", "right", "confidently_wrong",
                                                "correct_of_answers_given", "latency_s")}
    n = "nomodel_" + k.replace("-", "_")
    for m in ("bank_coverage", "right", "confidently_wrong"):
        if v.get(m) is not None:
            vals[f"{n}_{m}"] = {"mean": v[m], "std": 0.0, "n": 1}
he = sum(a["harness_errors"] for a in out["arms"].values())
out["totals"] = {"model_runs": runs, "question_runs": rows, "harness_errors": he,
                 "wall_clock_hours": round(wall / 3600, 2), "completion_tokens": tokens}
vals["harness_errors"] = {"mean": he, "std": 0.0, "n": rows}
vals["model_runs"] = {"mean": runs, "std": 0.0, "n": 1}
out["manifest_values"] = vals
(EXP / "data").mkdir(exist_ok=True)
(EXP / "data" / "metrics.json").write_text(json.dumps(out, indent=1, sort_keys=True) + "\n")
lines = ["# POINTERS — EXP-2026-12-004", "", "Large artifacts live outside `docs/research/`. **Every entry needs a hash.**", "",
         "| Artifact | Path (repo-relative) | Bytes | SHA-256 | What it is |", "|---|---|---|---|---|"]
what = {"sets": "question set", "nomodel": "arm with no model", "dev": "dev sitting", "card": "tuning-bank sitting",
        "overcap": "over-cap list sitting"}
for p in sorted(H.rglob("*")):
    if p.is_file() and p.suffix in (".json", ".py"):
        rel = p.relative_to(REPO)
        d = p.relative_to(H).parts[0]
        kind = what.get(d, "builds this record's metrics")
        if p.name.endswith(".h.json"):
            kind += " (scored)"
        elif p.name.startswith("h_"):
            kind += "s: summary of the directory"
        lines.append(f"| {p.relative_to(H)} | {rel} | {p.stat().st_size} | sha256:{hashlib.sha256(p.read_bytes()).hexdigest()} | {kind} |")
(EXP / "data" / "POINTERS.md").write_text("\n".join(lines) + "\n")
print(json.dumps(out["totals"]))
print("\n".join(f"    {k}: {{mean: {v['mean']}, std: {v['std']}, n: {v['n']}}}" for k, v in sorted(vals.items())))
