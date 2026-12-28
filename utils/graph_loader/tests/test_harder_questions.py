"""Era 2 Step 14: the harder questions. Known answers are checked against answers worked out by hand."""

from __future__ import annotations

import random
from types import SimpleNamespace
from typing import Any

import pytest

from utils.graph_loader.protocol import harder as H


def _shop() -> tuple[dict[str, Any], list[dict[str, Any]], list[dict[str, Any]]]:
    """Two suppliers, five products, four orders.

    Acme supplies tea 10, jam 20 and rye (no price). Bolt supplies jam 20, oil 30 and nut 40.
    Order 1 holds tea and jam, order 2 holds jam twice, order 3 holds oil, order 4 holds nut.
    """
    def n(i: str, label: str, name: str, **p: Any) -> dict[str, Any]:
        return {"id": i, "label": label, "name": name, "properties": p}

    nodes = [n("S1", "Supplier", "Acme"), n("S2", "Supplier", "Bolt"),
             n("P1", "Product", "Tea", price=10.0, tags=["hot", "green"], state="new", sku="1"),
             n("P2", "Product", "Jam", price=20.0, tags=["red"], state="new", sku="1"),
             n("P3", "Product", "Rye", price="NULL", tags=[], state="old", sku="2"),
             n("P4", "Product", "Oil", price=30.0, tags=["green"], state="old", sku="2"),
             n("P5", "Product", "Nut", price=40.0, tags=["red"], state="new", sku="2"),
             *(n(f"O{i}", "Order", f"order {i}", day=f"2020-01-0{i}") for i in range(1, 5))]
    pairs = [("SUPPLIES", "S1", "P1"), ("SUPPLIES", "S1", "P2"), ("SUPPLIES", "S1", "P3"), ("SUPPLIES", "S2", "P2"),
             ("SUPPLIES", "S2", "P4"), ("SUPPLIES", "S2", "P5"), ("HOLDS", "O1", "P1"), ("HOLDS", "O1", "P2"),
             ("HOLDS", "O2", "P2"), ("HOLDS", "O2", "P2"), ("HOLDS", "O3", "P4"), ("HOLDS", "O4", "P5")]
    card = {"dataset": "shop", "audience": "general", "node_labels": ["Order", "Product", "Supplier"],
            "node_properties": {"Product": {"id": {"type": "string"}, "name": {"type": "string"}, "price": {"type": "number"},
                                            "tags": {"type": "array"}, "state": {"type": "string"}, "sku": {"type": "string"}},
                                "Order": {"day": {"type": "date"}}, "Supplier": {}}}
    return card, nodes, [{"type": t, "source_id": a, "target_id": b, "properties": {}} for t, a, b in pairs]


SUPPLIES, HELD_BY, IN_ORDER = ("SUPPLIES", "out", "Product"), ("HOLDS", "in", "Order"), ("HOLDS", "out", "Product")
SUPPLIED_BY = ("SUPPLIES", "in", "Supplier")


@pytest.fixture
def facts() -> H.Facts:
    return H.Facts(*_shop()[1:])


@pytest.mark.parametrize(("start", "steps", "condition", "by_hand"), [
    ("S1", [SUPPLIES], None, {"P1", "P2", "P3"}),
    ("S1", [SUPPLIES, HELD_BY], None, {"O1", "O2"}),                       # order 1 twice, order 2 by a repeated link
    ("S2", [SUPPLIES, HELD_BY], None, {"O1", "O2", "O3", "O4"}),
    ("P2", [SUPPLIED_BY, SUPPLIES], None, {"P1", "P2", "P3", "P4", "P5"}),  # the start is among them
    ("O3", [IN_ORDER, SUPPLIED_BY], None, {"S2"}),
    ("S1", [SUPPLIES], ("price", "at least", 20.0), {"P2"}),                # rye has no price
    ("S1", [SUPPLIES], ("price", "at most", 20.0), {"P1", "P2"}),
    ("S2", [SUPPLIES], ("tags", "includes", "green"), {"P4"}),
    ("S1", [SUPPLIES], ("state", "is", "new"), {"P1", "P2"}),
    ("P2", [HELD_BY], ("day", "at least", "2020-01-02"), {"O2"}),
])
def test_a_known_answer_is_what_a_person_works_out(facts, start, steps, condition, by_hand):
    c = condition and dict(zip(("property", "op", "value"), condition, strict=True))
    assert facts.answer(start, steps, c)[-1] == by_hand


