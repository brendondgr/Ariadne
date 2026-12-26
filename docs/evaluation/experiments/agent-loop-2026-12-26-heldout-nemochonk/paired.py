"""Question-by-question comparison of the two NemoChonk Nano arms and Qwen 4.0 35B (EXP-2026-12-009).

Written after the runs. Each question's score is its mean over five runs; the interval resamples
questions (10,000 draws, seed 0) and the p value flips the sign of each question's difference.
"""
import collections as C
import json
import random
from pathlib import Path

H = Path(__file__).parent
Q40 = H.parent / "agent-loop-2026-12-13-heldout/loop"
ARMS = {"nemochonk_on": H / "loop/nemochonk-nano_ladder_think-on_steps16_r%d",
        "nemochonk_off": H / "loop/nemochonk-nano_ladder_think-off_steps16_r%d",
        "qwen40_on": Q40 / "qwen40-35b_ladder_think-on_steps16_r%d"}
raw, scored = {}, {}
for k, p in ARMS.items():
    raw[k] = [json.loads(Path(str(p) % i + ".json").read_text()) for i in range(1, 6)]
    scored[k] = [json.loads(Path(str(p) % i + ".h.json").read_text()) for i in range(1, 6)]
first = scored["qwen40_on"][0]["per_question"]
part = {x["case_id"]: x["part"] for x in first}
answerable = [c for c, p in part.items() if not p.startswith("exit:")]
assert len(part) == 404 and len(answerable) == 359


def mean_by_question(arm, fn):
    d = C.defaultdict(float)
    for h in scored[arm]:
        assert {x["case_id"] for x in h["per_question"]} == set(part)
        for x in h["per_question"]:
            d[x["case_id"]] += fn(x) / 5
    return d


RIGHT = {k: mean_by_question(k, lambda x: x["outcome"] == "right") for k in ARMS}
WRONG = {k: mean_by_question(k, lambda x: x["outcome"] == "confidently_wrong") for k in ARMS}
rng = random.Random(0)


def paired(a, b, table, ids):
    d = [table[a][i] - table[b][i] for i in sorted(ids)]
    o = sum(d)
    boot = sorted(sum(rng.choices(d, k=len(d))) for _ in range(10000))
    nz = [x for x in d if abs(x) > 1e-9]
    p = sum(abs(sum(x * rng.choice((1, -1)) for x in nz)) >= abs(o) - 1e-9 for _ in range(10000)) / 10000
    return {"difference": round(o, 2), "ci95": [round(boot[250], 2), round(boot[9749], 2)], "p": p,
            "questions_higher": sum(x > 0 for x in nz), "questions_lower": sum(x < 0 for x in nz)}


out = {"arms": {}, "by_part": {}, "paired": {}}
for k in ARMS:
    s = [h["summary"] for h in scored[k]]
    rows = [y for x in raw[k] for y in x["rows"]]
    wall = sorted(y["wall_s"] for y in rows)
    out["arms"][k] = {
        "right": round(sum(RIGHT[k][i] for i in answerable), 2), "confidently_wrong": round(sum(WRONG[k].values()), 2),
        "right_by_run": [x["right"] for x in s], "confidently_wrong_by_run": [x["confidently_wrong"] for x in s],
        "correct_of_answers_given_by_run": [x["correct_of_answers_given"] for x in s],
        "step_cap_exits": sum(x["step_cap_exits"] for x in s) / 5, "model_less": sum(x["model_less"] for x in s) / 5,
        "mean_model_calls": round(sum(x["mean_model_calls"] for x in s) / 5, 2),
        "completion_tokens_a_run": round(sum(y.get("completion_tokens") or 0 for y in rows) / 5),
        "run_wall_s": [x["meta"]["wall_s"] for x in raw[k]],
        "latency_p50": wall[len(wall) // 2], "latency_p95": wall[int(.95 * len(wall))],
        "error_reasons": dict(C.Counter(y["reason"] for y in rows if y["status"] == "error")),
        "error_rows_answerable": sum(1 for x, h in zip(raw[k], scored[k]) for y in h["per_question"]
                                     if y["status"] == "error" and y["case_id"] in set(answerable)),
        "error_questions": len({y["case_id"] for h in scored[k] for y in h["per_question"] if y["status"] == "error"})}
for p in sorted(set(part.values())):
    ids = [i for i in part if part[i] == p]
    out["by_part"][p] = {"n": len(ids), **{k: {"right": round(sum(RIGHT[k][i] for i in ids), 1),
                         "right_exit": round(sum(x["outcome"] == "right_exit" for h in scored[k] for x in h["per_question"]
                                                 if x["part"] == p) / 5, 1),
                         "confidently_wrong": round(sum(WRONG[k][i] for i in ids), 1)} for k in ARMS}}
for a, b in (("nemochonk_on", "qwen40_on"), ("nemochonk_off", "qwen40_on"), ("nemochonk_on", "nemochonk_off")):
    out["paired"][f"{a}_minus_{b}"] = {"right": paired(a, b, RIGHT, answerable), "confidently_wrong": paired(a, b, WRONG, part)}
(H / "paired.json").write_text(json.dumps(out, indent=1) + "\n")
if __name__ == "__main__":
    for sec in out:
        for k, v in out[sec].items():
            print(sec, k, json.dumps(v))
