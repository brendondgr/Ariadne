"""Shared names: decide, or show every one (docs/era-2-expansion/agent-loop.md: A1-A11).

Era 2 Step 12, Phase B. An invented graph of herbs, dishes and regions behind the real tools, a
scripted model, a real run log and handle store. No model server and no database.
"""

from __future__ import annotations

import dataclasses
import inspect
import json
import multiprocessing as mp
import os
import re

import pytest

from utils.agent import clarify as C
from utils.agent import loop as L
from utils.agent import readings as R
from utils.agent import switch as S
from utils.agent.agent import open_session
from utils.agent.catalog import catalog_for
from utils.agent.contracts import AgentRequest, Budget
from utils.agent.handles import HandleStore
from utils.agent.log import RunLog
from utils.agent.readings import MAX_LISTS, clarify_on
from utils.agent.tests import test_tools as TT
from utils.agent.tests.scripted import ScriptedModel
from utils.agent.validator import Verdict
from utils.llm.client import RawCompletion
from utils.llm.toolcalls import finalize
from utils.specialists.resolve import ladder

CARD = {"name": "kitchen",
        "entities": [{"label": k, "key": "name", "properties": {"name": "str", "description": "str", "price": "int"}}
                     for k in ("Herb", "Tool", "Dish", "Region")],
        "relations": [{"label": "seasons", "subj_label": "Herb", "obj_label": "Dish", "properties": {}},
                      {"label": "makes", "subj_label": "Tool", "obj_label": "Dish", "properties": {}},
                      {"label": "growsIn", "subj_label": "Herb", "obj_label": "Region", "properties": {}}]}
_ROWS = {
    "HB1": ("Herb", "Garden Mint", "Sold fresh by market growers. It keeps for days."),
    "HB2": ("Herb", "Garden Mint", "Dried and [imported](https://example.org/x) in tins. It keeps for years."),
    "HB3": ("Herb", "Silver Sage", "A grey leaf."), "TL1": ("Tool", "Silver Sage", "A brand of pan."),
    "HB4": ("Herb", "Twin Thyme", ""), "HB5": ("Herb", "Twin Thyme", ""),
    "HB6": ("Herb", "Lone Dill", ""), "HB7": ("Herb", "Lone Dill", ""),
    **{f"HC{i}": ("Herb", "Many Basil", "") for i in range(1, 6)},
    "DS1": ("Dish", "Lamb Roast", ""), "DS2": ("Dish", "Green Tea", ""), "DS3": ("Dish", "Fruit Salad", ""),
    "DS4": ("Dish", "Egg Pie", ""),
    "HB8": ("Herb", "Pepperleaf", "A climbing plant."), "TL2": ("Tool", "PEPPERLEAF", "A brand of grinder."),
    "HB9": ("Herb", "Bayleaf", ""), "HB0": ("Herb", "BAYLEAF", ""),
    "RG1": ("Region", "North Valley", ""), "RG2": ("Region", "South Coast", ""), "RG3": ("Region", "High Plain", ""),
}
_EDGES = [("HB1", "seasons", "DS1"), ("HB2", "seasons", "DS2"), ("HB2", "seasons", "DS3"),
          ("HB1", "growsIn", "RG1"), ("HB2", "growsIn", "RG2"), ("HB1", "growsIn", "RG3"), ("HB2", "growsIn", "RG3"),
          ("HB3", "seasons", "DS1"), ("TL1", "makes", "DS4"), ("HB3", "seasons", "DS4"),
          ("HB4", "seasons", "DS1"), ("HB5", "seasons", "DS1"), ("HB6", "seasons", "DS1"),
          *[(f"HC{i}", "seasons", f"DS{min(i, 4)}") for i in range(1, 6)], ("HC5", "seasons", "DS1"),
          ("HC4", "seasons", "DS1"), ("HC4", "seasons", "DS2"),
          ("HB8", "seasons", "DS1"), ("HB8", "growsIn", "RG1"), ("TL2", "makes", "DS1"), ("HB9", "seasons", "DS1"), ("HB0", "seasons", "DS2")]
CAT = catalog_for(CARD)


def kitchen(monkeypatch):
    """Puts the invented graph behind the in-memory store and the name index (also for other tests)."""
    monkeypatch.delenv("ARIADNE_AGENT_CLARIFY", raising=False)      # on by default (D-044)
    monkeypatch.setattr(TT, "NODES", {i: (k, n) for i, (k, n, _) in _ROWS.items()})
    monkeypatch.setattr(TT, "PROPS", {i: {"name": n, "price": int(i[-1]), **({"description": d} if d else {})}
                                      for i, (_, n, d) in _ROWS.items()})
    monkeypatch.setattr(TT, "EDGES", _EDGES)
    index = ladder.ExactIndex([ladder._Entry(i, k, n, n, "name", tuple(re.findall(r"[a-z0-9]+", n.lower())))
                               for i, (k, n, _) in _ROWS.items()])
    monkeypatch.setattr(ladder, "exact_index", lambda dataset: index)


@pytest.fixture(autouse=True)
def graph(monkeypatch):
    kitchen(monkeypatch)


