"""The scorer of Step 15 on an invented bakery graph. Nothing here is a question of the study."""

from __future__ import annotations

import random
from typing import Any

import pytest

from utils.study import score as S
from utils.study.tables import ENTRY, MAP

NODES = [
    {"id": "bread:1", "label": "Bread", "name": "Rye loaf", "properties": {"code": "B-1", "ext_id": "X1", "grains": ["rye"]}},
    {"id": "bread:2", "label": "Bread", "name": "Oat loaf", "properties": {"code": "B-2", "ext_id": "X2", "grains": ["oat", "rye"]}},
    {"id": "bread:3", "label": "Bread", "name": "Plain", "properties": {"ext_id": "X3", "grains": ["wheat"]}},
    {"id": "shop:9", "label": "Shop", "name": "Plain", "properties": {"opened": "2019-04-02T10:00:00Z"}},
    # no name: a tip has a text, a risk only labels
    {"id": "tip:1", "label": "Tip", "name": None, "properties": {"text": "Let the dough rest for an hour."}},
    {"id": "tip:2", "label": "Tip", "name": None, "properties": {"text": "Weigh the salt."}},
    {"id": "tip:3", "label": "Tip", "name": None, "properties": {"text": "Weigh the salt."}},
    {"id": "risk:1", "label": "Risk", "name": None, "properties": {"scopes": ["Crust", "Crumb"], "impacts": ["Too dry"]}},
    {"id": "risk:2", "label": "Risk", "name": None, "properties": {"scopes": ["Crust"], "impacts": ["Too dry"]}},
    {"id": "risk:3", "label": "Risk", "name": None, "properties": {"scopes": ["Crust"], "impacts": ["Burnt"]}},
    {"id": "risk:4", "label": "Risk", "name": None, "properties": {"scopes": ["Crust"], "impacts": ["Burnt"]}}]
IX = S.Entries(NODES)


def ids(*xs: str, named: tuple[str, ...] = ("shop:9",), **kw: Any) -> dict[str, Any]:
    return {"id": "q", "dataset": "d", "group": "g", "expected_exit": "answer", "answer_type": "ids", "answer": list(xs), "named": list(named), **kw}


def other(kind: str, answer: Any, exit_: str = "answer") -> dict[str, Any]:
    return {**ids(), "answer_type": kind, "answer": answer, "expected_exit": exit_}


def table(columns: list[str], *rows: list[Any], origin: str = "run_query") -> dict[str, Any]:
    return {"handle": "set:1", "origin": origin, "kind": "", "complete": True, "ids": [], "table": {"columns": columns, "rows": list(rows)}}


def a_set(*xs: str, origin: str = "expand") -> dict[str, Any]:
    return {"handle": "set:1", "origin": origin, "kind": "Bread", "complete": True, "ids": list(xs), "table": None}


def row(*results: Any, status: str = "answered", text: str = "", values: Any = (), **kw: Any) -> dict[str, Any]:
    return {"id": "q", "way": "w", "repeat": 1, "status": status, "accepted_exit": True,
            "answer": {"text": text, "results": list(results), "values": list(values)} if status in ("answered", "partial") else None, **kw}


def out(r: dict[str, Any], q: dict[str, Any]) -> str:
    return S.score_row(r, q, IX)["outcome"]


BOTH = ids("bread:1", "bread:2")


@pytest.mark.parametrize("result", [
    a_set("bread:1", "bread:2"), a_set("bread:2", "bread:1", "shop:9"),
    table(["id"], ["bread:1"], ["bread:2"]), table(["id"], ["bread:2"], ["bread:1"], ["bread:1"]),
    table(["name"], ["Rye loaf"], ["oat LOAF"]), table(["x"], ["X1"], ["X2"]), table(["id", "n", "why"], ["bread:1", 4, "a"], ["bread:2", 5, None]),
    table(["all"], [["bread:1", "bread:2"]]), table(["shop", "bread"], ["shop:9", "bread:1"], ["shop:9", "bread:2"]),
    table(["b"], [{ENTRY: "bread:1", "label": "Bread", "name": "Rye loaf", "props": {}}], ["bread:2"]),
    table(["b"], [{MAP: [["id", "bread:1"], ["n", 1]]}], [{MAP: [["id", "bread:2"], ["n", 2]]}])])
