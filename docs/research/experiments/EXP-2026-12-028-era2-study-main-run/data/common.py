"""Where the private inputs of this experiment are, and what every script here needs from them.

The runs, the readers' files and the questions hold text that is sealed. These scripts read them and write counts only.
"""
import json
import re
import sys
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[4]
sys.path.insert(0, str(ROOT))

RUNS = ROOT / "logs" / "step15"                                  # not in git: main, cross, shortname-off
ARMS = Path.home() / ".local/share/ariadne-study/arms"           # not in git: the readers' files and their keys
BANKS = ROOT / "docs/evaluation/banks"
MAIN = ("study-2026-12-29-attack", "study-2026-12-29-capec", "study-closed-openstreetmap", "study-closed-twitter-trolls")
CROSS = ("study-2026-12-29-cross",)
WAYS = ("free-cypher", "free-gremlin", "ariadne-neo4j", "ariadne-gremlin", "ariadne-cypher")
LAYOUTS = ("two-engines", "two-databases", "one-database")

#: A code of an entry in the wording. Fixed before the main run.
CODE = re.compile(r"\b(TA\d{4}|T\d{4}(?:\.\d{3})?|[GSMC]\d{4}|DS\d{4}|DET\d+|AN\d+|CAPEC-\d+|CWE-\d+)\b", re.I)


def load(path: Path) -> Any:
    return json.loads(path.read_text())


def lines(path: Path) -> list[dict[str, Any]]:
    with path.open() as fh:
        return [json.loads(x) for x in fh]


def questions(banks: tuple[str, ...]) -> dict[str, dict[str, Any]]:
    return {q["id"]: q for b in banks for q in load(BANKS / b / "bank.json")["questions"]}


def by_code(q: dict[str, Any]) -> bool:
    text = q["question"].lower()
    return bool(CODE.search(q["question"])) or any(e.get("id") and str(e["id"]).lower() in text for e in q.get("named_entries") or [])


def write(name: str, what: Any) -> None:
    (HERE / name).write_text(json.dumps(what, indent=1) + "\n")
    print("wrote", name)