class Model(ScriptedModel):
    """The scripted turns, and a script for the judge's replies. Counts each kind of call."""

    def __init__(self, steps, judge=()):
        super().__init__(steps)
        self.judge, self.judged, self.shown = list(judge), [], []

    def __call__(self, messages, tools):
        names = [t["function"]["name"] for t in tools]
        self.shown.append((messages, names))
        if names != ["choose_reading"]:
            return super().__call__(messages, tools)
        reply = self.judge[len(self.judged) % len(self.judge)] if self.judge else (C_T, "", "")
        self.judged.append(messages[1]["content"])
        reading, quote, reason = reply
        raw = RawCompletion(finish_reason="tool_calls", tool_calls=[{"id": "j", "name": "choose_reading", "arguments":
                            json.dumps({"reading": reading, "quote": quote, "reason": reason})}])
        raw.usage = {"prompt_tokens": 9, "completion_tokens": 9}
        return finalize(raw, "scripted", {"choose_reading"})


C_T = "cannot_tell"


def look(name, **kw):
    return [("resolve_entity", {"text": name, **kw})]


def dishes(*ids, rel="seasons"):
    return [("expand", {"from": list(ids), "relation": rel, "direction": "out"})]


def finish(*handles, answer="Here they are.", **kw):
    return [("finish", {"answer": answer, "handles": list(handles), **kw})]


MINT = [look("Garden Mint"), dishes("HB1", "HB2"), finish("set:1")]
Q = "Which dishes does Garden Mint season?"


@pytest.fixture
def go(tmp_path):
    path = str(tmp_path / "runs.sqlite")

    def run(question, steps, judge=(), interactive=False, rid=None, p=path):
        model = Model(steps, judge)
        with RunLog(p, commit="c") as log:
            rid = rid or L.start(log, AgentRequest(question=question, graph="kitchen", interactive=interactive,
                                                   budget=Budget(steps=8, seconds=60)))
            handles = HandleStore(p, rid)
            try:
                session, _ = open_session(CAT, TT.MemoryBackend(), handles, interactive=interactive, judge=model,
                                          max_lists=run.lists, model_decides=run.model_decides)
                env = L.drive(log, rid, model, session)
            finally:
                handles.close()
            rows = [e.payload for e in log.events(rid) if e.type == "clarification"]
        return env, rows, model
    run.path, run.lists, run.model_decides = path, MAX_LISTS, True        # A5 is off by default; most tests script it
    return run


@pytest.fixture
def one_list(go):
    """The limit lowered to one, so that two readings are already too many to show together (A7)."""
    go.lists = 1


asks = pytest.mark.usefixtures("one_list")


def ids(env):
    return [s.ids for s in env.answer.sets]


# -- A1, A2 -------------------------------------------------------------------- #


def test_a_name_found_beside_its_twin_is_shared(go):
    """The model gave a kind, so the look-up found one entity: the kinds differ, and the question named none."""
    steps = [look("Silver Sage", label="Herb"), [("expand", {"from": "set:1", "relation": "seasons"})], finish("set:2")]
    env, rows, _ = go("What goes with Silver Sage?", steps)
    # the tool cannot season anything, so only one reading finds something
    assert env.status == "answered" and env.interpretations[0].by == "only_result"
    assert env.interpretations[0].chosen.id == "HB3" and env.interpretations[0].others[0].id == "TL1"
    assert env.interpretations[0].others[0].kind == "Tool" and env.interpretations[0].others[0].total == 0


@pytest.mark.parametrize("value, on", [(None, True), ("", True), ("on", True), ("1", True), ("TRUE", True),
                                       ("off", False), ("0", False), ("no", False), ("False", False)])
def test_the_rules_are_on_unless_switched_off(go, monkeypatch, value, on):
    if value is not None:
        monkeypatch.setenv("ARIADNE_AGENT_CLARIFY", value)
    env, rows, _ = go(Q, MINT)
    assert clarify_on() is on and bool(rows) is on
    assert ids(env) == ([["DS1"], ["DS2", "DS3"]] if on else [["DS1", "DS2", "DS3"]])


def test_no_shared_name_changes_nothing(go, monkeypatch):
    steps = [look("Lamb Roast"), [("expand", {"from": "set:1", "relation": "seasons", "direction": "in"})], finish("set:2")]
    env, rows, model = go("Which herbs season Lamb Roast?", steps)
    monkeypatch.setenv("ARIADNE_AGENT_CLARIFY", "off")
    off, _, model_off = go("Which herbs season Lamb Roast?", steps, p=go.path + ".off")
    assert rows == [] and env.interpretations == []
    assert {**env.comparable(), "run_id": ""} == {**off.comparable(), "run_id": ""}
    assert model.shown == model_off.shown                              # same prompt, same tools


def test_an_unused_shared_name_is_not_relevant(go):
    steps = [look("Garden Mint"), look("Lamb Roast"), [("expand", {"from": "set:1", "relation": "seasons", "direction": "in"})],
             finish("set:2")]
    env, rows, _ = go("Which herbs season Lamb Roast?", steps, interactive=True)
    assert env.status == "answered" and env.interpretations == []
    assert [r["outcome"] for r in rows] == ["not_relevant"] and "does not rest" in rows[0]["why"]


