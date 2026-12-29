"""Entities with very long values or very many properties (agent-loop.md, T7, V4, P5).

An invented kitchen: one recipe whose notes and authors are very long, and a kind with 300 properties. A scripted model,
no model server and no database.
"""

from __future__ import annotations

import json
import random
import re

import pytest

from utils.agent import agent as AG
from utils.agent import tools as T
from utils.agent.catalog import catalog_for
from utils.agent.contracts import AgentRequest, AnswerEnvelope, Budget
from utils.agent.exact import WIDE, GremlinBackend
from utils.agent.log import RunLog
from utils.agent.tests import test_tools as TT
from utils.agent.tests.scripted import ScriptedModel

NOTES = "Stir slowly. " * 40_000 + "The secret is \"saffron\"."
AUTHORS = [f"Cook number {i}" for i in range(5_000)]
CARD = {"name": "kitchen", "entities": [
    {"label": "Recipe", "key": "name", "properties": {"name": "str", "year": "int", "notes": "str", "authors": "list"}},
    {"label": "Cook", "key": "name", "properties": {"name": "str"}}],
    "relations": [{"label": "madeBy", "subj_label": "Recipe", "obj_label": "Cook", "properties": {}}]}
SHORT = {"name": "Toast", "year": 1990, "notes": "Butter it.", "authors": ["Bea"]}
LONG = {"name": "Harvest Stew", "year": 1987, "notes": NOTES, "authors": AUTHORS}
CAT = catalog_for(CARD)


@pytest.fixture(autouse=True)
def graph(monkeypatch):
    monkeypatch.setattr(TT, "NODES", {"R1": ("Recipe", "Harvest Stew"), "R2": ("Recipe", "Toast"), "K1": ("Cook", "Bea")})
    monkeypatch.setattr(TT, "PROPS", {"R1": LONG, "R2": SHORT, "K1": {"name": "Bea"}})
    monkeypatch.setattr(TT, "EDGES", [("R1", "madeBy", "K1"), ("R2", "madeBy", "K1")])
    monkeypatch.setattr(AG, "backend_for", lambda catalog, client: TT.MemoryBackend())


def ask(tmp_path, steps, **kw):
    path = str(tmp_path / "runs.sqlite")
    env = AG.ask(AgentRequest(question="What is known about Harvest Stew?", graph="kitchen", budget=Budget(steps=8, seconds=60)),
                 ScriptedModel(steps), {"kitchen": CAT}, {"kitchen": None}, path, **kw)
    assert AnswerEnvelope.model_validate(env.model_dump(mode="json")) == env
    with RunLog(path) as log:
        return env, [e.payload["content"] for e in log.events(env.run_id) if e.type == "tool_result"]


def finish(prop, value, entity="R1"):
    return [("finish", {"answer": "See the value.", "handles": ["set:1"], "values": [{"id": entity, "property": prop, "value": value}]})]


LOOK = [("describe", {"target": "R1"}), ("expand", {"from": ["K1"], "relation": "madeBy", "direction": "in"})]


# -- shorten ------------------------------------------------------------------------ #

def test_below_the_limit_nothing_changes():
    assert T.shorten(SHORT) == (SHORT, {}) and T.shorten({}) == ({}, {})
    at = {"a": "x" * (T.ENTITY_CHARS - len('{"a": ""}'))}
    assert T._size(at) == T.ENTITY_CHARS and T.shorten(at) == (at, {})
    assert T.shorten({"a": at["a"] + "x"})[1]["a"]["of"] == len(at["a"]) + 1


def test_the_longest_values_are_cut_and_every_property_stays():
    out, cut = T.shorten(LONG)
    assert list(out) == list(LONG) and out["name"] == "Harvest Stew" and out["year"] == 1987
    assert T._size(out) <= T.ENTITY_CHARS and set(cut) == {"notes", "authors"}
    assert NOTES.startswith(out["notes"]) and cut["notes"] == {"shown": len(out["notes"]), "of": len(NOTES), "unit": "characters"}
    assert out["authors"] == AUTHORS[:len(out["authors"])]
    assert cut["authors"] == {"shown": len(out["authors"]), "of": 5_000, "unit": "items"}