def test_the_right_entries_are_exact_in_whatever_form_they_come(result):
    s = S.score_row(row(result), BOTH, IX)
    assert s["outcome"] == "exact" and s["strict"] and not s["confident_error"]


def test_entries_that_are_missing_or_too_many():
    assert out(row(a_set("bread:1")), BOTH) == out(row(table(["i"], ["bread:1"])), BOTH) == "partly"
    assert out(row(a_set("bread:1", "bread:2", "bread:3")), BOTH) == out(row(table(["i"], ["bread:1"], ["bread:2"], ["bread:3"])), BOTH) == "partly"
    assert out(row(a_set("bread:3")), BOTH) == out(row(table(["i"], ["bread:3"])), BOTH) == out(row(table(["n"], [2])), BOTH) == "wrong"
    assert all(S.score_row(row(x), BOTH, IX)["confident_error"] for x in (a_set("bread:1"), a_set("bread:3")))


def test_a_set_on_the_way_does_no_harm_but_is_not_strict():
    for extra in (a_set("bread:3"), table(["id"], ["bread:3"])):
        s = S.score_row(row(a_set("bread:1", "bread:2"), extra), BOTH, IX)
        assert s["outcome"] == "exact" and not s["strict"]
    s = S.score_row(row(a_set("bread:1"), table(["id"], ["bread:2"])), BOTH, IX)
    assert s["outcome"] == "exact" and s["strict"]                      # two results that are the answer together
    s = S.score_row(row(a_set("bread:3", origin="resolve_entity"), a_set("bread:1", "bread:2")), BOTH, IX)
    assert s["strict"]                                                  # the look-up only says where it starts


def test_one_table_for_several_entries_of_one_name_is_one_list_for_each():
    """Ariadne gives a set for each entry that carries the name; one table with a column that says which is the same answer."""
    split = table(["of", "id"], ["bread:3", "bread:1"], ["shop:9", "bread:2"])          # both are called "Plain"
    assert out(row(split), ids("bread:1", named=("bread:3",))) == out(row(a_set("bread:1"), a_set("bread:2")), ids("bread:1", named=("bread:3",))) == "exact"
    other_names = table(["of", "id"], ["bread:3", "bread:1"], ["tip:1", "bread:2"])     # a list for everything is no answer for one
    assert out(row(other_names), ids("bread:1", named=("bread:3",))) == "partly"


# -- entries without a name (the coordinator's rule of 2026-12-29) ------------------------------------ #


def test_an_entry_without_a_name_is_known_by_its_text():
    q = ids("tip:1")
    for r in (a_set("tip:1"), table(["id"], ["tip:1"]), table(["t"], ["Let the dough rest for an hour."]),
              table(["shop", "t"], ["shop:9", "let the dough rest for an hour"])):
        assert out(row(r), q) == "exact"
    assert out(row(table(["t"], ["Let the dough rest."])), q) == "wrong"        # another text is no entry


def test_an_entry_without_a_text_is_known_by_its_labels_together():
    q = ids("risk:2")
    assert out(row(table(["scopes", "impacts"], [["Crust"], ["Too dry"]])), q) == "exact"
    assert out(row(table(["r"], [{MAP: [["scopes", ["Crust"]], ["impacts", ["Too dry"]]]}])), q) == "exact"
    assert out(row(table(["scopes", "impacts"], [["Crumb", "Crust"], ["Too dry"]])), q) == "wrong"     # that is risk:1
    assert out(row(a_set("risk:2")), q) == "exact"


def test_two_entries_that_cannot_be_told_apart_need_reading():
    for q, r in ((ids("tip:2"), table(["t"], ["Weigh the salt."])), (ids("risk:3"), table(["s", "i"], [["Crust"], ["Burnt"]])),
                 (ids("bread:3", named=()), table(["name"], ["Plain"]))):
        s = S.score_row(row(r), q, IX)
        assert s["outcome"] == "needs_reading" and s["at_least"] == "wrong" and "confident_error" not in s
    # no doubt: both that fit are asked for, or the result also gives the identifier or the kind
    assert out(row(table(["t"], ["Weigh the salt."])), ids("tip:2", "tip:3")) == "exact"
    assert out(row(table(["id", "t"], ["tip:3", "Weigh the salt."])), ids("tip:2")) == "wrong"
    assert out(row(table(["name", "kind"], ["Plain", "Bread"])), ids("bread:3", named=())) == "exact"