def test_a_value_several_entities_have_is_not_a_shared_name(go, monkeypatch):
    """The look-up also refuses a property value that several entities hold. Their names differ."""
    monkeypatch.setitem(TT.PROPS, "HB2", {**TT.PROPS["HB2"], "description": "Dried"})
    monkeypatch.setitem(TT.PROPS, "HB3", {**TT.PROPS["HB3"], "description": "Dried"})
    env, rows, _ = go("Which dish do the Dried ones season?",
                      [look("Dried", label="Herb"), dishes("HB2", "HB3"), finish("set:1")], interactive=True)
    with RunLog(go.path, commit="c") as log:
        refused = next(e.payload["content"] for e in log.events(env.run_id) if e.type == "tool_result")
    assert refused["code"] == "ambiguous_anchor" and "property value" in refused["detail"]
    assert env.status == "answered" and rows == [] and ids(env) == [["DS1", "DS2", "DS3", "DS4"]]


@asks
def test_a_silent_pick_of_one_twin_is_caught(go):
    """No look-up reported the name: the model went straight to one of its entities."""
    env, _, _ = go(Q, [dishes("HB1"), finish("set:1")], interactive=True)
    assert env.status == "needs_clarification" and len(env.clarification.questions[0].options) == 2
    env, _, _ = go("Which dish does the fresh one season?", [dishes("HB1"), finish("set:1")], p=go.path + "2")
    assert env.status == "answered" and env.interpretations == []                # the question wrote no shared name
    env, _, _ = go("Which dish do Garden Mint, sage and other leaves season?", [dishes("HB1") + dishes("HB3"),
                   finish("set:1", "set:2")], interactive=True, p=go.path + "3")
    assert env.status == "answered" and env.interpretations == []                # several starts: a description


def test_a_silent_pick_after_trying_both_is_caught(go):
    env, _, _ = go(Q, [dishes("HB1") + dishes("HB2"), finish("set:1")])
    assert lists(env) == {"HB1": [["DS1"]], "HB2": [["DS2", "DS3"]]}


SEASONS = [[("expand", {"from": "set:1", "relation": "seasons", "direction": "out"})], finish("set:2")]
PEPPER = [look("Pepperleaf"), *SEASONS]


def test_a_twin_in_other_capitals_is_shared(go):
    """The look-up takes the one-word name with the capitals as written, and says nothing of the other."""
    for n, (name, entry) in enumerate([("Bayleaf", "HB9"), ("BAYLEAF", "HB0")]):        # capitals alone decide nothing
        env, _, _ = go(f"What does {name} season?", [look(name), *SEASONS], p=f"{go.path}{n}")
        with RunLog(f"{go.path}{n}", commit="c") as log:
            found = next(e.payload["content"] for e in log.events(env.run_id) if e.type == "tool_result")
        assert found["status"] == "found" and found["ids"] == [entry] and "also" not in found
        assert lists(env) == {"HB0": [["DS2"]], "HB9": [["DS1"]]}


@pytest.mark.parametrize("question, by", [("What does the herb Pepperleaf season?", "kind"),
                                          ("What does Pepperleaf (HB8) season?", "identifier")])
def test_a_kind_or_an_identifier_decides_between_capitals(go, question, by):
    env, _, _ = go(question, PEPPER)
    assert ids(env) == [["DS1"]] and [(i.by, i.chosen.id) for i in env.interpretations] == [(by, "HB8")]


def test_an_entity_found_by_its_identifier_has_no_twin(go):
    env, rows, _ = go("What does HB8 season?", [look("HB8"), *SEASONS])
    assert ids(env) == [["DS1"]] and rows == [] and env.interpretations == []


# -- A3 ------------------------------------------------------------------------ #


@asks
@pytest.mark.parametrize("steps", [
    MINT,
    [look("Garden Mint"), dishes("HB1") + dishes("HB2"), finish("set:1", "set:2")],         # each apart
    [look("Garden Mint"), dishes("HB2"), finish("set:1")],                                  # the model guessed one
])
def test_each_reading_is_run_alone(go, steps):
    env, rows, _ = go(Q, steps)
    assert env.status == "insufficient"
    assert {a.id: a.set.ids for a in env.alternatives} == {"HB1": ["DS1"], "HB2": ["DS2", "DS3"]}
    assert all(a.set.complete and a.set.total == len(a.set.ids) for a in env.alternatives)


def test_same_results_need_no_choice(go):
    env, rows, _ = go("Which dishes does Twin Thyme season?",
                      [look("Twin Thyme"), dishes("HB4", "HB5"), finish("set:1")], interactive=True)
    assert env.status == "answered" and ids(env) == [["DS1"]] and rows[0]["outcome"] == "not_relevant"


@asks
def test_a_filter_and_a_set_operation_are_repeated(go):
    steps = [look("Garden Mint"), dishes("HB1", "HB2"),
             [("filter", {"set": "set:1", "property": "price", "op": "<=", "value": 2})],
             look("Lamb Roast"), [("set_op", {"op": "union", "a": "set:2", "b": "set:3"})], finish("set:4")]
    env, _, _ = go(Q, steps)
    got = {a.id: a.set.ids for a in env.alternatives}
    assert got == {"HB1": ["DS1"], "HB2": ["DS1", "DS2"]}, env


def test_a_step_that_cannot_be_repeated_leaves_the_answer(go, monkeypatch):
    real = HandleStore.get

    def get(self, h):
        r = real(self, h)
        return r if r.origin.get("tool") != "expand" else type(r)(r.handle, r.kind, r.ids, r.total, r.complete, r.query, {"tool": "x"})

    monkeypatch.setattr(HandleStore, "get", get)
    env, rows, _ = go(Q, MINT, interactive=True)
    assert env.status == "answered" and ids(env) == [["DS1", "DS2", "DS3"]] and "not covered" in rows[0]["why"]


