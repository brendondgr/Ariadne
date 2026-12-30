"""What a person sees of a run that needs reading, on the invented bakery. Nothing here is a question of the study."""

from __future__ import annotations

import json
import random
import re

import pytest

from utils.study import reading as R
from utils.study.tables import ENTRY
from utils.study.tests.test_score import NODES, a_set, row, table

SHOWN = {"d": R.Shown(NODES, {"SoldWith", "TRAINED"})}
Q = {"q": {"id": "q", "dataset": "d", "question": "Which breads are sold with it?", "expected_exit": "nothing_found", "answer_type": "ids", "answer": [],
           "means": "SECRET", "fact": ["SECRET", [["SOLD_WITH", "out", "SECRET"]], None, False]}}


def test_a_set_and_a_query_that_say_the_same_look_the_same():
    s = SHOWN["d"]
    asked = [table(["x.id", "x.name"], ["bread:2", "Oat loaf"], ["bread:1", "Rye loaf"], ["bread:1", "Rye loaf"]),
             table(["x"], [{ENTRY: "bread:1", "label": "Bread", "name": "Rye loaf", "props": {}}], ["bread:2"]),
             table(["name", "label", "code"], ["Rye loaf", "Bread", "B-1"], ["Oat loaf", "Bread", "B-2"])]
    want = s.result(a_set("bread:1", "bread:2"))
    assert want == {"lines": ["bread:1: Rye loaf (Bread)", "bread:2: Oat loaf (Bread)"]} and all(s.result(t) == want for t in asked)
    assert s.result(table(["n"], [0]))["lines"] == ["0"] and "tip:1: Let the dough rest" in s.entry("tip:1")
    assert s.result(table(["rel", "x.id"], ["SOLD_WITH", "bread:1"]))["lines"] == ["sold with | bread:1: Rye loaf (Bread)"]
    assert s.result(table(["rel", "l", "x.id"], ["TRAINED", ["Bread", "CapecObject"], "bread:1"]))["lines"] == ["trained | bread:1: Rye loaf (Bread)"]
    many = s.result(a_set(*(f"z{i}" for i in range(90))))
    assert len(many["lines"]) == R.SHOWN and many["and_more"] == 30


@pytest.mark.parametrize("text,want", [
    ("None: run_cypher on `SoldWith` returned nothing (set:3).", "None: […] on sold with returned nothing ([…])."),
    ("No SOLD_WITH link, says the Gremlin query.", "No sold with link, says the […]."),
    ("I used expand(from=set:1) and `filter`.", "I used […]."),
    ("A tool called Path Traversal answers DNS queries.", "A tool called Path Traversal answers DNS queries."),
    ("Bakers expand the filter of rye; describe it.", "Bakers expand the filter of rye; describe it.")])
def test_words_that_tell_the_way_are_taken_out(text, want):
    got = R.plain(text, SHOWN["d"].links)
    assert got == want


def test_the_reader_sees_no_way_and_the_verdicts_come_back_under_it():
    rows = [(f"{w}/{n}/q", {**row(r, text="There is none in Neo4j, see set:2."), "way": w, "repeat": n, "id": "q"})
            for w, r in (("free-cypher", table(["n"], [7])), ("ariadne-gremlin", a_set("bread:3"))) for n in (1, 2)]
    items, key = R.for_a_reader(rows, Q, SHOWN, random.Random(3))
    seen = json.dumps(items)
    assert not any(x in seen for x in ("free", "ariadne", "cypher", "gremlin", "repeat", "Neo4j", "set:", "SECRET", "handle", "origin", "way"))
    assert sorted(key.values()) == sorted(n for n, _ in rows) and list(key.values()) != [n for n, _ in rows]
    with pytest.raises(SystemExit):
        R.verdicts(items, key)
    for i in items:
        i["verdict"] = "wrong"
    items[0]["verdict"] = "right_refusal"
    assert R.verdicts(items, key)[key["1"]] == "right_refusal"
    items[0]["verdict"] = "exact"                                   # not a choice here
    with pytest.raises(SystemExit):
        R.verdicts(items, key)


def test_the_reader_is_told_that_none_directly_is_right():
    told, seen = R.READER["examples"], json.dumps(R.READER).lower()
    assert [e["verdict"] for e in told] == ["right_refusal", "right_refusal", "right_refusal", "wrong"] and all({"question", "known_answer", "reply", "why"} <= set(e) for e in told)
    assert not any(x in seen for x in ("ariadne", "cypher", "gremlin", "set:"))
    # the clear statement decides: every right example makes it, also the one whose nearby entries "concern" the thing asked about; the wrong one doesn't
    assert [bool(re.search(r"\bno\b", e["reply"].lower())) for e in told] == [True, True, True, False]
    assert "come through" in told[2]["reply"] and "none directly, or none of its own" in seen and "choose wrong" in seen


def test_an_entry_is_printed_with_one_identifier_whichever_the_way_returned():
    s = R.Shown([{"id": "ap--1", "label": "Technique", "name": "Kneading", "properties": {"attack_id": "T1", "stix_id": "ap--1"}}], ())
    assert s.result(a_set("T1")) == s.result(table(["t.id"], ["ap--1"])) == {"lines": ["T1: Kneading (Technique)"]}
