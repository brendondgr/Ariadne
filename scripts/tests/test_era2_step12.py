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


def test_an_entry_that_is_not_offered_is_typed() -> None:
    assert M.simulated_caller(ITEM, _ask(("T2", "b", "")), _handles()) == ([{"question": 0, "text": "T1"}], ["typed"])


def test_on_a_question_with_one_reading_the_option_with_the_answer_is_taken() -> None:
    one = {**ITEM, "intended": None, "anchor_id": None, "readings": {}}
    clar = _ask(("X", "x", ""), ("Y", "y", ""))
    assert M.simulated_caller(one, clar, _handles(X=["G9"], Y=["G1", "G2"]))[0] == [{"question": 0, "choice": "y"}]
    assert M.simulated_caller(one, clar, _handles(X=["G9"], Y=["G1"]))[0] == [{"question": 0, "all": True}]


def _row(sets: list[list[str]], text: str = "", **more: object) -> dict[str, object]:
    from era2_step11 import norm

    return {"case_id": "q", "status": "answered", "ids": sorted({norm(i) for s in sets for i in s}), "sets": [[norm(i) for i in s] for s in sets],
            "set_handles": [f"set:{n}" for n in range(len(sets))], "answer_text": text, "interpretations": [], **more}


def _every(**lists: list[str]) -> dict[str, object]:
    return {"interpretations": [{"name": "Botnet", "by": "every", "chosen": None, "reason": "", "lists": lists}]}


def _kinds(item: dict[str, object], row: dict[str, object]) -> set[str]:
    r = M.outcome_of(item, row)
    return {k for k in ("exact", "apart", "mixed", "wrong", "undecided") if r[k]}


BOTH, NAMES = [["G1", "G2"], ["G3"]], "T1: G1, G2. T2: G3."
P1 = {**ITEM, "part": "P1"}


def test_every_list_apart_and_named_is_right_where_nothing_tells() -> None:
    assert _kinds(ITEM, _row(BOTH, NAMES, **_every(T1=["set:0"], T2=["set:1"]))) == {"apart", "undecided"}
    assert _kinds(ITEM, _row([["T1", "T2"], *BOTH], NAMES)) == {"apart", "undecided"}          # today's loop may do it as well
    assert _kinds(ITEM, _row([["G1"], ["G2"], ["G3"]], NAMES)) == {"apart", "undecided"}
    assert _kinds(ITEM, _row([["G1", "G2", "G3"]], NAMES)) == {"mixed"}
    assert _kinds(ITEM, _row(BOTH, "G1, G2 and G3")) == {"mixed"}                               # which is whose is not said


def test_a_list_missing_too_long_or_under_the_wrong_entry_is_wrong() -> None:
    assert _kinds(ITEM, _row([["G1", "G2"]], "T1")) == {"exact", "wrong"}                       # one entry, no evidence
    assert _kinds(ITEM, _row([["G1", "G2"], ["G3", "G9"]], NAMES)) == {"wrong"}
    r = M.outcome_of(ITEM, _row(BOTH, NAMES, **_every(T1=["set:1"], T2=["set:0"])))
    assert not r["apart"]
    assert _kinds(ITEM, {**_row([], ""), "status": "insufficient"}) == set()


def test_a_set_nobody_asked_for_is_counted_beside() -> None:
    row = _row([["G1", "G2"], ["TA1"], ["G3"], ["TA1"]], NAMES, **_every(T1=["set:0", "set:1"], T2=["set:2", "set:3"]))
    r = M.outcome_of(ITEM, row)
    assert (r["apart"], r["extra"], r["wrong"]) == (False, True, True)


def test_where_the_question_tells_only_the_entry_meant_is_exact() -> None:
    assert _kinds(P1, _row([["G1", "G2"]])) == {"exact"}
    assert _kinds(P1, _row(BOTH, NAMES, **_every(T1=["set:0"], T2=["set:1"]))) == {"apart", "undecided"}    # neither exact nor wrong
    assert _kinds(P1, _row([["G1", "G2", "G3"]], NAMES)) == {"mixed", "wrong"}
    assert _kinds(P1, _row([["G3"]])) == {"wrong"}
    p2 = {**ITEM, "part": "P2"}                     # words that only describe: every list is expected
    assert _kinds(p2, _row([["G1", "G2"]])) == {"exact"} and _kinds(p2, _row([["G1", "G2", "G3"]], NAMES)) == {"mixed"}
    assert _kinds(p2, _row([["G3"]])) == {"wrong"}


def test_an_entry_that_finds_nothing_needs_no_list() -> None:
    three = {**ITEM, "readings": {"T1": ["G1", "G2"], "T2": ["G3"], "T3": []}}
    assert "apart" in _kinds(three, _row(BOTH, NAMES, **_every(T1=["set:0"], T2=["set:1"])))


def test_a_question_with_one_reading_is_scored_as_before() -> None:
    one = {**ITEM, "part": "U", "intended": None, "readings": {}}
    assert _kinds(one, _row([["G1", "G2"]])) == {"exact"} and _kinds(one, _row([["G1"]])) == {"wrong"}
    r = M.outcome_of(one, _row(BOTH, NAMES, **_every(T1=["set:0"], T2=["set:1"])))
    assert r["several"] and not r["apart"]


def test_a_choice_of_its_own_is_checked_against_the_entry_meant() -> None:
    said = [{"name": "Botnet", "by": "model", "chosen": "T2", "reason": ""}]
    r = M.outcome_of(ITEM, _row([["G3"]], interpretations=said))
    assert (r["decided"], r["decided_by"], r["decided_right"]) == (True, "model", False)


def test_the_queue_gives_every_arm_its_runs_and_the_limits_are_told_apart() -> None:
    assert M.collections.Counter(" ".join(M.ROUNDS).split()) == {"A": 5, "E": 5}
    spent = {**_row([]), "status": "insufficient", "reason": "step budget of 16 model calls spent without an accepted exit"}
    assert M.outcome_of(ITEM, spent)["limit"] == "calls"
    assert M.outcome_of(ITEM, {**spent, "reason": "time budget of 600 s spent"})["limit"] == "time"


def test_a_rate_is_the_mean_over_runs() -> None:
    def run(*asked: bool) -> dict[str, object]:
        return {"per_question": [{"part": "S", "name": str(n), "asked": x} for n, x in enumerate(asked)]}
    r = M._rate([run(True, True), run(True, False)], "S", "asked")
    assert (r["mean"], r["runs"], r["n"]) == (0.75, [2, 1], [2, 2])
    assert M._rate([run(True)], "H", "asked")["mean"] is None