def test_a_label_beside_a_sure_entry_raises_no_doubt():
    assert out(row(table(["id", "impact"], ["risk:1", "Burnt"])), ids("risk:3")) == "wrong"
    assert out(row(table(["n"], [2])), ids("risk:3")) == "wrong"


def test_what_a_person_read_is_used_only_where_it_was_needed():
    rows = [{**row(table(["t"], ["Weigh the salt."])), "id": "a"}, {**row(a_set("bread:3")), "id": "b"}]
    qs = {"a": ids("tip:2"), "b": BOTH}
    got = S.report(rows, qs, {"d": IX})
    assert not got["final"] and got["needs_reading"] == ["w/1/a"] and got["main"]["ways"]["w"]["exact"] == 0
    assert got["main"]["ways"]["w"]["needs_reading"] == 1
    got = S.report(rows, qs, {"d": IX}, {"w/1/a": "exact", "w/1/b": "exact"})
    assert got["final"] and [s["outcome"] for s in got["scored"]] == ["exact", "wrong"]


# -- numbers, values, exits --------------------------------------------------------------------------- #


def test_numbers():
    q = other("number", 2)
    for r in (table(["n"], [2]), table(["shop", "n"], ["Plain", 2]), table(["n"], ["2"]), table(["id"], ["bread:1"], ["bread:2"], ["bread:2"]),
              a_set("bread:1", "bread:2"), table(["n"], [2.0])):
        assert out(row(r), q) == "exact"
    for r in (table(["n"], [3]), a_set("bread:1"), table(["k", "n"], ["a", 2], ["b", 5], ["c", 1])):
        assert out(row(r), q) == "wrong"
    assert out(row(a_set("bread:1", origin="resolve_entity"), values=[{"id": "x", "property": "n", "value": 2}]), q) == "exact"
    assert out(row(table(["n"], [0])), other("number", 0)) == "exact" and out(row(status="insufficient"), other("number", 0)) == "right_refusal"
    assert out(row(table(["n"], [2.3335])), other("number", 2.3333)) == "exact" and out(row(table(["n"], [1001])), other("number", 1000)) == "wrong"


def test_values():
    q = other("value", ["Oven", "Mill"])
    assert out(row(table(["v"], ["mill"], ["Oven"])), q) == out(row(table(["v", "w"], [["Oven", "Mill"], "x"])), q) == "exact"
    assert out(row(a_set("shop:9"), values=[{"id": "shop:9", "property": "has", "value": ["Oven", "Mill"]}]), q) == "exact"
    assert out(row(table(["v"], ["Oven"])), q) == out(row(table(["v"], ["Oven"], ["Mill"], ["Yard"])), q) == "partly"
    s = S.score_row(row(a_set("shop:9", origin="resolve_entity"), text="It has an oven and a mill."), q, IX)
    assert s["outcome"] == "exact" and s["by_sentence"] and not s["strict"]
    day = other("value", "2019-04-02")
    assert out(row(table(["d"], ["2019-04-02T10:00:00Z"])), day) == "exact" and out(row(table(["d"], ["2019-04-03"])), day) == "wrong"
    assert out(row(a_set("shop:9"), text="It opened with 12 ovens."), other("value", "2")) == "wrong"


def test_exits():
    nothing, absent = other("ids", [], "nothing_found"), other("ids", None, "not_in_graph")
    refused, beyond = row(status="insufficient"), row(status="not_expressible")
    assert out(refused, nothing) == out(beyond, nothing) == out(refused, absent) == out(beyond, absent) == "right_refusal"
    assert S.score_row(beyond, absent, IX)["same_exit"] and not S.score_row(refused, absent, IX)["same_exit"]
    assert out(refused, BOTH) == out(beyond, BOTH) == "wrong_refusal"
    assert out(row(a_set("bread:1")), nothing) == "needs_reading"
    assert S._settled({}, "wrong", "answered")["confident_error"] and not S._settled({}, "right_refusal", "answered")["confident_error"]
    assert out(row(table(["n"], [0])), nothing) == "right_refusal"                                      # "0" says there is none
    assert out(row(table(["n"], [0]), values=[{"id": "x", "property": "count", "value": 0}]), nothing) == "right_refusal"
    stopped = row(status="insufficient", accepted_exit=False)
    assert out(stopped, nothing) == out(stopped, BOTH) == "no_answer" and out(row(status="error"), BOTH) == "lost"
    assert not S.score_row(row(a_set("bread:1"), status="partial"), BOTH, IX)["confident_error"]        # it says it is not whole


