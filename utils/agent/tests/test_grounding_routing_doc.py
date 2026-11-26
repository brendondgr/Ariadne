"""The grounding-and-routing rules document is the oracle; this keeps its table honest.

Era 2 Step 10, Phase C. ``docs/era-2-expansion/grounding-and-routing.md`` numbers its rules
(G, L, K, C, R) and § 8 names the tests that check each one. The test files arrive with their
phases (D, E, F, G). Until a file exists its tests cannot be looked for; once it exists, every
test § 8 names for its rules must be in it.
"""

from __future__ import annotations

import re
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
DOC = REPO / "docs" / "era-2-expansion" / "grounding-and-routing.md"

#: Rule family -> the test file that holds its tests (§ 8's first table).
FILES = {
    "L": "utils/specialists/resolve/tests/test_ladder.py",
    "K": "utils/agent/tests/test_link_choice.py",
    "C": "utils/agent/tests/test_reading_check.py",
    "G": "utils/agent/tests/test_router.py",
    "R": "utils/agent/tests/test_router.py",
}
SWITCHES = ("ARIADNE_GROUND_LADDER", "ARIADNE_GROUND_DECIDER", "ARIADNE_LINK_BY_MEANING",
            "ARIADNE_READING_CHECK", "ARIADNE_FAST_ROUTER")


def defined_rules(text: str) -> list[str]:
    """Every rule the body defines: a paragraph that opens ``**L3. ...``."""
    return re.findall(r"^\*\*([GLKCR]\d+)\. ", text, flags=re.M)


def named_tests(text: str) -> dict[str, list[str]]:
    """§ 8's table: rule -> test names."""
    sec = text.split("## 8. Rules to tests", 1)[1].split("\n## ", 1)[0]
    out: dict[str, list[str]] = {}
    for line in sec.splitlines():
        m = re.match(r"^\|\s*([GLKCR]\d+)\s*\|(.*)\|\s*$", line)
        if m:
            assert m.group(1) not in out, f"{m.group(1)} has two rows"
            out[m.group(1)] = re.findall(r"`(test_[a-z0-9_]+)`", m.group(2))
    return out


def test_every_rule_has_a_row_and_every_row_a_rule():
    text = DOC.read_text()
    rules = defined_rules(text)
    assert len(rules) == len(set(rules)), "a rule number is defined twice"
    assert set(rules) == set(named_tests(text))


def test_rule_numbers_run_without_gaps():
    rules = defined_rules(DOC.read_text())
    for fam in "GLKCR":
        nums = [int(r[1:]) for r in rules if r[0] == fam]
        assert nums == list(range(1, len(nums) + 1)), (fam, nums)


def test_every_row_names_a_test_and_no_name_repeats():
    table = named_tests(DOC.read_text())
    empty = [r for r, names in table.items() if not names]
    assert not empty, empty
    names = [t for ts in table.values() for t in ts]
    assert len(names) == len(set(names)), sorted({t for t in names if names.count(t) > 1})


def test_the_document_lists_the_files_and_switches_this_test_assumes():
    text = DOC.read_text()
    for path in set(FILES.values()):
        assert f"`{path}`" in text, path
    for sw in SWITCHES:
        assert f"`{sw}`" in text, sw


def test_named_tests_exist_in_every_test_file_that_exists():
    table = named_tests(DOC.read_text())
    missing: list[str] = []
    for rule, names in table.items():
        path = REPO / FILES[rule[0]]
        if not path.exists():
            continue
        defined = set(re.findall(r"^def (test_[a-z0-9_]+)\(", path.read_text(), flags=re.M))
        missing += [f"{rule}:{t}" for t in names if t not in defined]
    assert not missing, missing


def test_fitted_values_carry_their_fit():
    """G4: § 7 is the only place a fitted value lives, each with its fit or marked unfitted."""
    sec = DOC.read_text().split("## 7. Fitted values", 1)[1].split("\n## ", 1)[0]
    rows = [l for l in sec.splitlines() if l.startswith("| ") and not l.startswith("| Value") and "---" not in l]
    assert len(rows) >= 3
    for row in rows:
        cells = [c.strip() for c in row.strip("|").split("|")]
        # a value is either unfitted, or carries what it was fitted on, the figure there, and a date
        assert cells[2].startswith("not fitted") or (cells[2] and cells[3] and re.match(r"\d{4}-\d{2}-\d{2}$", cells[4])), row