def test_a_store_that_fails_during_the_review_leaves_the_answer(go, monkeypatch):
    def gone(self, seeds):
        raise ConnectionError("the store went away")

    monkeypatch.setattr(TT.MemoryBackend, "anchor_facets", gone)
    env, rows, _ = go("Which dishes does Garden Mint from the South Coast season?", MINT)
    assert env.status == "answered" and ids(env) == [["DS1", "DS2", "DS3"]] and env.interpretations == []
    with RunLog(go.path, commit="c") as log:
        errors = [e.payload for e in log.events(env.run_id) if e.type == "error"]
    assert errors[0]["where"] == "readings" and "went away" in errors[0]["detail"]


NOTHING = [("finish", {"answer": "It seasons nothing.", "handles": []})]


@asks
def test_the_twin_that_was_not_tried_is_found(go, monkeypatch):
    steps = [look("Lone Dill"), dishes("HB7"), NOTHING]
    env, _, _ = go("Which dishes does Lone Dill season?", steps, interactive=True)
    i = env.interpretations[0]
    assert env.status == "answered" and (i.chosen.id, i.by) == ("HB6", "only_result") and ids(env) == [["DS1"]]
    basil = [look("Many Basil"), [("expand", {"from": ["HC1"], "relation": "growsIn", "direction": "out"})], NOTHING]
    env, _, _ = go("Which regions does Many Basil grow in?", basil, interactive=True, p=go.path + "2")
    assert env.status == "insufficient" and env.interpretations == []                    # no twin grows anywhere
    monkeypatch.setattr(TT, "EDGES", [*_EDGES, ("HC2", "growsIn", "RG1"), ("HC3", "growsIn", "RG2")])
    env, _, _ = go("Which regions does Many Basil grow in?", basil, interactive=True, p=go.path + "3")
    assert env.status == "needs_clarification"                                           # two of the untried do
    assert [o.id for o in env.clarification.questions[0].options] == ["HC2", "HC3"]


def test_a_check_that_ends_the_run_keeps_its_own_words(go, monkeypatch):
    """V10 and V11 end a run with a sentence of their own: no other entry's list takes its place."""
    said = "Nothing was found the way you asked."
    monkeypatch.setattr(L, "_verdict", lambda *a, **k: Verdict(True, "V11", said, status="insufficient", reason=said, said=said))
    env, rows, _ = go("Which dishes does Lone Dill season?", [look("Lone Dill"), dishes("HB7"), NOTHING])
    assert env.status == "insufficient" and env.reason.startswith(said) and env.interpretations == [] and rows == []


# -- A4 ------------------------------------------------------------------------ #


def chose(env, rid, by, sets):
    i = env.interpretations[0]
    assert env.status == "answered" and (i.chosen.id, i.by) == (rid, by) and ids(env) == sets, env
    return i


def test_a_written_identifier_decides(go):
    env, _, m = go("Which dishes does Garden Mint (HB2) season?", MINT)
    assert "HB2" in chose(env, "HB2", "identifier", [["DS2", "DS3"]]).reason and not m.judged


def test_a_kind_beside_the_name_decides(go):
    steps = [look("Silver Sage"), dishes("HB3") + dishes("TL1", rel="makes"), finish("set:1", "set:2")]
    env, _, _ = go("Which dish does the tool Silver Sage make?", steps)
    # each step is repeated from each reading: only the tool makes anything here
    assert "tool" in chose(env, "TL1", "kind", [["DS4"]]).reason


@asks
def test_shared_names_of_two_kinds_are_asked_about(go):
    """Two entities of one name and different kinds, where both readings find something."""
    steps = [look("Silver Sage"), dishes("HB3") + dishes("TL1", rel="makes"), finish("set:1", "set:2")]
    env, _, _ = go("What is Silver Sage good for?", steps, interactive=True)
    opts = env.clarification.questions[0].options
    assert env.status == "needs_clarification" and {(o.id, o.kind) for o in opts} == {("HB3", "Herb"), ("TL1", "Tool")}


def test_only_one_reading_finds_anything(go):
    env, _, m = go("Which dishes does Lone Dill season?", [look("Lone Dill"), dishes("HB6", "HB7"), finish("set:1")],
                   interactive=True)
    assert chose(env, "HB6", "only_result", [["DS1"]]).reason == "the other finds nothing" and not m.judged


def test_a_linked_entity_decides(go):
    env, _, m = go("Which dishes does Garden Mint from the South Coast season?", MINT, interactive=True)
    assert "South Coast" in chose(env, "HB2", "link", [["DS2", "DS3"]]).reason and not m.judged


@asks
def test_a_link_to_both_decides_nothing(go):
    env, _, m = go("Which dishes does Garden Mint from the High Plain season?", MINT)
    assert env.status == "insufficient" and len(m.judged) == 2
    env, _, _ = go("Which dishes does Garden Mint, North Valley or South Coast, season?", MINT, p=go.path + "2")
    assert env.status == "insufficient"


# -- A5 ------------------------------------------------------------------------ #

IMPORTED = "Which dishes does imported Garden Mint season?"


@asks
def test_the_model_is_not_asked_without_extra_words(go):
    env, rows, m = go(Q, MINT, judge=[("HB1", "Garden Mint", "x")])
    assert env.status == "insufficient" and m.judged == [] and rows[0]["extra"] == []


