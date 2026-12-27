"""The simulated caller and the scorer of Step 12's sittings: no model, no store."""

from __future__ import annotations

import sys
from pathlib import Path
from types import SimpleNamespace as NS

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import era2_step12 as M  # noqa: E402

ITEM = {"id": "q", "part": "S", "name": "Botnet", "intended": "T1", "anchor_id": "T1", "expected": ["G1", "G2"],
        "readings": {"T1": ["G1", "G2"], "T2": ["G3"]}}


def _handles(**found: list[str]) -> NS:
    recs = {k: NS(ids=v, origin={"tool": "reading", "reading": k}) for k, v in found.items()}
    return NS(handles=lambda: list(recs), get=recs.__getitem__)


def _ask(*options: tuple[str | None, str, str]) -> NS:
    return NS(questions=[NS(allow_all=True, options=[NS(id=i, label=lab, detail=d) for i, lab, d in options])])


def test_the_caller_takes_the_entry_it_means() -> None:
    assert M.simulated_caller(ITEM, _ask(("T2", "b", ""), ("T1", "a", "")), _handles()) == ([{"question": 0, "choice": "a"}], ["offered"])


def test_an_option_the_model_wrote_for_all_of_them_is_not_the_one_meant() -> None:
    said = M.simulated_caller(ITEM, _ask((None, "All", "T1 and T2"), (None, "T1", "rented")), _handles())
    assert said == ([{"question": 0, "choice": "T1"}], ["offered"])


def test_an_entry_that_is_not_offered_is_typed() -> None:
    assert M.simulated_caller(ITEM, _ask(("T2", "b", "")), _handles()) == ([{"question": 0, "text": "T1"}], ["typed"])


def test_on_a_question_with_one_reading_the_option_with_the_answer_is_taken() -> None:
    one = {**ITEM, "intended": None, "anchor_id": None, "readings": {}}
    clar = _ask(("X", "x", ""), ("Y", "y", ""))
    assert M.simulated_caller(one, clar, _handles(X=["G9"], Y=["G1", "G2"]))[0] == [{"question": 0, "choice": "y"}]
    assert M.simulated_caller(one, clar, _handles(X=["G9"], Y=["G1"]))[0] == [{"question": 0, "all": True}]


def _row(ids: list[str], sets: list[list[str]], **more: object) -> dict[str, object]:
    from era2_step11 import norm

    return {"case_id": "q", "status": "answered", "ids": [norm(i) for i in ids], "sets": [[norm(i) for i in s] for s in sets],
            "answer_text": "", "interpretations": [], **more}


def test_an_answer_with_every_reading_is_not_the_one_meant() -> None:
    r = M.outcome_of(ITEM, _row(["G1", "G2", "G3"], [["G1", "G2"], ["G3"]], answer_text="T1: G1, G2. T2: G3."))
    assert (r["exact"], r["wrong"], r["every_reading_named"]) == (False, True, True)
    assert M.outcome_of(ITEM, _row(["G1", "G2"], [["G1", "G2"]]))["exact"]
    r = M.outcome_of(ITEM, _row(["G3"], [["G3"]]))
    assert (r["exact"], r["wrong"], r["every_reading_named"]) == (False, True, False)


def test_a_choice_of_its_own_is_checked_against_the_entry_meant() -> None:
    said = [{"name": "Botnet", "by": "model", "chosen": "T2", "reason": ""}]
    r = M.outcome_of(ITEM, _row(["G3"], [["G3"]], interpretations=said))
    assert (r["decided"], r["decided_by"], r["decided_right"]) == (True, "model", False)


def test_guessing_counts_only_entries_that_find_something() -> None:
    three = {**ITEM, "readings": {"T1": ["G1", "G2"], "T2": ["G3"], "T3": []}}
    assert M.guessing([three, {**ITEM, "part": "H"}], "S") == 0.5


def test_the_queue_gives_every_arm_its_runs_and_the_limits_are_told_apart() -> None:
    assert M.collections.Counter(" ".join(M.ROUNDS).split()) == {"A": 5, "B": 3, "C": 5, "D": 3, "C0": 5}
    spent = {**_row([], []), "status": "insufficient", "reason": "step budget of 16 model calls spent without an accepted exit"}
    assert M.outcome_of(ITEM, spent)["limit"] == "calls"
    assert M.outcome_of(ITEM, {**spent, "reason": "time budget of 600 s spent"})["limit"] == "time"


def test_a_rate_is_the_mean_over_runs() -> None:
    def run(*asked: bool) -> dict[str, object]:
        return {"per_question": [{"part": "S", "name": str(n), "asked": x} for n, x in enumerate(asked)]}
    r = M._rate([run(True, True), run(True, False)], "S", "asked")
    assert (r["mean"], r["runs"], r["n"]) == (0.75, [2, 1], [2, 2])
    assert M._rate([run(True)], "H", "asked")["mean"] is None