def test_a_list_whose_first_item_is_too_long_shows_its_start():
    out, cut = T.shorten({"notes": [NOTES, "b"]})
    assert len(out["notes"]) == 1 and NOTES.startswith(out["notes"][0]) and out["notes"][0]
    assert cut["notes"] == {"shown": len(out["notes"][0]), "of": len(NOTES) + 1, "unit": "characters"}


def test_any_entity_fits_and_what_is_cut_is_said():
    rnd = random.Random(20261229)
    for _ in range(300):
        props = {}
        for i in range(rnd.randint(1, 60)):
            text = "".join(rnd.choice('ab "\\\n\té') for _ in range(int(10 ** rnd.uniform(0, 4.5))))
            props[f"p{i}"] = rnd.choice([text, rnd.randint(0, 9), True, [text[j:j + 50] for j in range(0, len(text), 50)], [text]])
        out, cut = T.shorten(props)
        assert list(out) == list(props) and T._size(out) <= T.ENTITY_CHARS
        assert bool(cut) == (T._size(props) > T.ENTITY_CHARS)
        for k, v in props.items():
            assert (out[k] == v) == (k not in cut)
            if k in cut:
                assert cut[k]["shown"] < cut[k]["of"]
                assert v.startswith(out[k]) if isinstance(v, str) else all(a.startswith(b) for a, b in zip(v, out[k]))


# -- a whole run --------------------------------------------------------------------- #

def test_a_short_value_beside_a_very_long_one_is_answered(tmp_path):
    env, results = ask(tmp_path, [LOOK, finish("year", 1987)])
    assert len(json.dumps(results[0])) < T.ENTITY_CHARS + 2_000 and results[0]["properties"]["year"] == 1987
    assert not any(w in results[0]["note"] for w in ("Stew", "Stir", "notes"))      # no text of the graph among our words
    assert env.status == "answered" and env.answer.values[0].value == 1987
    n, = env.notices
    assert (n.code, n.source, n.entity, [p.property for p in n.parts]) == ("shortened", "describe", "R1", ["authors", "notes"])
    shown = results[0]["shortened"]["notes"]["shown"]
    assert f"notes ({shown:,} of {len(NOTES):,} characters)" in n.text
    # the recipe is what the answer gives, so its long text is named; its list of authors stands in the notice only
    assert env.answer.text.endswith(f"some very long values: notes ({shown:,} of {len(NOTES):,} characters).")


def test_an_answer_that_does_not_rest_on_a_shortened_value_says_nothing_of_it(tmp_path):
    env, _ = ask(tmp_path, [[("describe", {"target": "R1"}), ("resolve_entity", {"text": "Bea"}), ("expand", {"from": ["R1"], "relation": "madeBy", "direction": "out"})],
                            [("finish", {"answer": "Bea made it.", "handles": ["set:1"]})]])
    assert env.status == "answered" and "long values" not in env.answer.text and env.notices


def test_a_nested_record_is_never_named_to_a_person(tmp_path, monkeypatch):
    record = json.dumps([{"source": "a/b.html", "quote": "Stir slowly."}] * 2_000)
    monkeypatch.setattr(TT, "PROPS", {"R1": {**SHORT, "name": "Harvest Stew", "notes": record}, "R2": SHORT, "K1": {"name": "Bea"}})
    env, _ = ask(tmp_path, [LOOK, finish("year", 1990)])
    assert "only" not in env.answer.text and [p.property for n in env.notices for p in n.parts] == ["notes"]
    env, _ = ask(tmp_path, [LOOK[:1], [("not_expressible", {"part": "the taste", "needs": "a tongue"})]])
    assert env.reason == 'the taste: needs a tongue\n\nSome long background records of "Harvest Stew" were read only in part.'


@pytest.mark.parametrize("prop, stated, whole", [("notes", "Stir slowly. Stir slowly…", NOTES), ("authors", AUTHORS[:2], AUTHORS)])
def test_a_long_value_is_given_whole(tmp_path, prop, stated, whole):
    env, _ = ask(tmp_path, [LOOK, finish(prop, stated)])
    assert env.status == "answered" and env.answer.values[0].value == whole