def test_two_agreeing_replies_with_quotations_decide(go):
    env, rows, m = go(IMPORTED, MINT, judge=[("HB2", "imported Garden Mint", "it is imported")], interactive=True)
    assert chose(env, "HB2", "model", [["DS2", "DS3"]]).reason == 'your question says "imported Garden Mint"'
    assert len(m.judged) == 2 and m.judged[0].index("HB1:") < m.judged[0].index("HB2:")
    assert m.judged[1].index("HB2:") < m.judged[1].index("HB1:")
    assert [r["counts"] for r in rows[0]["replies"]] == [True, True] and rows[0]["extra"] == ["imported"]


@asks
@pytest.mark.parametrize("judge, likelier", [
    ([("HB2", "imported", "a"), ("HB1", "imported", "b")], None),          # the order changed the choice
    ([("HB2", "imported", "a"), (C_T, "", "")], "HB2"),                    # one could not tell
    ([("HB2", "shipped from abroad", "a")], "HB2"),                        # not the question's words
    ([("HB2", "Garden Mint", "a")], "HB2"),                                # only the name itself
    ([("HB2", "", "a")], "HB2"),
    ([("HB9", "imported", "a")], None),
    ([(C_T, "", "")], None),
])
def test_a_reply_that_does_not_count(go, judge, likelier):
    env, _, _ = go(IMPORTED, MINT, judge=judge)
    assert env.status == "insufficient" and env.interpretations == []
    assert [a.id for a in env.alternatives if a.likelier] == ([likelier] if likelier else [])


@asks
def test_the_likelier_reading_is_marked_not_given(go):
    env, rows, _ = go(IMPORTED, MINT, judge=[("HB2", "imported", "a"), (C_T, "", "")])
    assert env.answer is None and [a.likelier for a in env.alternatives] == [False, True]
    assert rows[0]["outcome"] == "unanswered" and rows[0]["likelier"] == "HB2"


# -- A6, A11 ------------------------------------------------------------------- #


def lists(env):
    """{entry: the ids of its sets}, as the envelope maps them."""
    by = {s.handle: s.ids for s in env.answer.sets}
    return {r.id: [by[h] for h in r.handles] for i in env.interpretations for r in i.others}


@pytest.mark.parametrize("interactive", [True, False])
def test_every_list_is_shown_and_nobody_is_asked(go, interactive):
    env, rows, m = go(Q, MINT, interactive=interactive)
    i = env.interpretations[0]
    assert env.status == "answered" and (i.by, i.chosen, i.reason) == ("every", None, "your question does not say which")
    assert ids(env) == [["DS1"], ["DS2", "DS3"]] and lists(env) == {"HB1": [["DS1"]], "HB2": [["DS2", "DS3"]]}
    assert env.answer.text == (
        '"Garden Mint" is the name of 2 entries. Your question doesn\'t say which, so here are both.\n\n'
        "Garden Mint (HB1): 1 result (dish).\nSold fresh by market growers.\n\nDish (1):\n- DS1 Lamb Roast\n\n"
        "Garden Mint (HB2): 2 results (dish).\nDried and imported in tins.\n\nDish (2):\n- DS2 Green Tea\n- DS3 Fruit Salad")
    assert m.calls == 3 and [(r["outcome"], r["by"], r["chosen"]) for r in rows] == [("decided", "every", None)]


def test_descriptive_words_decide_nothing_by_default(go):
    go.model_decides = False
    env, rows, m = go(IMPORTED, MINT, judge=[("HB2", "imported Garden Mint", "it is imported")])
    assert set(lists(env)) == {"HB1", "HB2"} and m.judged == [] and rows[0]["extra"] == ["imported"]
    env, _, m = go("Which dishes does Garden Mint from the South Coast season?", MINT, p=go.path + "2")
    chose(env, "HB2", "link", [["DS2", "DS3"]])                         # hard evidence still does
    assert inspect.signature(open_session).parameters["model_decides"].default is False and m.judged == []


def test_a_reply_that_favours_one_marks_nothing(go):
    env, rows, _ = go(IMPORTED, MINT, judge=[("HB2", "imported", "a"), (C_T, "", "")])
    assert set(lists(env)) == {"HB1", "HB2"} and "ikel" not in env.answer.text
    assert rows[0]["likelier"] == "HB2" and len(rows[0]["replies"]) == 2           # kept in the log only


BASIL = "Which dishes does Many Basil season?"


def test_an_entry_that_finds_nothing_is_named(go, monkeypatch):
    monkeypatch.setattr(TT, "EDGES", [*_EDGES, ("HC2", "growsIn", "RG1"), ("HC3", "growsIn", "RG2")])
    env, _, _ = go("Which regions does Many Basil grow in?",
                   [look("Many Basil"), dishes(*[f"HC{i}" for i in range(1, 6)], rel="growsIn"), finish("set:1")])
    assert lists(env) == {"HC1": [], "HC2": [["RG1"]], "HC3": [["RG2"]], "HC4": [], "HC5": []}
    assert "is the name of 5 entries" in env.answer.text and "here is what each one gives" in env.answer.text
    assert env.answer.text.endswith("Nothing was found for Many Basil (HC1), Many Basil (HC4), Many Basil (HC5).")
    assert [r.total for r in env.interpretations[0].others] == [0, 1, 1, 0, 0]


TWO = "Which dishes do Garden Mint and Silver Sage give?"