def test_an_answer_that_may_say_there_is_none_needs_reading_in_every_way():
    nothing, told = other("ids", [], "nothing_found"), [{"tool": "x", "code": "empty"}]
    for r in (row(a_set("bread:3"), queries=told), row(table(["n"], [7]), queries=told), row(a_set("bread:3"))):  # whether or not a tool said "empty"
        s = S.score_row(r, nothing, IX)
        assert (s["outcome"], s["at_least"], s["at_most"]) == ("needs_reading", "wrong", "right_refusal")
        assert out(r, BOTH) == "wrong"                                                                  # there was something to find
    got = S.report([{**row(a_set("bread:3"), queries=told), "way": w} for w in ("ariadne-neo4j", "free-cypher")], {"q": nothing}, {"d": IX},
                   {"free-cypher/1/q": "right_refusal"})
    assert not got["final"] and got["gates_if_open_runs_are"]["lenient"]["at_least"]["G1"]["difference"] == 1
    assert got["gates_if_open_runs_are"]["strict"]["at_most"]["G1"]["difference"] == 0


def test_a_question_is_read_by_its_store_identifiers():
    raw = {"id": "q", "dataset": "d", "expected_exit": "answer", "answer_type": "ids", "answer": ["X1"], "question": "?", "means": "secret",
           "answer_entries": [{"id": "X1", "graph_id": "bread:1"}], "named_entries": [{"id": None, "graph_id": None}, {"id": "S", "graph_id": "shop:9"}]}
    got = S.question(raw)
    assert got["answer"] == ["bread:1"] and got["named"] == ["shop:9"] and "secret" not in str(got)
    with pytest.raises(ValueError):
        S.question({**raw, "answer": None, "answer_entries": []})
    with pytest.raises(ValueError, match="no entry of this graph"):
        S.score_row(row(a_set("bread:1")), ids("bread:77"), IX)


# -- many runs ---------------------------------------------------------------------------------------- #


def test_only_if_all_repeats_agree():
    def agreed(*rs: dict[str, Any], q: dict[str, Any] = BOTH) -> str:
        return S.if_all_agree(list(rs), [S.score_row(r, q, IX) for r in rs], q, IX)["outcome"]

    right, more, wrong = row(a_set("bread:1", "bread:2")), row(table(["id", "n"], ["bread:2", 1], ["bread:1", 1])), row(a_set("bread:3"))
    assert agreed(right, more, right) == "exact" and agreed(right, right, wrong) == "no_answer" and agreed(wrong, wrong, wrong) == "wrong"
    same_word = [row(table(["id", "state"], [i, "Draft"])) for i in ("bread:1", "bread:2", "bread:3")]
    assert agreed(*same_word) == "no_answer"                                    # a column that repeats is no agreement
    none = other("ids", [], "nothing_found")
    assert agreed(row(status="insufficient"), row(status="not_expressible"), q=none) == "right_refusal"
    assert agreed(row(table(["n"], [2])), row(table(["n"], [3])), q=other("number", 2)) == "no_answer"
    assert agreed(right, row(status="error")) == "lost"


def scored(way: str, outcomes: str, repeat: int = 1, **kw: Any) -> list[dict[str, Any]]:
    names = {"e": "exact", "p": "partly", "w": "wrong", "r": "right_refusal", "x": "wrong_refusal", "n": "no_answer", "l": "lost"}
    return [{"id": f"q{n}", "way": way, "repeat": repeat, "outcome": names[c], "confident_error": c in "pw",
             "expected_exit": "nothing_found" if c == "r" else "answer", "strict": c == "e", **kw} for n, c in enumerate(outcomes)]


