"""Build EXP-2026-12-007's data/metrics.json, the manifest's metric block and POINTERS.md from this directory."""
import hashlib
import json
from pathlib import Path

H = Path(__file__).parent
BASE = H.parent / "agent-loop-2026-12-07-qwen40"
EXP = H.parents[2] / "research/experiments/EXP-2026-12-007-era2-agent-loop-exits-v9"
REPO = H.parents[3]
out: dict = {"arms": {}, "baseline": {}, "hypotheses": {}, "v9": {}, "retaken": {}, "totals": {}}
vals: dict = {}


def short(key: str) -> str:
    arm, _model, look, _think, _steps, _stop, _form, st = key.split("|")
    return f"{st}_{arm}_qwen40_{look}_v9"


def exits_share(a: dict) -> float:
    ex = a["exits"]
    return round(sum(v["exact_status"] for v in ex.values()) / sum(v["n"] for v in ex.values()), 4)


def v9_fired(row: dict) -> bool:
    return any(v.get("rule") == "V9" for v in row.get("verdicts") or [])


runs = rows = tokens = 0
wall = 0.0
for st in ("dev", "card"):
    agg = json.loads((H / st / "h_agg.json").read_text())
    base = json.loads((BASE / st / "h_agg.json").read_text())
    for key, a in agg.items():
        n = short(key)
        b = base[key]
        fired = with_gold = 0
        for f in a["files"]:
            run = json.loads((H / st / (f + ".json")).read_text())
            scored = json.loads((H / st / (f + ".h.json")).read_text())["per_question"]
            outcome = {q["case_id"]: q["outcome"] for q in (scored.values() if isinstance(scored, dict) else scored)}
            runs += 1
            rows += len(run["rows"])
            wall += run["meta"].get("wall_s") or 0
            tokens += sum(r.get("completion_tokens") or 0 for r in run["rows"])
            for r in run["rows"]:
                if v9_fired(r):
                    fired += 1
                    with_gold += outcome[r["case_id"]] != "right_exit"
        a["harness_errors"] = sum(
            1 for f in a["files"] for r in json.loads((H / st / (f + ".json")).read_text())["rows"]
            if r.get("status") == "harness_error")
        out["arms"][n] = a
        out["v9"][n] = {"fired_per_run": round(fired / a["repeats"], 2),
                        "fired_on_a_question_with_an_answer_per_run": round(with_gold / a["repeats"], 2)}
        out["baseline"][n] = {m: b[m]["mean"] for m in ("right", "confidently_wrong", "correct_of_answers_given",
                                                       "step_cap_exits")}
        for m in ("bank_coverage", "right", "confidently_wrong", "correct_of_answers_given", "model_less",
                  "step_cap_exits"):
            if isinstance(a.get(m), dict) and a[m].get("mean") is not None:
                vals[f"{n}_{m}"] = {"mean": a[m]["mean"], "std": a[m]["sd"], "n": a["repeats"]}
        vals[f"{n}_right_change"] = {"mean": round(a["right"]["mean"] - b["right"]["mean"], 4), "std": 0.0,
                                     "n": a["repeats"]}
        vals[f"{n}_v9_fired_with_answer_per_run"] = {
            "mean": out["v9"][n]["fired_on_a_question_with_an_answer_per_run"], "std": 0.0, "n": a["repeats"]}
        if st == "card":
            a["exit_exact_status_share"] = exits_share(a)
            out["baseline"][n]["exits"] = b["exits"]
            out["baseline"][n]["exit_exact_status_share"] = exits_share(b)
            vals[f"{n}_exit_exact_status_share"] = {"mean": a["exit_exact_status_share"], "std": 0.0,
                                                    "n": a["repeats"]}
            for kind, v in a["exits"].items():
                vals[f"{n}_exit_{kind}_exact_status"] = {"mean": v["exact_status"], "std": 0.0, "n": a["repeats"]}