def test_two_shared_names_multiply(go):
    steps = [look("Garden Mint"), look("Silver Sage"), dishes("HB1", "HB2") + dishes("HB3") + dishes("TL1", rel="makes"),
             [("set_op", {"op": "union", "a": "set:1", "b": "set:2"}), ("set_op", {"op": "union", "a": "set:1", "b": "set:3"})],
             finish("set:4", "set:5")]
    env, rows, _ = go(TWO, steps, interactive=True)
    assert env.status == "answered" and len(env.interpretations) == 2 and len(rows) == 2
    assert env.answer.text.count("Garden Mint (HB1), Silver Sage (HB3):") == 1
    assert env.answer.text.count("Garden Mint (HB2), Silver Sage (TL1):") == 1 and "here is each combination" in env.answer.text
    go.lists = 3
    env, _, _ = go(TWO, steps, interactive=True, p=go.path + "2")
    assert env.status == "needs_clarification" and len(env.clarification.questions) == 2


def test_a_set_that_is_not_about_the_name_is_given_once(go):
    steps = [look("Garden Mint"), dishes("HB1", "HB2") + dishes("HB3"), finish("set:1", "set:2")]
    env, _, _ = go("Which dishes do Garden Mint and HB3 season?", steps)
    assert lists(env) == {"HB1": [["DS1"]], "HB2": [["DS2", "DS3"]]} and ids(env) == [["DS1"], ["DS2", "DS3"], ["DS1", "DS4"]]
    assert env.answer.text.count("Also part of the answer, whichever entry is meant: 2 results (dish).") == 1


def test_an_incomplete_list_makes_the_answer_partial(go, monkeypatch):
    real = R.fetch

    def cut(backend, spec, **kw):
        got = real(backend, spec, **kw)
        return dataclasses.replace(got, complete=False) if tuple(spec.seeds) == ("HB2",) else got
    monkeypatch.setattr(R, "fetch", cut)
    env, _, _ = go(Q, MINT)
    assert env.status == "partial" and [s.complete for s in env.answer.sets] == [True, False]
    assert "at least 2 results" in env.answer.text


def test_each_entry_has_its_own_value(go):
    """The model stated one entry's price; the other's is read from the store."""
    steps = [look("Garden Mint"), dishes("HB1", "HB2"),
             [("describe", {"target": "HB1"})],
             finish("set:1", values=[{"id": "HB1", "property": "price", "value": 1}])]
    env, _, _ = go(Q, steps)
    assert env.answer is not None and "price: 1\n" in env.answer.text and "price: 2\n" in env.answer.text
    assert [(v.id, v.value) for v in env.answer.values] == [("HB1", 1), ("HB2", 2)]


def test_lists_that_do_not_match_their_entries_are_not_given(go, monkeypatch):
    real = HandleStore.put

    def put(self, kind, ids, **kw):
        return real(self, kind, list(ids)[:1] if kw.get("query") == "the chosen reading" else ids, **kw)
    monkeypatch.setattr(HandleStore, "put", put)
    env, rows, _ = go(Q, MINT)
    assert env.status == "answered" and ids(env) == [["DS1", "DS2", "DS3"]] and env.interpretations == []
    with RunLog(go.path, commit="c") as log:
        errors = [e.payload["detail"] for e in log.events(env.run_id) if e.type == "error"]
    assert len(errors) == 1 and "A11" in errors[0] and "HB2" in errors[0] and rows == []


def test_above_the_limit_the_caller_is_asked(go):
    steps = [look("Many Basil"), dishes(*[f"HC{i}" for i in range(1, 6)]), finish("set:1")]
    env, _, _ = go(BASIL, steps, interactive=True)
    assert env.status == "needs_clarification"
    go.lists = 5
    env, _, _ = go(BASIL, steps, interactive=True, p=go.path + "2")
    assert env.status == "answered" and len(lists(env)) == 5 and "so here are all 5." in env.answer.text


def test_one_entry_is_taken_from_an_answer_with_every_list(go):
    env, _, _ = go(Q, MINT)
    other, run, _ = _switch(go, env.run_id, "HB1")
    i = other.interpretations[0]
    assert ids(other) == [["DS1"]] and run["parent_id"] == env.run_id
    assert i.chosen.id == "HB1" and i.chosen.handles == [] and [r.id for r in i.others] == ["HB2"]


# -- A7, A8 ---------------------------------------------------------------------- #


def answer(go, rid, *answers):
    with RunLog(go.path, commit="c") as log:
        C.accept(log, rid, list(answers))


@asks
def test_the_caller_is_asked_and_the_choice_is_the_answer(go):
    env, _, m = go(Q, MINT, interactive=True)
    q = env.clarification.questions[0]
    assert env.status == "needs_clarification" and q.allow_all and q.more == 0
    assert q.question == '"Garden Mint" is the name of 2 entries. Which one do you mean?'
    assert [(o.label, o.total) for o in q.options] == [("Garden Mint (HB2)", 2), ("Garden Mint (HB1)", 1)]
    assert all("ask_caller" not in names for _, names in m.shown)
    answer(go, env.run_id, {"choice": "Garden Mint (HB1)"})
    env, _, _ = go(Q, MINT, interactive=True, rid=env.run_id)
    i = chose(env, "HB1", "caller", [["DS1"]])
    assert i.reason == "you chose it" and i.others[0].id == "HB2" and env.answer.text.startswith("Garden Mint (HB1): 1 result (dish).")