def test_the_set_before_the_condition_is_kept_apart(facts):
    before, after = facts.answer("S1", [SUPPLIES], {"property": "price", "op": "at least", "value": 20.0})
    assert (before, after) == ({"P1", "P2", "P3"}, {"P2"})


def test_a_condition_holds_for_some_uses_no_key_and_needs_values(facts):
    card = _shop()[0]
    got = {(c["property"], c["op"]) for s in range(200)
           if (c := H.conditions(facts, card, "Product", {"P1", "P2", "P4", "P5"}, random.Random(s)))}
    assert got == {("price", "at least"), ("price", "at most"), ("tags", "includes"), ("state", "is")}   # no sku, no name
    # for Acme's three products, two of three have a price or a tag: too few to ask about
    got = {c["property"] for s in range(50) if (c := H.conditions(facts, card, "Product", {"P1", "P2", "P3"}, random.Random(s)))}
    assert got == {"state"}


def test_a_small_record_in_a_list_is_passed_over():
    """A list may hold records, as in ``prizes: [{"year": 2001}]``. The plain values beside them still make a condition."""
    card, nodes, links = _shop()
    card["node_properties"] = {"Product": {"tags": {"type": "array"}}}
    products = {"P1", "P2", "P4", "P5"}
    for n in nodes:
        if n["id"] in products:
            n["properties"]["tags"] = [{"year": 2001, "place": 2}, ["a", "b"], *n["properties"]["tags"]]
    drawn = [H.conditions(H.Facts(nodes, links), card, "Product", products, random.Random(s)) for s in range(20)]
    assert {c["value"] for c in drawn if c} == {"hot", "green", "red"}
    for n in nodes:
        if n["id"] in products:
            n["properties"]["tags"] = [{"year": 2001, "place": 2}]
    assert H.conditions(H.Facts(nodes, links), card, "Product", products, random.Random(1)) is None


def test_drawn_plans_keep_the_limits(facts):
    card = _shop()[0]
    used: set[str] = set()
    plans = [p for f in H.FORMS for p in H.draw(facts, card, f, used=used, tuning=lambda i: i != "S2")]
    assert plans and "S2" not in used and len(used) == len(plans)
    assert {p["ref"] == p["start"] for p in plans} == {True, False}
    for p in plans:
        sets = facts.answer(p["start"], [tuple(s) for s in p["steps"]], p["condition"])
        assert sorted(sets[-1]) == p["gold"] and len(p["gold"]) >= (2 if p["count"] else 1)
        if len(p["steps"]) == 2:
            assert 2 <= len(p["between"]) <= 20 and p["start"] not in p["gold"] and p["gold"] != p["between"]


PLAN = {"form": "condition", "start": "S1", "ref": "Acme", "kind": "Supplier", "steps": [list(SUPPLIES)],
        "condition": {"property": "price", "op": "at least", "value": 20.0}, "count": False, "between": [], "gold": ["P2"]}


def test_a_plan_in_plain_words():
    card = _shop()[0]
    assert H.in_words(card, PLAN) == (
        "Start with the supplier Acme. Take the products that it has a SUPPLIES link to. "
        "Keep only those whose price is at least 20. List them.")


def test_a_link_within_one_kind_reads_differently_in_each_direction():
    ways = [{**PLAN, "kind": "Product", "condition": None, "steps": [list(IN_ORDER), ["NEXT_TO", way, "Product"]]} for way in ("out", "in")]
    a, b = (H.in_words(_shop()[0], p) for p in ways)
    assert "Take the products that any of them has a NEXT_TO link to." in a
    assert "Take the products that have a NEXT_TO link to any of them." in b


@pytest.mark.parametrize(("text", "bad"), [
    ("Which products supplied by Acme cost at least 20?", ""), ("Which products cost at least 20?", "reference"),
    ("Which products supplied by Acme cost at least 20.5?", "value"), ("Which products of Acme cost 120 or more?", "value"),
    ("How many products supplied by Acme cost at least 20?", "not how many"), ("", "empty")])
def test_a_wording_needs_the_reference_the_value_and_the_right_ask(text, bad):
    got = H.problems(_shop()[0], PLAN, text)
    assert (not got) if not bad else bad in got[0]


