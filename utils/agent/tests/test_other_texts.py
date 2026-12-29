"""Words that stand in an entry's text and not in its name (agent-loop.md, T8; grounding-and-routing.md, L13).

An invented village fair. No model server and no database.
"""

from __future__ import annotations

import json

import pytest

from utils.agent import tools as T
from utils.agent.catalog import catalog_for
from utils.agent.handles import HandleStore
from utils.agent.untrusted import render_result
from utils.specialists.resolve import ladder
from utils.specialists.schema import namesearch as ns

NODES = [
    ("E1", "Event", "Harvest Fair", {"season": "autumn", "record": [{"source": "a/b/c.html", "quote": "Recipes have to be handed in to Ada Brindle by the first frost."}]}),
    ("E2", "Event", "Spring Dance", {"description": "Dancing on the green.", "record": [{"source": "a/b/d.html", "quote": "A bus leaves from Osterby at noon."}]}),
    ("P1", "Person", "Ada Brindle", {"role": "collects the parking fees", "since": "2020-01-01"}),
    ("P2", "Person", "Osric Tamm", {"role": "baker", "record": {"path": "parking/fees/2020"}}),
    ("P3", "Person", "Parking Warden", {}),
]
CARD = {"name": "fair", "entities": [
    {"label": "Event", "key": "name", "properties": {"name": "str", "season": "str", "description": "str", "record": "str"}},
    {"label": "Person", "key": "name", "properties": {"name": "str", "role": "str", "since": "str", "record": "str"}}],
    "relations": [{"label": "helpsAt", "subj_label": "Person", "obj_label": "Event", "properties": {}}]}


def _forget():
    for f in (ns.index_for, ns.text_index_for, ns.descriptions_for, ladder.exact_index):
        f.cache_clear()


@pytest.fixture
def tools(tmp_path, monkeypatch):
    path = tmp_path / "data" / "graphs" / "fair" / "canonical" / "nodes.jsonl"
    path.parent.mkdir(parents=True)
    path.write_text("".join(json.dumps({"id": i, "label": k, "name": n, "properties": p}) + "\n" for i, k, n, p in NODES))
    monkeypatch.setattr(ns, "REPO", tmp_path)
    monkeypatch.setattr(ladder, "REPO", tmp_path, raising=False)
    _forget()
    yield T.Tools(catalog_for(CARD), None, HandleStore(tmp_path / "h.sqlite", "r"), for_loop=True)
    _forget()


def ids(rows):
    return [r["id"] for r in rows]


def test_a_look_up_also_finds_a_sentence_in_a_nested_record(tools):
    out = tools.call("resolve_entity", {"text": "recipes handed in"})
    assert out["code"] == "empty" and out["reason"] == "no_entity_match"                     # the result itself stays
    hit, = out["in_texts"]
    assert hit == {"id": "E1", "label": "Event", "name": "Harvest Fair",
                   "found_in": {"property": "record", "text": "Recipes have to be handed in to Ada Brindle by the first frost."}}
    assert out["in_texts_note"] == T.IN_TEXTS_NOTE


def test_a_field_of_any_name_is_read_and_the_ranked_names_stay_first(tools):
    out = tools.call("resolve_entity", {"text": "parking fees"})
    assert out["status"] == "candidates" and ids(out["candidates"]) == ["P3"]
    assert ids(out["in_texts"]) == ["P1"] and list(out)[-2:] == ["in_texts", "in_texts_note"]     # a path is no sentence: not P2


def test_an_exact_name_says_nothing_of_texts(tools):
    out = tools.call("resolve_entity", {"text": "Ada Brindle"})
    assert out["status"] == "found" and "in_texts" not in out


def test_a_kind_narrows_the_texts_too(tools):
    assert "in_texts" not in tools.call("resolve_entity", {"text": "recipes handed in", "label": "Person"})


def test_one_shared_word_is_no_evidence(tools):
    assert "in_texts" not in tools.call("resolve_entity", {"text": "frost insurance"})
    assert ids(tools.call("resolve_entity", {"text": "frost"})["in_texts"]) == ["E1"]


def test_a_schema_search_that_finds_nothing_says_what_it_searched_and_names_entries(tools):
    out = tools.call("find_schema", {"text": "parking fees"})
    assert out["code"] == "not_in_card" and "not the entries" in out["detail"]
    assert ids(out["entries"]) == ["P3", "P1"] and "found_in" not in out["entries"][0] and out["entries"][1]["found_in"]["property"] == "role"
    assert "Event" in out["fix"] and out["fix"].endswith(T.ENTRIES_HINT)
    none = tools.call("find_schema", {"text": "zeppelin"})
    assert "entries" not in none and none["fix"].endswith(T.NO_ENTRIES_HINT) and "not the entries" in none["detail"]


def test_a_schema_search_that_finds_something_is_as_before(tools):
    assert set(tools.call("find_schema", {"text": "helps at"})) == {"ok", "matches", "method"}


def test_the_graphs_sentences_stay_inside_the_block(tools):
    said = render_result(tools.call("find_schema", {"text": "recipes handed in"}), "find_schema")
    assert "first frost" not in said.split("<untrusted")[0] and "first frost" in said


def test_a_long_text_is_shown_around_the_searched_words():
    said = ns._around("x " * 1_000 + "the parking fees are due " + "y " * 1_000, {"parking", "fees"})
    assert "parking fees" in said and len(said) <= ns.SHOWN_TEXT + 2 and said[0] == said[-1] == "…"


def test_a_graph_without_a_file_has_no_texts(tools):
    assert ns.search_texts("no-such-graph", "parking fees") == []
