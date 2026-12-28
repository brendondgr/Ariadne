"""The agent-loop rules document is the oracle; this keeps its table honest.

Era 2 Step 11, Phase B. ``docs/era-2-expansion/agent-loop.md`` numbers its rules
(T, X, C, A, G, V, P, U, R) and § 9 names the tests that check each one. The test files arrive with
their phases (C, D, E, F). Until a file exists its tests cannot be looked for; once it exists,
every test § 9 names for its rules must be in it.
"""

from __future__ import annotations

import re
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
DOC = REPO / "docs" / "era-2-expansion" / "agent-loop.md"
FAMILIES = "TXCAGVPUR"

#: Rule family -> the test file that holds its tests (§ 9's first table).
FILES = {
    "T": "utils/agent/tests/test_loop.py",
    "X": "utils/agent/tests/test_loop.py",
    "C": "utils/agent/tests/test_clarify.py",
    "A": "utils/agent/tests/test_readings.py",
    "G": "utils/agent/tests/test_loop.py",
    "V": "utils/agent/tests/test_validator.py",
    "P": "utils/agent/tests/test_prompt.py",
    "U": "utils/agent/tests/test_wrap.py",
    "R": "utils/agent/tests/test_loop_route.py",
}
SWITCHES = ("ARIADNE_AGENT_LOOP", "ARIADNE_GROUND_LADDER", "ARIADNE_AGENT_CLARIFY", "ARIADNE_UNTRUSTED_WRAP")


def defined_rules(text: str) -> list[str]:
    """Every rule the body defines: a paragraph that opens ``**X3. ...``."""
    return re.findall(rf"^\*\*([{FAMILIES}]\d+)\. ", text, flags=re.M)


def named_tests(text: str) -> dict[str, list[str]]:
    """§ 9's table: rule -> test names."""
    sec = text.split("## 9. Rules to tests", 1)[1].split("\n## ", 1)[0]
    out: dict[str, list[str]] = {}
    for line in sec.splitlines():
        m = re.match(rf"^\|\s*([{FAMILIES}]\d+)\s*\|(.*)\|\s*$", line)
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
    for fam in FAMILIES:
        nums = [int(r[1:]) for r in rules if r[0] == fam]
        assert nums and nums == list(range(1, len(nums) + 1)), (fam, nums)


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


def test_fixed_values_name_their_rule():
    """§ 8 is the only place a fixed value lives, each against a rule the body defines."""
    text = DOC.read_text()
    rules = set(defined_rules(text))
    sec = text.split("## 8. Fixed values", 1)[1].split("\n## ", 1)[0]
    rows = [l for l in sec.splitlines() if l.startswith("| ") and not l.startswith("| Value") and "---" not in l]
    assert len(rows) >= 4
    for row in rows:
        cells = [c.strip() for c in row.strip("|").split("|")]
        assert cells[1] in rules and cells[2], row