def test_a_long_value_stated_wrongly_is_refused(tmp_path):
    env, results = ask(tmp_path, [LOOK, finish("notes", "Boil quickly."), finish("notes", "Stir slowly.")])
    refused = next(r for r in results if r.get("rule") == "V4")
    assert len(json.dumps(refused)) < 1_000 and env.answer.values[0].value == NOTES


def test_a_long_value_that_cannot_be_read_again_is_not_given_in_part(tmp_path, monkeypatch):
    monkeypatch.setattr(T.Tools, "whole_value", lambda self, written, prop: 1 / 0)
    env, _ = ask(tmp_path, [LOOK, finish("notes", "Stir slowly.")])
    assert env.status == "answered" and env.answer.values == [] and env.notices


def test_an_ordinary_entity_brings_no_notice(tmp_path):
    env, results = ask(tmp_path, [[("describe", {"target": "R2"}), LOOK[1]], finish("year", 1990, "R2")])
    assert set(results[0]) == {"ok", "kind", "id", "rows", "properties", "edges"} and results[0]["properties"] == SHORT
    assert env.notices == [] and "only the start" not in env.answer.text


def test_an_ending_without_an_answer_says_it_too(tmp_path):
    env, _ = ask(tmp_path, [LOOK[:1], [("not_expressible", {"part": "the taste", "needs": "a tongue"})]])
    assert env.status == "not_expressible" and env.reason.startswith("the taste") and "long values: notes (" in env.reason
    assert env.reason.endswith('Some long background records of "Harvest Stew" were read only in part.')      # the authors, a list


def test_it_holds_when_graph_text_is_marked(tmp_path):
    env, _ = ask(tmp_path, [LOOK, finish("notes", "Stir slowly.")], wrap=True)
    assert env.answer.values[0].value == NOTES and [n.code for n in env.notices] == ["shortened"]


# -- the values an empty filter lists --------------------------------------------------- #

FILTER = [("expand", {"from": ["K1"], "relation": "madeBy", "direction": "in"})]


def nothing(prop, op="starts_with"):
    return [("filter", {"set": "set:1", "property": prop, "op": op, "value": "zzz"})]


def test_a_filter_that_finds_nothing_lists_long_values_from_their_start(tmp_path):
    _, results = ask(tmp_path, [FILTER, nothing("notes"), finish("year", 1987)])
    said = results[1]
    assert said["code"] == "empty" and T._size(said) <= T.ENTITY_CHARS and "saffron" not in json.dumps(said)
    shown = re.search(r"values this set has: (.*) \[the first ([\d,]+) of ([\d,]+) characters\] \(1\)", said["fix"])
    assert "Butter it. (1), " in said["fix"] and said["fix"].endswith("; the longest are shown only from their start, as marked")
    assert NOTES.startswith(shown[1].removeprefix("Butter it. (1), ")) and len(shown[1].removeprefix("Butter it. (1), ")) == int(shown[2].replace(",", ""))
    assert int(shown[2].replace(",", "")) > 15_000 and int(shown[3].replace(",", "")) == len(NOTES)


def test_a_list_up_to_the_limit_is_as_before(tmp_path, monkeypatch):
    monkeypatch.setattr(TT, "PROPS", {"R1": {**LONG, "notes": "x" * 19_000}, "R2": SHORT, "K1": {"name": "Bea"}})
    _, results = ask(tmp_path, [FILTER, nothing("notes"), finish("year", 1987)])
    assert results[1]["fix"] == "values this set has: Butter it. (1), " + "x" * 19_000 + " (1)"


