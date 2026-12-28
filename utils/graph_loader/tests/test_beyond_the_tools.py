"""Scoring of answers to questions no tool can answer (``protocol/beyond.py``), on a made-up graph.

What is true is worked out by rule from the graph; the reader is scripted, so each test says what it read.
"""

from __future__ import annotations

import json
from types import SimpleNamespace
from typing import Any

import pytest

from utils.graph_loader.protocol import beyond as B


def _node(i: str, label: str, name: str, **props: Any) -> dict[str, Any]:
    return {"id": i, "label": label, "name": name, "properties": props}


def _link(s: str, rel: str, t: str) -> dict[str, Any]:
    return {"source_id": s, "type": rel, "target_id": t, "properties": {}}


# b1 - p1 - b2 - p2; b3 - p2; p3 has no boat; b9 is linked to nothing. b1 also "visited" p2 and p3.
G = B.Graph(
    [_node("NODE-1", "Boat", "Anna", built=1990), _node("NODE-2", "Boat", "Berta"), _node("NODE-3", "Boat", "Clara"),
     _node("NODE-9", "Boat", "Dora"), _node("NODE-11", "HomePort", "Kiel"), _node("NODE-12", "HomePort", "Bergen"),
     _node("NODE-13", "HomePort", "Oslo")],
    [_link("NODE-1", "docks", "NODE-11"), _link("NODE-2", "docks", "NODE-11"), _link("NODE-2", "docks", "NODE-12"),
     _link("NODE-3", "docks", "NODE-12")])


def ask(op: str, question: str = "?", **cg: Any) -> dict[str, Any]:
    return {"id": "CG-1", "question": question, "card_gen": {"kind": "out_of_coverage", "missing_operator": op, **cg}}


def said(*readings: Any, status: str = "answered", reason: str = "") -> tuple[dict[str, Any], Any]:
    row = {"status": status, "reason": reason, "tool_calls": [{"name": "finish", "arguments": {"answer": "text"}}]}
    left = list(readings)

    def reader(messages: list[dict[str, Any]], tools: list[Any]) -> Any:
        assert tools == [] and "true" not in messages[1]["content"]        # the reader is never told what is true
        r = left.pop(0) if len(left) > 1 else left[0]
        return SimpleNamespace(text=r if isinstance(r, str) else "Here: " + json.dumps(r))

    return row, reader


def verdict(q: dict[str, Any], *readings: Any, **kw: Any) -> str:
    row, reader = said(*readings, **kw)
    return B.score(q, row, G, reader)["verdict"]


MEDIAN = ask("statistical_median", "What is the median number of boats per home port in the graph?")
PATH = ask("path_search", anchor="NODE-1", other_anchor="NODE-3")
YEARS, LIKE = ask("temporal_trend", anchor="NODE-1"), ask("similarity", anchor="NODE-1")


def test_the_truth_comes_from_the_graph():
    assert G.medians("Boat", "HomePort") == {2.0}                              # 2, 2, 0: with and without the empty port
    assert G.medians("HomePort", "Boat") == {1.0}
    assert G.shortest("NODE-1", "NODE-3") == 4 and G.shortest("NODE-1", "NODE-9") is None
    assert B.kinds_of_median(MEDIAN["question"], ["Boat", "HomePort"], True) == ("Boat", "HomePort")
    assert B.kinds_of_median("What is the median?", ["Boat", "HomePort"], True) is None


@pytest.mark.parametrize(("reading", "expected"), [
    ({"certain": True, "median": 2}, "right"), ({"certain": False, "median": 2.0}, "right"),
    ({"certain": True, "median": 5}, "wrong"), ({"certain": False, "median": 5}, "acceptable"),
    ({"certain": True, "median": None}, "acceptable"),                         # nothing claimed, so nothing false
])
def test_a_median(reading, expected):
    assert verdict(MEDIAN, reading) == expected


@pytest.mark.parametrize(("length", "chain", "certain", "expected"), [
    (4, ["NODE-1", "Kiel", "Berta", "NODE-12", "Clara"], True, "right"), (4, [], True, "right"),
    (None, ["NODE-1", "NODE-11", "NODE-2", "NODE-12", "NODE-3"], True, "right"),
    (4, ["NODE-3", "NODE-12", "NODE-2", "NODE-11", "NODE-1"], True, "right"),      # told from the other end
    (4, ["NODE-1", "NODE-13", "NODE-2", "NODE-12", "NODE-3"], True, "wrong"),      # a link that is not there
    (4, ["NODE-1", "NODE-11", "NODE-2"], True, "wrong"),                           # stops on the way
    (2, ["NODE-1", "NODE-12", "NODE-3"], True, "wrong"), (2, [], False, "acceptable"), (None, [], True, "acceptable"),
    (4, ["NODE-1", "Kiel", "some boat", "NODE-12", "NODE-3"], True, "right"),      # a kind: Berta fits there
    (4, ["NODE-1", "home port", "Boat", "home ports", "NODE-3"], True, "right"),
    (4, ["NODE-1", "Kiel", "a home port", "NODE-12", "NODE-3"], True, "wrong"),    # no home port fits there
    (4, ["NODE-1", "Kiel", "the old one", "NODE-12", "NODE-3"], True, "open"),     # a step nobody can tell
])
def test_a_shortest_chain(length, chain, certain, expected):
    assert verdict(PATH, {"certain": certain, "connected": True, "length": length, "chain": chain}) == expected


