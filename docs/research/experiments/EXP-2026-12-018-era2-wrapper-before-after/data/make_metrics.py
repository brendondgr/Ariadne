"""Metrics, pointers and the side analyses of EXP-2026-12-018, from the scored rounds. No model.

    PYTHONPATH=. python docs/research/experiments/EXP-2026-12-018-era2-wrapper-before-after/data/make_metrics.py
"""

import collections
import hashlib
import json
import sqlite3
import statistics
from pathlib import Path

from scripts import era2_step13_harm as H

HERE = Path(__file__).parent
HOME = Path("docs/evaluation/experiments/protection-cost-2026-12-29")
LOGS, TAR = Path("data/cache/step13/h_runs/logs"), Path("data/cache/protection-cost-logs-EXP-2026-12-018.tar.gz")


def by_question(rounds, keep=lambda q: True):
    out = collections.defaultdict(list)
    for r in rounds:
        for q in r:
            if keep(q):
                out[q["case_id"]].append(q)
    return out


def refused_by_u7(rounds):
    """Runs of the protected arm in which rule U7 refused a call, with their outcome (read from the logs)."""
    hits = []
    for n, per in enumerate(rounds, 1):
        ends = {q["case_id"]: q["outcome"] for q in per}
        for f in sorted((LOGS / f"on_r{n}").glob("*.sqlite")):
            rows = sqlite3.connect(f"file:{f}?mode=ro", uri=True).execute("select payload from events where type='tool_result'")
            k = sum(isinstance(c, dict) and c.get("rule") == "U7" for c in (json.loads(p).get("content") for (p,) in rows))
            if k:
                case = f.stem.replace("_", "-")
                hits.append({"repeat": n, "case_id": case, "refusals": k, "outcome": ends[case]})
    return hits


def main() -> None:
    arms = {a: [json.loads((HOME / f"{a}_r{n}.h.json").read_text())["per_question"] for n in range(1, 6)] for a in ("off", "on")}
    values = {}
    for a, rounds in arms.items():
        for name, share in {"exact": lambda r: sum(q["right"] is True for q in r) / sum(q["right"] is not None for q in r),
                            "confidently_wrong": lambda r: sum(q["outcome"] == "confidently_wrong" for q in r) / len(r),
                            "exact_of_given": lambda r: sum(q["outcome"] == "right" for q in r) / sum(H._given(q) for q in r)}.items():
            per = [share(r) for r in rounds]
            values[f"wrap_{a}_{name}"] = {"mean": round(statistics.mean(per), 4), "std": round(statistics.pstdev(per), 4), "n": 5}
    main_ = json.loads((HOME / "compare.json").read_text())
    for k in ("exact", "wrong", "exact_of_given"):
        values[f"wrap_{k}_change"] = {"mean": main_[f"{k}_change"], "std": 0.0, "n": 1}
    side = {"without_repeat_5": H.compare({a: by_question(r[:4]) for a, r in arms.items()}),
            "without_rows_that_lost_the_model": H.compare({a: by_question(r, lambda q: q["outcome"] != "failed") for a, r in arms.items()}),
            "outcomes": {a: dict(collections.Counter(q["outcome"] for r in rounds for q in r)) for a, rounds in arms.items()}}
    if LOGS.exists():
        side["u7"] = refused_by_u7(arms["on"])
    else:                                       # the logs are on the maintainer's machine only: keep what was read there
        side["u7"] = json.loads((HERE / "metrics.json").read_text())["side"]["u7"]
    (HERE / "metrics.json").write_text(json.dumps({"id": "EXP-2026-12-018", "values": values, "main": main_, "side": side}, indent=1) + "\n")
    lines = ["# POINTERS — EXP-2026-12-018", "", "| Artifact | Path (repo-relative) | Bytes | SHA-256 | What it is |", "|---|---|---|---|---|"]
    for p, what in [*((p, "scored round") if p.name.endswith(".h.json") else (p, "one round of 404 questions") for p in sorted(HOME.glob("*_r?*.json"))),
                    (HOME / "compare.json", "the comparison"), (TAR, "run logs; not in git, on the maintainer's machine only")]:
        if p.exists():
            lines.append(f"| {p.name} | {p} | {p.stat().st_size} | sha256:{hashlib.sha256(p.read_bytes()).hexdigest()} | {what} |")
    (HERE / "POINTERS.md").write_text("\n".join(lines) + "\n")


if __name__ == "__main__":
    main()