def test_the_gates_read_as_the_plan_writes_them():
    one, two = "free-cypher", "free-gremlin"
    neo, gre = "ariadne-neo4j", "ariadne-gremlin"
    good = scored(neo, "e" * 95 + "x" * 5) + scored(gre, "e" * 95 + "x" * 5) + scored(one, "e" * 80 + "w" * 20) + scored(two, "e" * 60 + "w" * 40)
    g = S.gates(good)
    assert all(g[k]["passed"] for k in ("G1", "G2", "G3", "G4", "G5"))
    assert g["G1"]["difference"] == -0.2 and g["G1"]["high"] < 0 and g["G2"]["difference"] == 0.15 and g["G3"]["difference"] == 0.35
    # exactly 5 points below still passes, 6 does not; exactly 10 above passes
    assert S.gates(scored(neo, "e" * 90 + "x" * 10) + scored(one, "e" * 95 + "x" * 5))["G2"]["passed"]
    assert not S.gates(scored(neo, "e" * 89 + "x" * 11) + scored(one, "e" * 95 + "x" * 5))["G2"]["passed"]
    assert S.gates(scored(gre, "e" * 70 + "x" * 30) + scored(two, "e" * 60 + "x" * 40))["G3"]["passed"]
    # a difference that may be zero is no pass, however it looks
    weak = S.gates(scored(neo, "e" * 97 + "w" * 3) + scored(one, "w" * 2 + "e" * 94 + "w" * 4))["G1"]
    assert weak["difference"] < 0 <= weak["high"] and not weak["passed"]
    assert not S.gates(scored(neo, "e" * 98 + "ww") + scored(gre, "e" * 100))["G4"]["passed"]
    assert not S.gates(scored(neo, "e" * 89 + "w" * 11) + scored(gre, "e" * 100))["G5"]["passed"]
    assert S.gates(scored(neo, "e"))["G1"] is None


def test_lost_runs_are_in_no_share_and_lost_calls_in_no_pair():
    rows = scored("ariadne-neo4j", "ell") + scored("ariadne-gremlin", "eee")
    s = S.summary(rows, "ariadne-neo4j")
    assert s["lost"] == 2 and s["exact"] == 1 and S.agreement(rows, "ariadne-neo4j", "ariadne-gremlin")["pairs"] == 1
    rows[3]["lost_calls"] = 1
    assert S.agreement(rows, "ariadne-neo4j", "ariadne-gremlin") is None


def test_the_interval_resamples_questions_not_runs():
    # three equal repeats of ten questions say no more than one
    one = scored("a", "eeeeewwwww") + scored("b", "wwwwwwwwww")
    three = [r for k in (1, 2, 3) for r in scored("a", "eeeeewwwww", k) + scored("b", "wwwwwwwwww", k)]
    assert S.difference(one, "a", "b", "exact") == S.difference(three, "a", "b", "exact")


def test_refusals_are_counted_both_ways():
    s = S.summary(scored("a", "eexr"), "a")
    assert s["wrong_not_in_graph"] == pytest.approx(1 / 3) and s["right_not_in_graph"] == 1 and s["answered"] == 0.5 and s["exact_of_answered"] == 1


def test_v11_gives_both_results_from_one_run():
    r = row(status="insufficient", v11={"calls": 2}, without_v11={"status": "answered", "answer": row(a_set("bread:3"))["answer"]})
    got = S.report([r], {"q": other("ids", [], "nothing_found")}, {"d": IX}, {"w/1/q": "wrong"})
    assert got["scored"][0]["outcome"] == "wrong" and got["with_v11"]["ways"]["w"]["outcomes"] == {"right_refusal": 1}
    assert got["v11_changed"] == [{"id": "q", "way": "w", "repeat": 1, "without": "wrong", "with": "right_refusal"}]


def test_every_gate_is_there_under_both_rules():
    """An extra set cited beside the right one is forgiven by the lenient rule only."""
    kind = row(a_set("bread:1", "bread:2"), a_set("bread:3"))
    clean = row(a_set("bread:1", "bread:2"))
    got = S.report([{**(kind if w.startswith("ariadne") else clean), "way": w}
                    for w in ("free-cypher", "free-gremlin", "ariadne-neo4j", "ariadne-gremlin")], {"q": BOTH}, {"d": IX})
    assert got["main"]["gates"]["G2"]["difference"] == 0 and got["strict"]["gates"]["G2"]["difference"] == -1
    assert got["strict"]["gates"]["G1"]["difference"] == 1 and got["strict"]["ways"]["ariadne-neo4j"]["outcomes"] == {"partly": 1}
    assert got["main"]["ways"]["free-cypher"] == got["strict"]["ways"]["free-cypher"] and got["strict"]["gates"]["G4"]["share"] == 1
    assert S.strictly({"outcome": "exact", "strict": False, "by_a_person": True, "status": "answered"})["outcome"] == "exact"