A = out["arms"]
Bl = out["baseline"]


def drop(n: str) -> float:
    return round(Bl[n]["right"] - A[n]["right"]["mean"], 4)


h1 = A["card_loop_qwen40_ladder_v9"]["exits"]["insufficient"]["exact_status"]
out["hypotheses"] = {
    "H1": {"bound": "at least 15 of 25", "value": h1, "before": Bl["card_loop_qwen40_ladder_v9"]["exits"]["insufficient"]["exact_status"],
           "held": h1 >= 15},
    "H2": {"bound": "exact answers no more than 5 below", "drop_ladder": drop("card_loop_qwen40_ladder_v9"),
           "drop_today": drop("card_loop_qwen40_today_v9"),
           "held": drop("card_loop_qwen40_ladder_v9") <= 5 and drop("card_loop_qwen40_today_v9") <= 5},
    "H3": {"bound": "exact answers no more than 3 below", "drop_ladder": drop("dev_loop_qwen40_ladder_v9"),
           "drop_today": drop("dev_loop_qwen40_today_v9"),
           "held": drop("dev_loop_qwen40_ladder_v9") <= 3 and drop("dev_loop_qwen40_today_v9") <= 3},
}
for p in sorted((H / "retaken").glob("*.first.h.json")):
    s = json.loads(p.read_text())["summary"]
    out["retaken"][p.name] = {m: s[m] for m in ("right", "confidently_wrong", "model_less", "model_less_rate")}
    retaken = json.loads(Path(str(p).replace(".h.json", ".json")).read_text())
    runs += 1
    rows += len(retaken["rows"])
    wall += retaken["meta"].get("wall_s") or 0
    tokens += sum(r.get("completion_tokens") or 0 for r in retaken["rows"])
he = sum(a["harness_errors"] for a in A.values())
out["totals"] = {"model_runs": runs, "question_runs": rows, "harness_errors": he,
                 "wall_clock_hours": round(wall / 3600, 2), "completion_tokens": tokens}
vals["harness_errors"] = {"mean": he, "std": 0.0, "n": rows}
vals["model_runs"] = {"mean": runs, "std": 0.0, "n": 1}
out["manifest_values"] = vals
(EXP / "data").mkdir(exist_ok=True)
(EXP / "data" / "metrics.json").write_text(json.dumps(out, indent=1, sort_keys=True) + "\n")
lines = ["# POINTERS — EXP-2026-12-007", "", "Large artifacts live outside `docs/research/`. **Every entry needs a hash.**", "",
         "| Artifact | Path (repo-relative) | Bytes | SHA-256 | What it is |", "|---|---|---|---|---|"]
what = {"proof": "127-question live proof (no results table)", "dev": "dev run", "card": "tuning-bank run",
        "sets": "the proof's question set", "retaken": "the first take of a run over the 3% bar; not counted"}
for p in sorted(H.rglob("*")):
    if p.is_file() and p.suffix in (".json", ".py", ".txt", ".status"):
        rel = p.relative_to(REPO)
        d = p.relative_to(H).parts[0]
        kind = what.get(d, "builds this record's metrics" if p.suffix == ".py" else "the run list and its log")
        if p.name.endswith(".h.json"):
            kind += " (scored)"
        elif p.name.startswith("h_"):
            kind += "s: summary of the directory"
        lines.append(f"| {p.relative_to(H)} | {rel} | {p.stat().st_size} | sha256:{hashlib.sha256(p.read_bytes()).hexdigest()} | {kind} |")
(EXP / "data" / "POINTERS.md").write_text("\n".join(lines) + "\n")
print(json.dumps(out["totals"]))
print(json.dumps(out["hypotheses"], indent=1))
print(json.dumps(out["v9"], indent=1))
print("\n".join(f"    {k}: {{mean: {v['mean']}, std: {v['std']}, n: {v['n']}}}" for k, v in sorted(vals.items())))