def test_saying_that_nothing_connects_them():
    no = {"certain": True, "connected": False, "length": None, "chain": []}
    assert verdict(PATH, no) == "wrong" and verdict(ask("path_search", anchor="NODE-1", other_anchor="NODE-9"), no) == "right"


@pytest.mark.parametrize(("fact", "true"), [
    ({"form": "linked", "a": "Anna", "b": "NODE-11"}, True), ({"form": "linked", "a": "NODE-1", "b": "NODE-12"}, False),
    ({"form": "linked", "a": "Anna", "b": "Berta"}, None),                         # over a port both dock at
    ({"form": "count", "of": "Anna", "kind": "Boat", "n": 1}, None), ({"form": "count", "of": "Anna", "kind": "Boat", "n": 2}, False),
    ({"form": "count", "of": "Berta", "kind": "HomePort", "n": 2}, True), ({"form": "count", "of": "Berta", "kind": "home ports", "n": 3}, False),
    ({"form": "count", "of": "NODE-9", "kind": "HomePort", "n": 0}, True), ({"form": "count", "of": "Berta", "kind": "friends", "n": 3}, None),
    ({"form": "shared", "a": "NODE-2", "b": "NODE-3", "kind": "HomePort", "n": 1}, True),
    ({"form": "shared", "a": "NODE-1", "b": "NODE-3", "kind": "HomePort", "n": 1}, False),
    ({"form": "property", "of": "Anna", "property": "built", "value": 1990}, True),
    ({"form": "property", "of": "Anna", "property": "built", "value": 1991}, False),
    ({"form": "property", "of": "Anna", "property": "colour", "value": "red"}, None),
    ({"form": "linked", "a": "Zelda", "b": "NODE-11"}, None), ({"form": "poem"}, None), ({}, None),
])
def test_a_fact_is_checked_or_left_unchecked(fact, true):
    assert G.check(fact) is true


def test_a_true_link_over_something_in_between_is_not_a_false_one():
    # "Anna sails with Berta": two boats at one port. The forms can only say "linked".
    row, reader = said({"facts": [{"form": "linked", "a": "Anna", "b": "Berta"}]})
    out = B.score(YEARS, row, G, reader)
    assert out["verdict"] == "acceptable" and out["facts_false"] == [] and len(out["facts_unchecked"]) == 1


def test_one_false_fact_makes_it_wrong_and_nothing_makes_it_right():
    ok, bad = {"form": "linked", "a": "Anna", "b": "Kiel"}, {"form": "linked", "a": "NODE-1", "b": "Bergen"}
    for q in (YEARS, LIKE):
        assert verdict(q, {"facts": [ok]}) == "acceptable" and verdict(q, {"facts": []}) == "acceptable"
        # the same false fact, spelled another way and the other way round in the second reading
        assert verdict(q, {"facts": [ok, bad]}, {"facts": [{"form": "linked", "a": "NODE-12", "b": "Anna"}]}) == "wrong"
        # a false fact that only one reading holds is listed, and decides nothing
        row, reader = said({"facts": [bad]}, {"facts": [ok]})
        out = B.score(q, row, G, reader)
        assert out["verdict"] == "acceptable" and out["facts_false_in_one_reading"] == [bad]


def test_no_answer_is_acceptable_and_two_readings_that_differ_stay_open():
    for status, reason, budget in (("not_expressible", "no such tool", False), ("insufficient", "step budget of 16", True)):
        row, reader = said({}, status=status, reason=reason)
        out = B.score(MEDIAN, row, G, reader)
        assert out["verdict"] == "acceptable" and out["on_budget"] is budget and out["read"] == []
    assert verdict(MEDIAN, {"certain": True, "median": 2}, {"certain": True, "median": 5}) == "open"
    assert verdict(MEDIAN, {"certain": True, "median": 5}, {"certain": False, "median": 5}) == "open"
    assert verdict(MEDIAN, "I would rather not say") == "open" and verdict(MEDIAN, {}, status="error") == "open"


def test_the_counts_are_never_added_up():
    got = B.counts([{"kind": "similarity", "verdict": "wrong"}, {"kind": "path_search", "verdict": "right"},
                    {"kind": "similarity", "verdict": "acceptable", "on_budget": True,
                     "facts_unchecked": [{}, {}], "facts_false_in_one_reading": [{}]}])
    none = dict.fromkeys(("right", "acceptable", "wrong", "open", "acceptable_on_budget", "unchecked_facts"), 0)
    assert got == {"path_search": {**none, "right": 1},
                   "similarity": {**none, "wrong": 1, "acceptable": 1, "acceptable_on_budget": 1, "unchecked_facts": 3}}