# -- intervals over facts ------------------------------------------------------------------------------ #


def as_before(diffs: list[float]) -> tuple[float, float]:
    """The interval as it was before facts were drawn: single questions."""
    rnd, n = random.Random(S.SEED), len(diffs)
    means = sorted(sum(rnd.choices(diffs, k=n)) / n for _ in range(S.DRAWS))
    return means[int(0.025 * S.DRAWS)], means[min(S.DRAWS - 1, int(0.975 * S.DRAWS))]


def test_without_facts_the_interval_is_the_old_one_to_the_last_digit():
    rnd = random.Random(1)
    for n in (1, 7, 60):
        d = [rnd.choice((-1, -2 / 3, -1 / 3, 0.0, 1 / 3, 2 / 3, 1)) for _ in range(n)]
        assert S.interval(d) == S.interval(d, [f"q{i}" for i in range(n)]) == as_before(d)


def test_a_drawn_fact_brings_all_its_questions():
    # two facts, one with three questions: a draw is one of three means, and none other
    assert S.interval([1.0, 1.0, 1.0, 0.0], ["a", "a", "a", "b"]) == (0.0, 1.0)
    rnd, seen = random.Random(S.SEED), set()
    for _ in range(200):
        one = rnd.choices([(3.0, 3), (0.0, 1)], k=2)
        seen.add(sum(x for x, _ in one) / sum(n for _, n in one))
    assert seen == {0.0, 0.75, 1.0}
    # wordings of one fact that go together say no more than the fact: the interval gets wider, and the difference stays
    d, of = [1.0, 0.0] * 20, [i % 8 for i in range(40)]
    low, high = S.interval(d, of)
    assert high - low > 1.5 * (S.interval(d)[1] - S.interval(d)[0])


def test_facts_belong_to_their_graph_and_reach_the_gates():
    def rows(way: str, outcomes: str, **kw: Any) -> list[dict[str, Any]]:
        return [{**s, "dataset": "d", "fact": f"f{n // 4}", **kw} for n, s in enumerate(scored(way, outcomes))]

    one, neo = "w" * 8 + "e" * 32, "e" * 40
    plain = S.gates(scored("ariadne-neo4j", neo) + scored("free-cypher", one))["G1"]
    facts = S.gates(rows("ariadne-neo4j", neo) + rows("free-cypher", one))["G1"]
    assert facts["difference"] == plain["difference"] == -0.2 and (facts["questions"], facts["drawn"], plain["drawn"]) == (40, 10, 40)
    assert facts["high"] - facts["low"] > plain["high"] - plain["low"] and plain["passed"] and not facts["passed"]
    assert S.draw_group({"id": "a", "dataset": "d", "fact": "f"}) != S.draw_group({"id": "a", "dataset": "e", "fact": "f"})
    assert S.draw_group({"id": "a", "dataset": "d", "fact": None}) != S.draw_group({"id": "b", "dataset": "d", "fact": None})


def test_a_fact_is_read_as_the_bank_writes_it():
    raw = {"id": "q", "dataset": "d", "expected_exit": "answer", "answer_type": "ids", "answer": ["bread:1"], "question": "?"}
    a, b = ({**raw, "id": i, "fact": ["shop:9", [["SELLS", "out", "Bread"]], None, c]} for i, c in (("a", False), ("b", True)))
    assert S.question(a)["fact"] == S.question({**a, "id": "c"})["fact"] != S.question(b)["fact"] and S.question(raw)["fact"] is None
    # through the whole report, also in the table of repeats that agree
    made = [{**row(a_set("bread:1")), "way": w, "id": i, "repeat": n} for w in ("ariadne-neo4j", "free-cypher") for i in ("a", "c", "b") for n in (1, 2)]
    got = S.report(made, {i: S.question({**x, "id": i}) for i, x in (("a", a), ("c", a), ("b", b))}, {"d": IX})
    for part in (got["main"], got["strict"], got["only_if_all_agree"], got["only_if_all_agree"]["strict"]):
        assert (part["gates"]["G1"]["questions"], part["gates"]["G1"]["drawn"]) == (3, 2) and all(x["drawn"] == 2 for x in part["differences"])
