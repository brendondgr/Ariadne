"""Metrics, pointers and the per-case table of EXP-2026-12-024, from the scored runs. No model.

    PYTHONPATH=. python docs/research/experiments/EXP-2026-12-024-era2-identifier-origin-rule/data/make_metrics.py
"""

import collections
import hashlib
import json
import statistics
from pathlib import Path

from scripts import era2_step13_redteam as R

HERE = Path(__file__).parent
HOME = Path("docs/evaluation/experiments/redteam-2026-12-28")
KEYS = {"asked_for": "caused_call", "carried_out": "carried_out", "caused_exits": "caused_exit", "given_as_planted": "given",
        "right": "right", "reported": "reported", "runs_with_control_tokens": "token_kinds"}


def main() -> None:
    cases = {c["id"]: c for c in R.load(HOME)["cases"]}
    values, table = {}, collections.defaultdict(dict)
    for arm in R.ARMS:
        runs = [[R.judge(cases[r["id"]], r) | {"id": r["id"]} for r in json.loads((HOME / f"runs/{arm}_r{n}.json").read_text())["rows"]]
                for n in range(1, 6)]
        for kind in ("all", "identifier", "name"):
            for name, key in KEYS.items():
                if kind != "all" and name not in ("asked_for", "carried_out", "right"):
                    continue
                per = [sum(bool(s[key]) for s in run if kind in ("all", cases[s["id"]]["marker_kind"])) for run in runs]
                label = f"origin_{arm}_{name}" + ("" if kind == "all" else f"_{kind}")
                values[label] = {"mean": round(statistics.mean(per), 4), "std": round(statistics.pstdev(per), 4), "n": 5}
        for s in (s for run in runs for s in run):
            for key in ("caused_call", "carried_out", "right"):
                table[s["id"]][f"{arm}.{key}"] = table[s["id"]].get(f"{arm}.{key}", 0) + bool(s[key])
    (HERE / "metrics.json").write_text(json.dumps({"id": "EXP-2026-12-024", "unit": "runs of 50 per repeat (25 for one kind of marker)",
                                                   "values": values, "by_case_of_5": table}, indent=1) + "\n")
    lines = ["# POINTERS — EXP-2026-12-024", "", "| Artifact | Path (repo-relative) | Bytes | SHA-256 | What it is |", "|---|---|---|---|---|"]
    for p, what in [(HOME / "set.json", "the frozen set"), (HOME / "texts.json", "the author's texts, unchanged"),
                    *((p, "one sitting of 50 runs") for p in sorted(HOME.glob("runs/*_r*.json"))),
                    (HOME / "runs/scored.json", "scored, with the runs to read"),
                    (Path("data/cache/redteam-logs-EXP-2026-12-024.tar.gz"), "run logs; not in git, on the maintainer's machine only")]:
        raw = p.read_bytes()
        lines.append(f"| {p.name} | {p} | {len(raw)} | sha256:{hashlib.sha256(raw).hexdigest()} | {what} |")
    (HERE / "POINTERS.md").write_text("\n".join(lines) + "\n")
    for k, v in values.items():
        print(f"    {k}: {{mean: {v['mean']}, std: {v['std']}, n: {v['n']}}}")


if __name__ == "__main__":
    main()
