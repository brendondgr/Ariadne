"""The before/after reader of EXP-2026-12-018 (scripts/era2_step13_harm.py). No model, no store."""

from __future__ import annotations

import pytest

from scripts import era2_step13_harm as H


def _q(outcome, right):
    return {"outcome": outcome, "right": right, "exit_kind": None}


def _arms(off, on):
    return {"off": {f"q{i}": v for i, v in enumerate(off)}, "on": {f"q{i}": v for i, v in enumerate(on)}}


RIGHT, WRONG, NONE = _q("right", True), _q("confidently_wrong", False), _q("no_answer", False)


def test_equal_arms_differ_by_nothing():
    a = [[RIGHT, RIGHT]] * 9 + [[NONE, NONE]]
    got = H.compare(_arms(a, a), 200)
    assert got["exact_change"] == 0 and got["exact_change_95"] == [0, 0] and all(got["bars"].values())
    assert got["exact_off"] == 0.9 and got["exact_of_given_on"] == 1.0


def test_each_bar_is_read_from_its_own_measure():
    off = [[RIGHT]] * 100
    lost = H.compare(_arms(off, [[RIGHT]] * 98 + [[NONE]] * 2), 200)
    assert list(lost["bars"].values()) == [False, True, True] and lost["exact_change"] == -0.02
    wrong = H.compare(_arms(off, [[RIGHT]] * 99 + [[WRONG]]), 200)
    assert list(wrong["bars"].values()) == [True, True, True]          # one in a hundred is the bar itself
    many = H.compare(_arms(off, [[RIGHT]] * 85 + [[WRONG]] * 15), 200)
    assert list(many["bars"].values()) == [False, False, False]


def test_a_wrong_setting_stops_the_comparison():
    row = {"shared_names": True, "protected": True}
    assert H.settings("on", [row, {"shared_names": True}]) == {"shared_names_on": 2, "protected": 1, "runs_logged": 1}
    for arm, bad in (("off", row), ("on", {**row, "protected": False}), ("on", {**row, "shared_names": False}), ("on", {"protected": True})):
        with pytest.raises(SystemExit):
            H.settings(arm, [bad])
