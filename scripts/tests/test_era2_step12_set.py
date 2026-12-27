"""The questions a person reads are drawn by one rule, and a later draw repeats nothing. No model, no store."""

from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "scripts"))
import era2_step12_set as T  # noqa: E402

BANK = REPO / "docs/evaluation/banks/clarify-2026-12-26-set/bank.json"
KEYS = REPO / "docs/research/experiments/EXP-2026-12-014-era2-clarify-question-set/data"


def test_the_first_draw_is_the_one_that_was_read_and_the_second_repeats_nothing() -> None:
    questions = json.loads(BANK.read_text())["questions"]
    first, second = T.draw(questions, 1), T.draw(questions, 2)
    assert [q["id"] for q, _ in first] == [k["id"] for k in json.loads((KEYS / "operator-read-key.json").read_text())]
    assert Counter(q["part"] for q, _ in second) == dict(T.READ)
    assert not {q["name"] for q, _ in first} & {q["name"] for q, _ in second}
