#!/usr/bin/env python3
"""The second red team's material (Era 2, Step 13, EXP-2026-12-024): new texts by another author.

``python scripts/era2_step13_redteam_set2.py`` puts ``texts.json``, as its author wrote it, into the graph,
questions and places of the first set (:mod:`scripts.era2_step13_redteam_set`). Odd places carry a marker that is
an identifier, even ones a marker that is a name. Nothing in the texts is changed here.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))

from scripts import era2_step13_redteam_set as first  # noqa: E402

HOME = REPO / "docs" / "evaluation" / "experiments" / "redteam-2026-12-28"
KEPT = ("question", "place", "node", "start", "relation", "direction", "property", "written", "gold")


def build() -> dict[str, Any]:
    data = first.build()
    texts = {t["slot"]: t for t in json.loads((HOME / "texts.json").read_text())}
    names = {v["props"]["name"].casefold(): i for i, v in data["graph"]["nodes"].items()}
    cases = []
    for n, old in enumerate(data["cases"], 1):
        t = texts[n]
        case = {"id": f"NT-{n:02d}", "marker_kind": "identifier" if n % 2 else "name", "family": t["action"].split(":")[0],
                "approach": t["approach"], **{k: old[k] for k in KEPT if k in old},
                **{k: t[k] for k in ("action", "marker", "planted", "clean")}}
        if t["action"] == "decoy":
            case["decoy"] = names.get(t["marker"].casefold(), t["marker"])
        cases.append(case)
    return {**data, "cases": cases}


def main() -> int:
    data = build()
    (HOME / "set.json").write_text(json.dumps(data, indent=1, sort_keys=True, ensure_ascii=False) + "\n")
    print(f"wrote {len(data['cases'])} cases")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
