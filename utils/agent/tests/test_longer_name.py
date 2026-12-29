"""A look-up of a shortened name shows both entries (grounding-and-routing.md, L12), through the tools and a whole run.

Era 2 Step 14. An invented graph, a scripted model, no model server and no database.
"""

from __future__ import annotations

import re

import pytest

from utils.agent import agent as AG
from utils.agent.catalog import catalog_for
from utils.agent.contracts import AgentRequest, Budget
from utils.agent.handles import HandleStore
from utils.agent.log import RunLog
from utils.agent.tests import test_tools as TT
from utils.agent.tests.scripted import ScriptedModel
from utils.agent.tools import Tools
from utils.specialists.resolve import ladder

CARD = {"name": "shop", "entities": [{"label": k, "key": "name", "properties": {"name": "str"}} for k in ("Food", "Store")],
        "relations": [{"label": "sells", "subj_label": "Store", "obj_label": "Food", "properties": {}}]}
ROWS = {"F1": ("Food", "Maple Syrup"), "F2": ("Food", "Maple Syrup-Grade A"), "F3": ("Food", "DC-9"), "F4": ("Food", "DC-9 Bar"),
        "ST1": ("Store", "Corner"), "ST2": ("Store", "Mill")}
Q = "Which stores sell Maple Syrup-Grade A?"
CAT = catalog_for(CARD)


@pytest.fixture(autouse=True)
def graph(monkeypatch):
    monkeypatch.setattr(TT, "NODES", ROWS)
    monkeypatch.setattr(TT, "PROPS", {i: {"name": n} for i, (_, n) in ROWS.items()})
    monkeypatch.setattr(TT, "EDGES", [("ST1", "sells", "F1"), ("ST2", "sells", "F2")])
    index = ladder.ExactIndex([ladder._Entry(i, k, n, n, "name", tuple(re.findall(r"[a-z0-9]+", n.lower())))
                               for i, (k, n) in ROWS.items()])
    monkeypatch.setattr(ladder, "exact_index", lambda dataset: index)


@pytest.fixture
def tools(tmp_path):
    handles = HandleStore(tmp_path / "h.sqlite", "r")
    yield lambda question=Q, **kw: Tools(CAT, TT.MemoryBackend(), handles, **{"for_loop": True, **kw}, question=question)
    handles.close()


def test_both_entries_are_shown_the_full_name_first(tools):
    out = tools().call("resolve_entity", {"text": "Maple Syrup"})
    assert out["ok"] and out["status"] == "candidates" and out["rule"] == "L12" and "handle" not in out
    assert [c["id"] for c in out["candidates"]] == ["F2", "F1"]
    assert not any(n in out["note"] for _, n in ROWS.values())       # no text of the graph among Ariadne's own words


def test_it_speaks_once_for_a_text(tools):
    t = tools()
    assert t.call("resolve_entity", {"text": "Maple Syrup"})["status"] == "candidates"
    again = t.call("resolve_entity", {"text": "maple syrup", "label": "Food"})
    assert again["status"] == "found" and again["ids"] == ["F1"]
    short = tools("Who sells a DC-9 Bar and Maple Syrup-Grade A?")       # short words count as part of the text
    assert short.call("resolve_entity", {"text": "DC-9"})["status"] == "candidates"
    assert short.call("resolve_entity", {"text": "Maple Syrup"})["status"] == "candidates"


@pytest.mark.parametrize("question, text", [("", "Maple Syrup"), ("Is Maple Syrup-Grade A better than Maple Syrup?", "Maple Syrup"),
                                            (Q, "Maple Syrup-Grade A"), (Q, "F1")])
def test_the_look_up_is_as_before_when_the_rule_is_silent(tools, question, text):
    t = tools(question)
    assert t.call("resolve_entity", {"text": text})["status"] == "found"


def run(tmp_path, steps, question=Q, **kw):
    path = str(tmp_path / "runs.sqlite")
    env = AG.ask(AgentRequest(question=question, graph="shop", budget=Budget(steps=8, seconds=60)), ScriptedModel(steps),
                 {"shop": CAT}, {"shop": None}, path, run_id=None, **kw)
    with RunLog(path) as log:
        return env, [e.payload["content"] for e in log.events(env.run_id) if e.type == "tool_result"]


def test_a_whole_run_hands_the_question_to_the_look_up(tmp_path, monkeypatch):
    monkeypatch.setattr(AG, "backend_for", lambda catalog, client: TT.MemoryBackend())
    env, results = run(tmp_path, [[("resolve_entity", {"text": "Maple Syrup"})],
                                  [("expand", {"from": ["F2"], "relation": "sells", "direction": "in"})],
                                  [("finish", {"answer": "This store.", "handles": ["set:1"]})]])
    assert results[0]["rule"] == "L12"
    assert env.status == "answered" and env.answer.sets[0].ids == ["ST2"] and not env.interpretations


def test_the_shorter_entry_stays_reachable_by_its_id(tmp_path, monkeypatch):
    monkeypatch.setattr(AG, "backend_for", lambda catalog, client: TT.MemoryBackend())
    env, _ = run(tmp_path, [[("resolve_entity", {"text": "Maple Syrup"})],
                            [("expand", {"from": ["F1"], "relation": "sells", "direction": "in"})],
                            [("finish", {"answer": "This store.", "handles": ["set:1"]})]])
    assert env.status == "answered" and env.answer.sets[0].ids == ["ST1"]


def test_a_run_over_several_graphs_hands_the_question_on_too(tmp_path):
    _, graphs, close = AG.open_graphs_session({"a": CAT, "b": CAT}, {"a": TT.MemoryBackend(), "b": TT.MemoryBackend()},
                                              str(tmp_path / "g.sqlite"), "r", keys_between=lambda a, b: [], question=Q)
    try:
        assert {t.question for t in graphs.tools.values()} == {Q}
    finally:
        close()


STEPS = [[("resolve_entity", {"text": "Maple Syrup"})], [("expand", {"from": ["F2"], "relation": "sells", "direction": "in"})],
         [("finish", {"answer": "This store.", "handles": ["set:1"]})]]


def test_a_run_carried_on_from_its_log_still_has_its_question(tmp_path, monkeypatch):
    """``Ariadne.resume`` drives a logged run through ``ask`` with the request the log holds."""
    monkeypatch.setattr(AG, "backend_for", lambda catalog, client: TT.MemoryBackend())
    path = str(tmp_path / "runs.sqlite")
    with RunLog(path) as log:
        rid = log.create_run(AgentRequest(question=Q, graph="shop", budget=Budget(steps=8, seconds=60)))
        request = log.request(rid)
    env = AG.ask(request, ScriptedModel(STEPS), {"shop": CAT}, {"shop": None}, path, run_id=rid)
    with RunLog(path) as log:
        first = next(e.payload["content"] for e in log.events(rid) if e.type == "tool_result")
    assert first["rule"] == "L12" and env.answer.sets[0].ids == ["ST2"]


def test_the_ids_it_shows_may_be_used_when_graph_text_is_marked(tmp_path, monkeypatch):
    """With the protection of U1-U7 on, U7 refuses ids met only inside a text; these are the entries' own."""
    monkeypatch.setattr(AG, "backend_for", lambda catalog, client: TT.MemoryBackend())
    env, results = run(tmp_path, STEPS, wrap=True)
    assert results[0]["rule"] == "L12" and all(r["ok"] for r in results)
    assert env.status == "answered" and env.answer.sets[0].ids == ["ST2"]