def test_five_readings_show_four(go):
    steps = [look("Many Basil"), dishes(*[f"HC{i}" for i in range(1, 6)]), finish("set:1")]
    question = "Which dishes does Many Basil season?"
    env, _, _ = go(question, steps, interactive=True)
    q = env.clarification.questions[0]
    assert [o.id for o in q.options] == ["HC4", "HC5", "HC1", "HC2"] and q.more == 1
    answer(go, env.run_id, {"text": "hc3"})                       # the one not shown
    env, _, _ = go(question, steps, interactive=True, rid=env.run_id)
    chose(env, "HC3", "caller", [["DS3"]])


@asks
def test_labels_and_details_come_from_the_graph(go):
    env, _, _ = go(Q, MINT, interactive=True)
    assert {o.id: o.detail for o in env.clarification.questions[0].options} == {
        "HB1": "Sold fresh by market growers.", "HB2": "Dried and imported in tins."}
    env, _, _ = go("Which dishes does Many Basil season?", [look("Many Basil"), dishes("HC1", "HC2"), finish("set:1")],
                   interactive=True, p=go.path + "2")
    assert {o.id: o.detail for o in env.clarification.questions[0].options} == {
        "HC4": "linked to Lamb Roast (DS1), Green Tea (DS2), Egg Pie (DS4)", "HC5": "linked to Lamb Roast (DS1), Egg Pie (DS4)",
        "HC1": "linked to Lamb Roast (DS1)", "HC2": "linked to Green Tea (DS2)"}


@asks
def test_a_caller_who_cannot_answer_gets_every_reading(go):
    env, rows, _ = go(Q, MINT)
    assert env.status == "insufficient" and env.clarification is None
    assert env.reason == '"Garden Mint" is the name of 2 entries with different answers'
    assert [a.label for a in env.alternatives] == ["Garden Mint (HB1)", "Garden Mint (HB2)"]
    assert rows[0]["outcome"] == "unanswered" and not any(a.likelier for a in env.alternatives)


def test_a_run_that_stops_names_the_entries_it_never_tried(go):
    said = '"Garden Mint" is the name of 2 entries: Garden Mint (HB1), Garden Mint (HB2); name the one you mean'
    env, _, _ = go(Q, [look("Garden Mint"), "I cannot say."], interactive=True)
    assert env.status == "insufficient" and env.reason == f"the model stopped without an exit; {said}"
    env, _, _ = go(Q, [look("Garden Mint")] + [look(f"Unknown {n}") for n in "abcdefgh"], p=go.path + "2")
    assert env.status == "insufficient" and "step budget of 8" in env.reason and env.reason.endswith(said)


def test_a_stop_that_is_not_about_the_name_stays_as_it_is(go):
    env, _, _ = go("Which dishes use a fragrant leaf?", [look("Garden Mint"), "I cannot say."])
    assert env.reason == "the model stopped without an exit"                              # the model's own word
    env, _, _ = go(Q, [look("Garden Mint"), [("not_expressible", {"part": "the average", "needs": "an average"})]],
                   interactive=True, p=go.path + "2")
    assert env.status == "not_expressible" and env.reason == "the average: needs an average"


@asks
def test_no_model_call_follows_a_choice(go):
    env, _, m = go(Q, MINT, interactive=True)
    assert m.calls == 3
    answer(go, env.run_id, {"choice": "Garden Mint (HB2)"})
    env, _, m = go(Q, MINT, interactive=True, rid=env.run_id)
    assert env.status == "answered" and m.shown == []


@asks
def test_all_readings_are_given_apart(go):
    env, _, _ = go(Q, MINT, interactive=True)
    answer(go, env.run_id, {"all": True})
    env, _, _ = go(Q, MINT, interactive=True, rid=env.run_id)
    assert env.status == "answered" and ids(env) == [["DS1"], ["DS2", "DS3"]]
    # each reading's results stand under its own name
    order = [env.answer.text.index(x) for x in ("Garden Mint (HB1): 1 result (dish).", "- DS1 Lamb Roast",
                                                "Garden Mint (HB2): 2 results (dish).", "- DS2 Green Tea", "- DS3 Fruit Salad")]
    assert order == sorted(order)
    assert env.interpretations[0].chosen is None and len(env.interpretations[0].others) == 2


@asks
def test_the_callers_own_words_are_read(go):
    env, _, _ = go(Q, MINT, interactive=True)
    answer(go, env.run_id, {"text": "the one from the North Valley"})
    env, _, _ = go(Q, MINT, interactive=True, rid=env.run_id)
    assert "your answer names North Valley" in chose(env, "HB1", "caller", [["DS1"]]).reason
    env, _, _ = go(Q, MINT, interactive=True, p=go.path + "2")
    with RunLog(go.path + "2", commit="c") as log:
        C.accept(log, env.run_id, [{"text": "whichever"}])
    env, _, _ = go(Q, MINT, interactive=True, rid=env.run_id, p=go.path + "2")
    assert env.status == "insufficient" and len(env.alternatives) == 2            # one pause a run (C2)


def test_a_chosen_reading_that_finds_nothing_is_not_an_answer(go):
    env, _, _ = go("Which dishes does Lone Dill (HB7) season?", [look("Lone Dill"), dishes("HB6", "HB7"), finish("set:1")])
    assert env.status == "insufficient" and "Lone Dill (HB7)" in env.reason and env.interpretations[0].by == "identifier"


