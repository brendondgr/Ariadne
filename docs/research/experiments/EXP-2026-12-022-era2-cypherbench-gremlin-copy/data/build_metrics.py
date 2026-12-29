#!/usr/bin/env python3
"""metrics.json, POINTERS.md and the page's reports from the run folder.  usage: build_metrics.py <run folder>"""

import hashlib
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
PAGE = HERE.parents[3] / "evaluation" / "cypherbench-gremlin"
GRAPHS = ("terrorist_attack", "flight_accident", "nba", "fictional_character", "company")
run, graphs, rows = Path(sys.argv[1]), {}, []
for g in GRAPHS:
    a, b = (json.loads((run / f"{g}-{n}.json").read_text()) for n in (1, 2))
    second = [json.loads((run / f"{g}-{n}.second.json").read_text()) for n in (1, 2)]
    sums = ("graph_sha256", "read_back_sha256", "source_sha256")
    graphs[g] = {
        "nodes": a["compared"]["nodes"], "links": a["compared"]["links"],
        "differences": [sum(x["compared"]["counts"].values()) for x in (a, b)],
        "counts_equal_the_file": [x["counts_equal_the_files"] for x in (a, b)],
        "second_check_differences": [sum(v for k, v in s.items() if k not in ("entities", "relations")) for s in second],
        "same_checksums_in_both_builds": all(a[k] == b[k] for k in sums), **{k: a[k] for k in sums}}
    (PAGE / f"{g}.json").write_text(json.dumps(a, indent=1, sort_keys=True) + "\n")
    for f in (f"{g}-{n}{x}.json" for n in (1, 2) for x in ("", ".second", ".ids")):
        d = (run / f).read_bytes()
        rows.append(f"| {f} | {run / f} | {len(d)} | sha256:{hashlib.sha256(d).hexdigest()} | build {f[len(g) + 1]} |")
passed = {g: not any(m["differences"] + m["second_check_differences"]) and all(m["counts_equal_the_file"])
          and m["same_checksums_in_both_builds"] for g, m in graphs.items()}
out = {"commit": (run / "commit.txt").read_text().strip(), "graphs_checked": len(graphs), "graphs_without_a_difference": sum(passed.values()),
       "nodes": sum(m["nodes"] for m in graphs.values()), "links": sum(m["links"] for m in graphs.values()), "graphs": graphs}
(HERE / "metrics.json").write_text(json.dumps(out, indent=1) + "\n")
(HERE / "POINTERS.md").write_text(
    "# POINTERS — EXP-2026-12-022\n\nThe run files are on the maintainer's machine and not in git. The first build's reports are also in\n"
    "`docs/evaluation/cypherbench-gremlin/`.\n\n| Artifact | Path (repo-relative) | Bytes | SHA-256 | What it is |\n|---|---|---|---|---|\n"
    + "\n".join(rows) + "\n")
print("| Graph | Vertices | Links | Differences | Report |\n|---|---|---|---|---|")
for g, m in graphs.items():
    print(f"| {g} | {m['nodes']:,} | {m['links']:,} | {sum(m['differences'] + m['second_check_differences'])} | [{g}.json]({g}.json) |")
print(json.dumps({k: v for k, v in out.items() if k != "graphs"}), passed, file=sys.stderr)
