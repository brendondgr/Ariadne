"""Build EXP-2026-12-013's data/metrics.json and POINTERS.md from this directory. Run paired.py first."""
import hashlib
import json
from pathlib import Path

H = Path(__file__).parent
EXP = H.parents[2] / "research/experiments/EXP-2026-12-013-era2-agent-loop-heldout-nemochonk"
REPO = H.parents[3]
QWEN40 = {"right": 320.0, "confidently_wrong": 24.4, "correct_of_answers_given": 0.9473}  # EXP-2026-12-009
out: dict = {"arms": {}, "totals": {}, "paired": json.loads((H / "paired.json").read_text())}
vals: dict = {}
runs = rows = tokens = he = 0
wall = 0.0
commits = set()
agg = json.loads((H / "loop" / "h_agg.json").read_text())
assert len(agg) == 2, list(agg)
for key, a in sorted(agg.items()):
    _, model, look, think = key.split("|")[:4]
    assert (model, look) == ("nemochonk-nano", "ladder") and think in ("on", "off"), key
    name = f"loop_ladder_thinking_{think}"
    rights, cw = [], []
    for f in a["files"]:
        run = json.loads((H / "loop" / (f + ".json")).read_text())
        s = json.loads((H / "loop" / (f + ".h.json")).read_text())["summary"]
        assert run["meta"]["v9"] == "on" and run["meta"]["thinking"] == think, f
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
        vals[f"heldout_nemochonk_{name}_{m}"] = {"mean": a[m]["mean"], "std": a[m]["sd"], "n": a["repeats"]}
    for m in ("exact_of_answerable", "exit_exact_status_share"):
        vals[f"heldout_nemochonk_{name}_{m}"] = {"mean": a[m], "std": 0.0, "n": a["repeats"]}
on, off = out["arms"]["loop_ladder_thinking_on"], out["arms"]["loop_ladder_thinking_off"]
r1, r0 = on["right"]["mean"], off["right"]["mean"]
c1, c0 = on["confidently_wrong"]["mean"], off["confidently_wrong"]["mean"]
out["predictions"] = {
    "P1": {"predicted": "thinking on at least 0.80 of 359", "value": on["exact_of_answerable"],
           "as_predicted": on["exact_of_answerable"] >= 0.80},
    "P2": {"predicted": "exact: thinking on above off", "value": [r1, r0], "as_predicted": r1 > r0},
    "P3": {"predicted": "confidently wrong: thinking on below off", "value": [c1, c0], "as_predicted": c1 < c0},
    "P4": {"predicted": "thinking on below Qwen 4.0 35B's 320.0", "value": r1, "as_predicted": r1 < QWEN40["right"]},
}
for name, a, b in (("thinking_on_minus_off", (r1, c1), (r0, c0)),
                   ("thinking_on_minus_qwen40", (r1, c1), (QWEN40["right"], QWEN40["confidently_wrong"]))):
    for m, x, y in zip(("right", "confidently_wrong"), a, b):
        vals[f"heldout_nemochonk_{name}_{m}"] = {"mean": round(x - y, 2), "std": 0.0, "n": 5}
out["totals"] = {"runs": runs, "question_runs": rows, "harness_errors": he, "wall_clock_hours": round(wall / 3600, 2),
                 "completion_tokens": tokens, "commits": sorted(commits)}
vals["harness_errors"] = {"mean": he, "std": 0.0, "n": rows}
out["manifest_values"] = vals
(EXP / "data" / "metrics.json").write_text(json.dumps(out, indent=1, sort_keys=True) + "\n")
lines = ["# POINTERS — EXP-2026-12-013", "", "Large artifacts live outside `docs/research/`. **Every entry needs a hash.**", "",
         "| Artifact | Path (repo-relative) | Bytes | SHA-256 | What it is |", "|---|---|---|---|---|"]
for q in sorted(H.rglob("*")):
    if q.is_file() and q.suffix in (".json", ".py", ".txt", ".status"):
        if q.relative_to(H).parts[0] == "loop":
            kind = "held-out run, NemoChonk Nano" + (", thinking on" if "think-on" in q.name else ", thinking off" if "think-off" in q.name else "")
        else:
            kind = {"paired.py": "question-by-question comparison", "paired.json": "its output",
                    "build_metrics.py": "builds this record's metrics"}.get(q.name, "the run list or its log")
        if q.name.endswith(".h.json"):
            kind += " (scored)"
        elif q.name.startswith("h_"):
            kind += ": summary of the directory"
        lines.append(f"| {q.relative_to(H)} | {q.relative_to(REPO)} | {q.stat().st_size} | sha256:{hashlib.sha256(q.read_bytes()).hexdigest()} | {kind} |")
(EXP / "data" / "POINTERS.md").write_text("\n".join(lines) + "\n")
print(json.dumps(out["totals"]))
print(json.dumps(out["predictions"]))
print("\n".join(f"    {k}: {{mean: {v['mean']}, std: {v['std']}, n: {v['n']}}}" for k, v in sorted(vals.items())))