# -- A9 ------------------------------------------------------------------------ #


def test_the_choice_is_shown_and_logged(go):
    env, rows, _ = go("Which dishes does Garden Mint from the South Coast season?", MINT)
    i = env.interpretations[0]
    assert i.name == "Garden Mint" and i.chosen.total == 2 and i.others[0].total == 1 and i.others[0].detail
    assert [(r["phase"], r["outcome"], r["chosen"], r["by"]) for r in rows] == [("reading", "decided", "HB2", "link")]
    assert {r["id"]: r["total"] for r in rows[0]["readings"]} == {"HB1": 1, "HB2": 2} and rows[0]["reason"] == i.reason


def _child(go, question, rid, judge, k):
    count, real = [0], RunLog.append

    def append(self, *a, **kw):
        seq = real(self, *a, **kw)
        count[0] += 1
        if count[0] == k:
            os._exit(17)
        return seq

    RunLog.append = append
    go(question, MINT, judge=judge, interactive=True, rid=rid)
    os._exit(0)


@pytest.mark.parametrize("question, judge, lists", [(Q, (), 1), (IMPORTED, [("HB2", "imported", "x")], 1), (Q, (), 4)])
def test_a_crash_during_the_review_changes_nothing(go, question, judge, lists):
    go.lists = lists

    def end(path, rid=None):
        env, rows, _ = go(question, MINT, judge=judge, interactive=True, rid=rid, p=path)
        if env.status == "needs_clarification":
            with RunLog(path, commit="c") as log:
                C.accept(log, env.run_id, [{"choice": "Garden Mint (HB1)"}])
            env, rows, _ = go(question, MINT, judge=judge, interactive=True, rid=env.run_id, p=path)
        return {**env.comparable(), "run_id": ""}, len(rows)

    reference = end(go.path)
    base = go.path
    for k in range(1, 40):
        go.path = f"{base}.{k}"
        with RunLog(go.path, commit="c") as log:
            rid = L.start(log, AgentRequest(question=question, graph="kitchen", interactive=True, budget=Budget(steps=8, seconds=60)))

        def run(q, s, _p=go.path, **kw):
            return go(q, s, **{**kw, "p": _p})

        p = mp.get_context("fork").Process(target=_child, args=(run, question, rid, judge, k))
        p.start()
        p.join()
        assert p.exitcode in (0, 17), (k, p.exitcode)
        assert end(go.path, rid) == reference, k
        if p.exitcode == 0:
            return
    raise AssertionError("the run never finished")


# -- A10 ----------------------------------------------------------------------- #


def _switch(go, rid, reading):
    with RunLog(go.path, commit="c") as log:
        before = [e.as_dict() for e in log.events(rid)]
        env = S.switch(log, rid, reading)
        assert [e.as_dict() for e in log.events(rid)] == before     # the first run is never changed
        return env, log.run(env.run_id), log.events(env.run_id)


def test_another_reading_is_a_new_linked_run(go):
    env, _, _ = go("Which dishes does HB1 Garden Mint season?", MINT)
    assert ids(env) == [["DS1"]]
    other, run, events = _switch(go, env.run_id, "hb2")
    assert ids(other) == [["DS2", "DS3"]] and other.status == "answered"
    assert (run["parent_id"], run["state"]) == (env.run_id, "done")
    shown = other.interpretations[0]
    assert (shown.chosen.id, shown.by, [r.id for r in shown.others]) == ("HB2", "caller", ["HB1"])
    assert shown.chosen == env.interpretations[0].others[0]          # described as before
    assert not [e for e in events if e.type == "model_call"]
    back, run, _ = _switch(go, other.run_id, "HB1")                  # and back again
    assert ids(back) == [["DS1"]] and run["parent_id"] == other.run_id
    with RunLog(go.path) as log:                                     # the new run is finished: driving it does nothing
        assert L._final_envelope(log, back.run_id, log.events(back.run_id)) == back


@asks
def test_a_reading_is_taken_from_an_unanswered_question(go):
    env, _, _ = go(Q, MINT)
    assert env.status == "insufficient" and len(env.alternatives) == 2
    taken, _, _ = _switch(go, env.run_id, "HB1")
    assert ids(taken) == [["DS1"]] and taken.interpretations[0].chosen.detail == env.alternatives[0].detail


@asks
def test_a_switch_that_cannot_be_made_writes_nothing(go):
    paused, _, _ = go(Q, MINT, interactive=True)
    env, _, _ = go("Which dishes does HB1 Garden Mint season?", MINT)
    plain, _, _ = go("Which dishes does HB3 season?", [dishes("HB3"), finish("set:1")])
    with RunLog(go.path) as log:
        runs = len(log.runs())
        for rid, reading, code in (("r_none", "HB1", "unknown_run"), (paused.run_id, "HB1", "not_finished"),
                                   (env.run_id, "HB3", "no_reading"), (plain.run_id, "HB1", "no_reading")):
            with pytest.raises(S.SwitchError) as exc:
                S.switch(log, rid, reading)
            assert exc.value.code == code
        row = next(e.payload for e in log.events(env.run_id) if e.type == "clarification")
        log.append(env.run_id, "clarification", {**row, "key": "x", "name": "x"})
        with pytest.raises(S.SwitchError) as exc:
            S.switch(log, env.run_id, "HB2")
        assert exc.value.code == "several_names" and len(log.runs()) == runs