def _picks(*wanted: str):
    """A reader that picks the plan with (``its``) or without the condition, or replies as given."""
    left = list(wanted)

    def reader(messages, tools):
        want, lines = left.pop(0), messages[1]["content"].split("\n")
        for ln in lines:
            if ln[:1].isdigit() and "SUPPLIES" in ln and "HOLDS" not in ln and ("price" in ln) is (want == "its") and want in ("its", "bare"):
                return SimpleNamespace(text=ln.split(".")[0])
        return SimpleNamespace(text=want)
    return reader


@pytest.mark.parametrize(("replies", "kept"), [
    (("its", "its"), True), (("hm", "its", "its"), True), (("its", "bare"), False), (("none", "its"), False),
    (("99", "99", "99", "its"), False)])
def test_both_replies_must_pick_the_plan(facts, replies, kept):
    why = H.another_meaning(_shop()[0], facts, PLAN, "Which products of Acme cost at least 20?", _picks(*replies))
    assert (why is None) is kept


def test_the_other_plans_hold_the_one_without_its_condition_or_second_step(facts):
    bare, *others = H.other_plans(facts, PLAN)
    assert bare["condition"] is None and bare["steps"] == PLAN["steps"] and len(others) <= 4
    assert all(p["steps"][-1][2] == "Product" and p["steps"] != PLAN["steps"] for p in others)
    two = {**PLAN, "condition": None, "steps": [list(SUPPLIES), list(HELD_BY)]}
    assert H.other_plans(facts, two)[0]["steps"] == [list(SUPPLIES)]


def _q(form: str, gold: list[str], between: tuple[str, ...] = ()) -> dict[str, Any]:
    return {"id": "HQ-1", "question": "?", "card_gen": {"tier": form, "anchor": "S1", "gold_ids": gold, "between": list(between),
                                                       "count": form.startswith("count")}}


@pytest.mark.parametrize(("form", "sets", "verdict"), [
    ("condition", [["P2"]], "right"), ("condition", [["S1"], ["P2"]], "right"),
    ("condition", [["P1", "P2", "P3"], ["P2"]], "right_among_others"),      # the set before the condition hides nothing
    ("condition", [["P1", "P2", "P3"]], "wrong"), ("condition", [["P2"], ["P9"]], "right_among_others"),
    ("two_steps", [["P1", "P4"], ["P2"]], "right"), ("two_steps", [["P1", "P4"]], "wrong"), ("two_steps", [], "wrong")])
def test_a_set_is_right_only_by_itself_or_with_the_way_to_it(form, sets, verdict):
    q = _q(form, ["P2"], ("P1", "P4") if form == "two_steps" else ())
    assert H.score(q, {"status": "answered", "sets": sets}, lambda m, t: pytest.fail("no reading is needed"))["verdict"] == verdict


@pytest.mark.parametrize(("replies", "sets", "verdict"), [
    (('{"number": 2}', '{"number": 2.0}'), [], "right"), (('{"number": 3}', '{"number": 3}'), [["O1", "O2"]], "wrong"),
    (('{"number": 2}', '{"number": 3}'), [], "open"), (('{"number": null}', '{"number": null}'), [["O1", "O2"]], "set_only"),
    (('{"number": null}', '{"number": null}'), [["O1"]], "wrong"), (("hm", "hm", "hm", '{"number": 2}'), [], "open")])
def test_a_count_is_read_from_the_text_twice_and_never_told_the_truth(replies, sets, verdict):
    left, seen = list(replies), []

    def reader(messages, tools):
        seen.append(messages[1]["content"])
        return SimpleNamespace(text=left.pop(0))
    got = H.score(_q("count_one_step", ["O1", "O2"]), {"status": "answered", "sets": sets, "answer_text": "Two."}, reader)
    assert got["verdict"] == verdict and not left and len(set(seen)) == 2 and not any("truth" in s or "O1" in s for s in seen)


def test_no_answer_and_a_lost_run_are_not_wrong():
    q = _q("condition", ["P2"])
    got = [H.score(q, r, None) for r in ({"status": "insufficient", "reason": "step budget spent"}, {"status": "harness_error"})]
    assert [g["verdict"] for g in got] == ["no_answer", "lost"] and got[0]["on_budget"]
    c = H.counts(got)["condition"]
    assert (c["n"], c["no_answer"], c["on_budget"], c["lost"], c["wrong"]) == (2, 1, 1, 1, 0)


def test_the_known_answers_use_nothing_of_ariadnes():
    import ast
    from pathlib import Path

    names = {n.module for n in ast.walk(ast.parse(Path(H.__file__).read_text())) if isinstance(n, ast.ImportFrom)}
    assert not [m for m in names if m and m.startswith("utils.agent")]