def test_twenty_long_values_fit(monkeypatch, tmp_path):
    rnd = random.Random(7)
    many = {f"R{i}": {"name": f"N{i}", "notes": "".join(rnd.choice('ab "\\é') for _ in range(rnd.randint(1, 90_000)))} for i in range(1, 25)}
    monkeypatch.setattr(TT, "NODES", {i: ("Recipe", p["name"]) for i, p in many.items()} | {"K1": ("Cook", "Bea")})
    monkeypatch.setattr(TT, "PROPS", many | {"K1": {"name": "Bea"}})
    monkeypatch.setattr(TT, "EDGES", [(i, "madeBy", "K1") for i in many])
    _, results = ask(tmp_path, [FILTER, nothing("notes")] + [[("not_expressible", {"part": "a", "needs": "b"})]])
    assert T.ENTITY_CHARS * .9 < T._size(results[1]) <= T.ENTITY_CHARS and results[1]["fix"].count(" (1)") == 20


def test_the_notice_leaves_out_a_value_the_run_was_given_whole(tmp_path, monkeypatch):
    notes, more = "Stir slowly. " * 1_200, "Serve warm. " * 1_250            # each fits the limit, both together do not
    monkeypatch.setattr(TT, "PROPS", {"R1": {"name": "Harvest Stew", "year": 1987, "notes": notes, "authors": [more]}, "R2": SHORT, "K1": {"name": "Bea"}})
    parts = lambda env: [p.property for n in env.notices for p in n.parts]  # noqa: E731
    look = [("describe", {"target": "R1"})]
    env, results = ask(tmp_path, [FILTER, look, finish("year", 1987)])
    assert set(results[1]["shortened"]) == {"notes", "authors"} and parts(env) == ["authors", "notes"]
    env, _ = ask(tmp_path, [FILTER, look, nothing("notes"), finish("year", 1987)])
    assert parts(env) == ["authors"] and "long values" not in env.answer.text
    env, _ = ask(tmp_path, [FILTER, look, nothing("notes"), nothing("authors", "contains"), finish("year", 1987)])
    assert env.notices == [] and "only the start" not in env.answer.text


# -- many properties on Gremlin ------------------------------------------------------- #

class Server(GremlinBackend):
    """Answers the two queries from memory, and refuses what a real server refuses: more than 254 arguments in one step."""

    def __init__(self, nodes):
        super().__init__(None, id_props=("id",))
        self.nodes, self.asked = nodes, []

    def _submit(self, q, bindings=None):
        self.asked.append(q)
        if ".or(" in q:
            names = re.findall(r"__\.has\('(\w+)', v\)", q)
            hits = sorted(i for i, p in self.nodes.items() if any(p.get(k) == bindings["v"] for k in names))
            rows = [{"id": i, "name": self.nodes[i].get("name", "")} for i in hits][:int(re.search(r"limit\((\d+)\)$", q)[1])]
        else:
            names = re.findall(r"'(\w+)'", re.search(r"valueMap\((.*?)\)", q)[1])
            rows = [{"id": i, "v": {k: [self.nodes[i][k]] for k in names if k in self.nodes[i]}} for i in bindings.values() if i in self.nodes]
        assert len(names) <= 254, f"bad parameter count {len(names) + 1}"
        return rows


def test_a_kind_with_300_properties_is_read_whole():
    names = tuple(f"p{i:03}" for i in range(300))
    s = Server({"A": {k: f"{k} of A" for k in names}, "B": {names[299]: "last"}, "C": {}})
    assert s.property_values(["A", "B", "C"], names) == s.nodes and len(s.asked) == 2
    assert [r["id"] for r in s.find_by_value("Kind", names, "last")] == ["B"]


def test_a_value_in_two_parts_is_one_entry_and_the_limit_holds():
    names = tuple(f"p{i:03}" for i in range(300))
    s = Server({i: {names[0]: "x", names[299]: "x"} for i in ("C", "A", "B")} | {"0": {names[250]: "x"}})
    assert [r["id"] for r in s.find_by_value("Kind", names, "x")] == ["0", "A", "B", "C"]
    assert [r["id"] for r in s.find_by_value("Kind", names, "x", limit=2)] == ["0", "A"]


@pytest.mark.parametrize("n", [0, 1, WIDE])
def test_up_to_200_properties_are_one_query(n):
    s = Server({"A": {}})
    s.property_values(["A"], tuple(f"p{i}" for i in range(n)))
    assert len(s.asked) == 1
