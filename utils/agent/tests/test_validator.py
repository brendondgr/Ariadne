"""The answer validator against its rules (docs/era-2-expansion/agent-loop.md § 4: V1-V9).

Era 2 Step 11, Phase D. The loop, the real tools and a scripted model over the invented graph
of ``test_tools``; no model server, no graph store.
"""

from __future__ import annotations

import re
import threading
import time
from types import SimpleNamespace
from typing import Any

import pytest

from utils.agent import errors as E
from utils.agent import loop as L
from utils.agent import validator as V
from utils.agent.catalog import catalog_for
from utils.agent.contracts import AgentRequest, Budget
from utils.agent.handles import HandleStore
from utils.agent.log import RunLog
from utils.agent.tests import test_tools as TT
from utils.agent.tests.scripted import ScriptedModel
from utils.agent.tools import build_toolbox
from utils.agent.validator import KIND_SYSTEM, KIND_USER, Validator, judged, way_judged


def _held(text: str) -> tuple[str, ...]:
    return tuple(t for t in re.findall(r"[a-z]\d+", text) if t in TT.NODES)


@pytest.fixture
def run(tmp_path):
    opened: list[Any] = []
    n = [0]

    def go(question, steps, *, stop_rule=None, decide=None, check=None):
        n[0] += 1
        path = tmp_path / f"v{n[0]}.sqlite"
        log = RunLog(path, commit="c")
        rid = L.start(log, AgentRequest(question=question, graph="toy", budget=Budget(steps=8, seconds=60)))
        handles = HandleStore(path, rid)
        opened.extend([log, handles])
        box, tools = build_toolbox(catalog_for(TT.CARD), TT.MemoryBackend(), handles, name_dataset="")
        kw = {} if stop_rule is None else {"stop_rule": stop_rule}
        v = check or Validator(tools.catalog, held_ids=_held, decide=decide, **kw)
        env = L.drive(log, rid, ScriptedModel(steps), L.Session(box=box, handles=handles, check=v,
                                                                stop_rule=v.stop_rule))
        verdicts = [e.payload for e in log.events(rid) if e.type == "validator"]
        results = [e.payload for e in log.events(rid) if e.type == "tool_result"]
        return env, verdicts, results

    yield go
    for o in opened:
        o.close()


CITY_Q = "Which cities does p1 live in?"
TO_CITY = [("expand", {"from": ["p1"], "relation": "livesIn", "direction": "out"})]        # set:1, a City
TO_PEOPLE = [("expand", {"from": ["p1"], "relation": "knows", "direction": "out"})]        # set:1, a Person


def fin(handles, answer="Here they are.", **kw):
    return [("finish", {"answer": answer, "handles": handles, **kw})]


def test_stop_rule_model_checks_handles_only(run):
    # a wrong kind and an id outside the cited set: only the validator would refuse these
    env, verdicts, _ = run(CITY_Q, [TO_PEOPLE, fin(["set:1"], "It is c2.")], stop_rule="model")
    assert env.status == "answered" and verdicts == [
        {"call_id": "c1_0", "ok": True, "rule": "V2", "detail": "", "status": "answered", "stop_rule": "model"}]
    env2, verdicts2, _ = run(CITY_Q, [TO_PEOPLE, fin(["set:4"]), fin(["set:1"])], stop_rule="model")
    assert [v["ok"] for v in verdicts2] == [False, True] and env2.status == "answered"


def test_stop_rule_validator_is_default(run):
    assert Validator(catalog_for(TT.CARD)).stop_rule == "validator"
    env, verdicts, _ = run(CITY_Q, [TO_PEOPLE, fin(["set:1"]), "stop"])
    assert env.status == "insufficient" and verdicts[0]["rule"] == "V5" and verdicts[0]["stop_rule"] == "validator"
    with pytest.raises(ValueError):
        Validator(catalog_for(TT.CARD), stop_rule="whatever")


def test_unknown_handle_refused(run):
    env, verdicts, results = run(CITY_Q, [TO_CITY, fin(["set:1", "set:7"]), fin(["set:1"])])
    refusal = results[1]["content"]
    assert env.status == "answered" and [v["rule"] for v in verdicts] == ["V2", "V5"]
    assert E.is_refusal(refusal) and "set:7" in refusal["detail"] and "set:1" in refusal["fix"]


def test_empty_set_refused(run, tmp_path):
    def empty_then_validate(request, args, events, handles):
        if "set:2" not in handles.handles():
            handles.put("City", [], origin={"tool": "filter"})          # an empty set nothing explains
        return Validator(catalog_for(TT.CARD), held_ids=_held)(request, args, events, handles)

    empty_then_validate.stop_rule = "validator"  # type: ignore[attr-defined]
    env, verdicts, results = run(CITY_Q, [TO_CITY, fin(["set:2"]), fin(["set:1"])], check=empty_then_validate)
    assert [(v["ok"], v["rule"]) for v in verdicts] == [(False, "V3"), (True, "V5")]
    assert "no member" in results[1]["content"]["detail"] and env.status == "answered"


def test_set_operation_empty_is_explained(run):
    steps = [TO_CITY, [("expand", {"from": ["p2"], "relation": "livesIn", "direction": "out"})],
             [("set_op", {"op": "intersect", "a": "set:1", "b": "set:2"})], fin(["set:3"], "None in both.")]
    env, verdicts, _ = run("Which cities do both p1 and p2 live in?", steps)
    assert env.status == "answered" and env.answer.sets[0].total == 0 and verdicts[-1]["ok"]


def test_no_handles_needs_an_explained_empty(run):
    env, verdicts, results = run(CITY_Q, [fin([], "There are none."), "stop"])
    assert env.status == "insufficient" and "stopped without an exit" in env.reason
    assert verdicts[0] == {"call_id": "c0_0", "ok": False, "rule": "V3", "status": "answered", "stop_rule": "validator",
                           "detail": "the answer cites no set, and the store has not said that anything is empty"}
    assert "not_expressible" in results[0]["content"]["fix"]
    # p4 lives nowhere: the store says so, and then citing nothing is an honest "insufficient"
    nowhere = [("expand", {"from": ["p4"], "relation": "livesIn", "direction": "out"})]
    env2, verdicts2, results2 = run("Which cities does p4 live in?", [nowhere, fin([], "p4 lives in no city.")])
    assert results2[0]["content"]["code"] == "empty"
    assert env2.status == "insufficient" and "p4 lives in no city." in env2.reason
    assert results2[0]["content"]["detail"] in env2.reason and verdicts2[0]["status"] == "insufficient"


def test_written_id_outside_cited_sets_refused(run):
    env, verdicts, results = run(CITY_Q, [TO_CITY, fin(["set:1"], "p1 lives in c2."), fin(["set:1"], "p1 lives in c1.")])
    assert [(v["ok"], v["rule"]) for v in verdicts] == [(False, "V4"), (True, "V5")]
    assert "['c2']" in results[1]["content"]["detail"] and env.status == "answered"


def test_anchor_id_may_be_written(run):
    # p1 is in the question and was the start; p3 was described; neither is in the cited set
    steps = [TO_CITY, [("describe", {"target": "p3"})], fin(["set:1"], "p1 lives in c1, as p3 does.")]
    env, verdicts, _ = run(CITY_Q, steps)
    assert env.status == "answered" and verdicts[-1]["ok"]


def test_id_inside_a_read_value_may_be_written(run, monkeypatch):
    # p1's code names another entity: quoting what was read is not a claim of the answer's own
    monkeypatch.setattr(TT, "PROPS", dict(TT.PROPS) | {"p1": dict(TT.PROPS["p1"]) | {"code": "see c2 for more"}})
    quoted = fin(["set:1"], "Its code says: see c2 for more.")
    env, verdicts, _ = run(CITY_Q, [TO_CITY, [("describe", {"target": "p1"})], quoted])
    assert env.status == "answered" and verdicts[-1]["ok"]
    env2, verdicts2, _ = run(CITY_Q, [TO_CITY, quoted, "stop"])            # never read: refused
    assert verdicts2[0]["rule"] == "V4" and env2.status == "insufficient"


def test_invented_identifier_refused(run):
    # ZX-77 is not an id of this graph, and neither the question nor any tool result showed it
    env, verdicts, results = run(CITY_Q, [TO_CITY, fin(["set:1"], "It is ZX-77."), fin(["set:1"], "It is c1 Oslo.")])
    assert [(v["ok"], v["rule"]) for v in verdicts] == [(False, "V4"), (True, "V5")]
    assert "ZX-77" in results[1]["content"]["detail"] and env.status == "answered"
    # the same token, when the question itself wrote it, is not the answer's invention
    env2, verdicts2, _ = run("Which cities does p1 live in, per report ZX-77?", [TO_CITY, fin(["set:1"], "Per ZX-77: c1.")])
    assert env2.status == "answered" and verdicts2[0]["ok"]


def test_stated_value_must_match_a_read(run):
    q = "How old is p1?"
    read = [("describe", {"target": "p1"})]
    resolve = [("expand", {"from": ["c1"], "relation": "livesIn", "direction": "in"})]     # set:1, people of c1
    wrong = fin(["set:1"], "p1 is 40.", values=[{"id": "p1", "property": "age", "value": 40}])
    right = fin(["set:1"], "p1 is 41.", values=[{"id": "p1", "property": "age", "value": "41"}])
    env, verdicts, results = run(q, [resolve, read, wrong, right])
    assert [(v["ok"], v["rule"]) for v in verdicts] == [(False, "V4"), (True, "V5")]
    assert "this run read 41" in results[2]["content"]["detail"]
    assert env.status == "answered" and [v.model_dump() for v in env.answer.values] == [
        {"id": "p1", "property": "age", "value": 41}]
    # a value never read is refused too
    env2, verdicts2, results2 = run(q, [resolve, right, "stop"])
    assert verdicts2[0]["rule"] == "V4" and "nothing read" in results2[1]["content"]["detail"]
    # a list value compares as a set
    tags = fin(["set:1"], "Tags.", values=[{"id": "p1", "property": "tags", "value": ["blue", "red"]}])
    assert run(q, [resolve, read, tags])[0].status == "answered"


def test_the_start_of_a_shortened_value_is_enough(run, monkeypatch):
    """T7 showed only its start; P5 gives the whole. Without a way to read it whole it is left out, never given in part."""
    code = "Stir slowly. " * 5_000
    monkeypatch.setattr(TT, "PROPS", TT.PROPS | {"p1": {**TT.PROPS["p1"], "code": code}})
    steps = [[("expand", {"from": ["c1"], "relation": "livesIn", "direction": "in"})], [("describe", {"target": "p1"})],
             fin(["set:1"], "It begins so.", values=[{"id": "p1", "property": "code", "value": "Boil."}]),
             fin(["set:1"], "It begins so.", values=[{"id": "p1", "property": "code", "value": "Stir slowly..."}])]
    for whole, given in ((lambda written, prop: code, [code]), (None, [])):
        env, verdicts, _ = run("What is the code of p1?", steps, check=Validator(catalog_for(TT.CARD), held_ids=_held, whole=whole))
        assert [(v["ok"], v["rule"]) for v in verdicts] == [(False, "V4"), (True, "V5")]
        assert [v.value for v in env.answer.values] == given


def test_wrong_kind_refused(run):
    env, verdicts, results = run(CITY_Q, [TO_PEOPLE, fin(["set:1"]), TO_CITY, fin(["set:2"])])
    refusal = results[1]["content"]
    assert [(v["ok"], v["rule"]) for v in verdicts] == [(False, "V5"), (True, "V5")]
    assert "['City']" in refusal["detail"] and "['Person']" in refusal["detail"] and "to_label" in refusal["fix"]
    assert env.status == "answered" and env.answer.sets[0].kind == "City"


def test_no_kind_word_passes(run):
    env, verdicts, _ = run("Who does p1 know?", [TO_PEOPLE, fin(["set:1"])])
    assert env.status == "answered" and verdicts == [
        {"call_id": "c1_0", "ok": True, "rule": "V5", "detail": "", "status": "answered", "stop_rule": "validator"}]
    # the kind the question starts from is not an asked kind
    q = "Which other person does the person Ann know?"
    env2, _, _ = run(q, [[("resolve_entity", {"text": "Ann", "label": "Person"})], TO_CITY, fin(["set:1"])])
    assert env2.status in ("answered", "insufficient")       # no name index in this test: either way, not V5
    v = Validator(catalog_for(TT.CARD))
    from utils.agent.validator import _Facts

    facts = _Facts([])
    facts.own_kinds.add("Person")
    assert v.asked(q, facts) == set() and v.asked(CITY_Q, facts) == {"City"}


def test_narrower_kind_passes(run, monkeypatch):
    # the card has a kind whose name holds the asked kind's words: a "city" answered with "port cities"
    card = dict(TT.CARD)
    card["entities"] = TT.CARD["entities"] + [{"label": "PortCity", "key": "name", "properties": {"name": "str"}}]
    card["relations"] = TT.CARD["relations"] + [{"label": "sailsFrom", "subj_label": "Person", "obj_label": "PortCity",
                                                 "properties": {}}]
    monkeypatch.setattr(TT, "CARD", card)
    monkeypatch.setattr(TT, "NODES", dict(TT.NODES) | {"h1": ("PortCity", "Bergen")})
    monkeypatch.setattr(TT, "EDGES", list(TT.EDGES) + [("p1", "sailsFrom", "h1")])
    steps = [[("expand", {"from": ["p1"], "relation": "sailsFrom", "direction": "out"})], fin(["set:1"])]
    env, verdicts, _ = run("Which cities does p1 sail from?", steps)
    assert env.answer.sets[0].kind == "PortCity" and env.status == "answered" and verdicts[0]["ok"]


def test_value_answer_passes(run):
    # the question writes a kind, but the answer is a value the run read, not a set
    steps = [TO_PEOPLE, [("describe", {"target": "p1"})],
             fin(["set:1"], "No: p1 is a person, aged 41.", values=[{"id": "p1", "property": "age", "value": 41}])]
    env, verdicts, _ = run("Is p1 a city, and how old is it?", steps)
    assert env.status == "answered" and verdicts[0]["ok"]
    # without the value, the same finish is a set answer of the wrong kind
    env2, verdicts2, _ = run("Is p1 a city, and how old is it?", steps[:2] + [fin(["set:1"]), "stop"])
    assert verdicts2[0]["rule"] == "V5" and env2.status == "insufficient"


def test_unknown_kind_passes(run):
    # a union of people and cities holds a city: the asked kind is among what it returns
    steps = [TO_PEOPLE, TO_CITY, [("set_op", {"op": "union", "a": "set:1", "b": "set:2"})], fin(["set:3"])]
    env, verdicts, _ = run(CITY_Q, steps)
    assert env.status == "answered" and verdicts[-1]["ok"]

    # a set whose labels no view showed is no evidence
    def blind(request, args, events, handles):
        if "set:2" not in handles.handles():
            handles.put("mixed", ["p2", "p3"], origin={"tool": "elsewhere"})
        return Validator(catalog_for(TT.CARD), held_ids=_held)(request, args, events, handles)

    blind.stop_rule = "validator"  # type: ignore[attr-defined]
    assert run(CITY_Q, [TO_PEOPLE, fin(["set:2"])], check=blind)[0].status == "answered"


class Judge:
    """The run's model, asked for a kind: replies in order, or by a function of the listed kinds."""

    def __init__(self, *replies):
        self.replies, self.seen = list(replies), []

    def __call__(self, messages, tools):
        assert tools == []
        self.seen.append(messages)
        r = self.replies.pop(0) if len(self.replies) > 1 else self.replies[0]
        if isinstance(r, Exception):
            raise r
        return SimpleNamespace(text=r, status="ok" if r else "empty")


def judging(judge):
    return Validator(catalog_for(TT.CARD), held_ids=_held, judge=judge)


LIVE_IN = [("expand", {"from": ["c1"], "relation": "livesIn", "direction": "in"})]          # set:1, p1 and p3
THEIR_CITY = [("expand", {"from": "set:1", "relation": "livesIn", "direction": "out"})]     # set:2, c1
#: Questions whose word for a person the card does not know; "city" is where they start, a condition or a step.
PEOPLE_QS = [("Which people live in the city c1?", LIVE_IN), ("Which people does p1 know in any city?", TO_PEOPLE),
             ("Welche Leute wohnen in der City c1?", LIVE_IN),
             ("Welche Leute wohnen in derselben City wie p1?", LIVE_IN)]


@pytest.mark.parametrize(("question", "steps"), PEOPLE_QS)
def test_the_model_is_asked_before_a_kind_is_refused(run, question, steps):
    judge = Judge("Person")
    env, verdicts, _ = run(question, [steps, fin(["set:1"])], check=judging(judge))
    assert env.status == "answered" and env.answer.sets[0].kind == "Person" and len(judge.seen) == 2
    assert (verdicts[0]["ok"], verdicts[0]["rule"]) == (True, "V5")
    said = judged(verdicts[0]["detail"])
    assert said["replies"] == ["Person", "Person"] and said["calls"] == 2 and said["seconds"] >= 0
    # without a model V5 refuses as it is written
    env2, verdicts2, _ = run(question, [steps, fin(["set:1"]), "stop"])
    assert env2.status == "insufficient" and judged(verdicts2[0]["detail"]) is None
    # when V5 has nothing against the kind, nobody is asked
    quiet = Judge("Person")
    run(CITY_Q, [TO_CITY, fin(["set:1"])], check=judging(quiet))
    assert quiet.seen == []


@pytest.mark.parametrize(("replies", "calls", "logged"), [
    (["City", "City"], 2, ["City", "City"]),                                # a wrong kind stays refused
    (["Person", "City"], 2, ["Person", "City"]),                            # the two orders disagree
    (["Person", "cannot tell"], 2, ["Person", "cannot tell"]),
    (["Person", "The question asks for people."], 2, ["Person", "unreadable"]),
    (["Person", ""], 4, ["Person", "lost"]),                                # three tries, then lost
    ([OSError("no server")], 6, ["lost", "lost"]),
])
def test_v5_gives_way_only_when_both_replies_name_a_cited_kind(run, replies, calls, logged):
    judge = Judge(*replies)
    env, verdicts, results = run(CITY_Q, [TO_PEOPLE, fin(["set:1"]), fin(["set:1"]), "stop"], check=judging(judge))
    assert env.status == "insufficient" and [v["rule"] for v in verdicts] == ["V5", "V5"]
    first, again = (judged(v["detail"]) for v in verdicts)
    assert first["replies"] == logged and first["calls"] == calls == len(judge.seen)
    assert again["replies"] == logged and again["calls"] == 0               # the same case is not asked twice
    # the run is told what V5 always said, not what the judge said
    plain = run(CITY_Q, [TO_PEOPLE, fin(["set:1"]), "stop"])[2][1]["content"]
    assert results[1]["content"] == plain and "asked which kind" not in str(plain)


def test_what_the_judge_is_shown(run):
    judge = Judge("**Person**", "Kind: person.")                            # both read as Person
    env, _, _ = run(CITY_Q, [TO_PEOPLE, fin(["set:1"], "SECRET answer")], check=judging(judge))
    assert env.status == "answered"
    (sys1, one), (sys2, two) = judge.seen
    assert sys1 == sys2 == {"role": "system", "content": KIND_SYSTEM}
    kinds = [re.findall(r"^- (\w+)", m["content"], re.MULTILINE) for m in (one, two)]
    assert kinds == [["City", "Person"], ["Person", "City"]]
    assert all(CITY_Q in m["content"] and "SECRET" not in m["content"] and "set:" not in m["content"]
               for m in (one, two))
    # the wording is the one that was measured (Step 14, design F)
    import hashlib
    assert hashlib.sha256((KIND_SYSTEM + KIND_USER).encode()).hexdigest() == "0bdcc05c5d71ef461c38dd43757a8062c4eb3fdef2e1f17853ab2f2cff78f7af"


def test_one_step_too_far_is_still_refused(run):
    judge = Judge("Person")
    env, verdicts, _ = run("Which persons live in c1?", [LIVE_IN, THEIR_CITY, fin(["set:2"]), "stop"], check=judging(judge))
    assert env.status == "insufficient" and verdicts[0]["rule"] == "V5" and not verdicts[0]["ok"]
    # a known limit: V5 sees nothing wrong when its words name only the kind that was cited
    env2, _, _ = run("Which people live in the city c1?", [LIVE_IN, THEIR_CITY, fin(["set:2"])], check=judging(judge))
    assert env2.status == "answered" and env2.answer.sets[0].kind == "City"


def test_the_judge_hands_over_in_a_whole_run(tmp_path, monkeypatch):
    # ``ask`` gives the run's own model to V5, on one graph and on several
    from utils.agent import agent as AG

    seen = []

    def session(*a, judge=None, **kw):
        seen.append(judge)
        raise RuntimeError("far enough")

    monkeypatch.setattr(AG, "open_session", session)
    monkeypatch.setattr(AG, "open_graphs_session", session)
    monkeypatch.setattr(AG, "backend_for", lambda *a: None)
    model = object()
    for graph in ("toy", ["toy", "toys"]):
        with pytest.raises(RuntimeError, match="far enough"):
            AG.ask(AgentRequest(question="q", graph=graph), model, {"toy": None, "toys": None},
                   {"toy": None, "toys": None}, tmp_path / "a.sqlite")
    assert seen == [model, model]
    monkeypatch.undo()
    judge = Judge("Person")
    with RunLog(tmp_path / "b.sqlite", commit="c") as log:
        rid = L.start(log, AgentRequest(question=PEOPLE_QS[0][0], graph="toy"))
        handles = HandleStore(tmp_path / "b.sqlite", rid)
        s, _ = AG.open_session(catalog_for(TT.CARD), TT.MemoryBackend(), handles, name_dataset="", judge=judge)
        env = L.drive(log, rid, ScriptedModel([LIVE_IN, fin(["set:1"])]), s)
        handles.close()
    assert env.status == "answered" and len(judge.seen) == 2


def test_verdict_logged_with_rule(run):
    _, verdicts, _ = run(CITY_Q, [TO_CITY, fin(["set:3"]), fin(["set:1"], "It is c2."), fin(["set:1"])])
    assert [(v["call_id"], v["ok"], v["rule"]) for v in verdicts] == [
        ("c1_0", False, "V2"), ("c2_0", False, "V4"), ("c3_0", True, "V5")]
    assert all(set(v) == {"call_id", "ok", "rule", "detail", "status", "stop_rule"} for v in verdicts)


def test_refusal_names_rule_and_fix(run):
    steps = [TO_PEOPLE, fin(["set:5"]), fin([]), fin(["set:1"], "It is c2."), fin(["set:1"]), "stop"]
    _, verdicts, results = run(CITY_Q, steps)
    refusals = [r["content"] for r in results if r["name"] == "finish"]
    assert [r["rule"] for r in refusals] == ["V2", "V3", "V4", "V5"] == [v["rule"] for v in verdicts]
    assert all(E.is_refusal(r) and r["fix"] and r["code"] == "invalid_request" for r in refusals)


def test_decision_can_only_send_back(run):
    asked = []

    def no(request, args, records):
        asked.append([r.handle for r in records])
        return False

    env, verdicts, results = run(CITY_Q, [TO_CITY, fin(["set:1"]), "stop"], stop_rule="validator+decision", decide=no)
    assert asked == [["set:1"]] and verdicts[0]["rule"] == "V7" and not verdicts[0]["ok"]
    assert results[1]["content"]["rule"] == "V7" and env.status == "insufficient"
    # a "yes" cannot accept what the rules refused: the decision is not even asked
    asked.clear()
    env2, verdicts2, _ = run(CITY_Q, [TO_PEOPLE, fin(["set:1"]), "stop"], stop_rule="validator+decision",
                             decide=lambda *a: asked.append("called") or True)
    assert asked == [] and verdicts2[0]["rule"] == "V5" and env2.status == "insufficient"
    # under the plain validator rule the decision model is never asked
    run(CITY_Q, [TO_CITY, fin(["set:1"])], stop_rule="validator", decide=lambda *a: asked.append("called"))
    assert asked == []


def test_no_decision_model_does_nothing(run):
    env, verdicts, _ = run(CITY_Q, [TO_CITY, fin(["set:1"])], stop_rule="validator+decision")
    assert env.status == "answered" and verdicts[0]["rule"] == "V5" and verdicts[0]["stop_rule"] == "validator+decision"


def test_validator_calls_no_model(run, monkeypatch):
    import socket

    def no_network(*a, **kw):
        raise AssertionError("the validator opened a connection")

    monkeypatch.setattr(socket.socket, "connect", no_network)
    monkeypatch.setattr(socket, "create_connection", no_network)
    steps = [TO_CITY, [("describe", {"target": "p1"})], fin(["set:9"]), fin([]), fin(["set:1"], "It is c2."),
             fin(["set:1"], "c1.", values=[{"id": "p1", "property": "age", "value": 41}])]
    env, verdicts, _ = run(CITY_Q, steps)
    assert env.status == "answered" and [v["rule"] for v in verdicts] == ["V2", "V3", "V4", "V5"]


# -- V9: an explained emptiness is not answered around ---------------------- #

DI = [("resolve_entity", {"text": "Di", "label": "Person"})]                               # set:1, p4
BO_KNOWS = [("expand", {"from": ["p2"], "relation": "knows", "direction": "out"})]         # set:1, p3
THEY_KNOW = [("expand", {"from": "set:1", "relation": "knows", "direction": "out"})]       # p3 knows nobody
KNOW_THEM = [("expand", {"from": "set:1", "relation": "knows", "direction": "in"})]        # set:2, p2
AROUND = [("expand", {"from": "set:2", "relation": "knows", "direction": "out"})]          # set:3, p3


def test_start_only_after_an_empty_is_insufficient(run):
    nowhere = [("expand", {"from": "set:1", "relation": "livesIn", "direction": "out"})]
    env, verdicts, results = run("Where does Di live?", [DI, nowhere, fin(["set:1"], "None: Di lives nowhere.")])
    assert results[1]["content"]["code"] == "empty"
    assert env.status == "insufficient" and env.answer is None and "None: Di lives nowhere." in env.reason
    assert (verdicts[-1]["ok"], verdicts[-1]["rule"], verdicts[-1]["status"]) == (True, "V9", "insufficient")
    assert [(s.handle, s.ids) for s in env.related] == [("set:1", ["p4"])]


def test_an_explained_emptiness_is_read_before_the_kind(run):
    # the question asks for cities, the store has none, and the finish cites only the person it started from:
    # V5 would refuse the kind and send the run looking for some other city to cite
    nowhere = [("expand", {"from": "set:1", "relation": "livesIn", "direction": "out"})]
    env, verdicts, _ = run("Which cities does Di live in?", [DI, nowhere, fin(["set:1"], "None: Di lives nowhere.")])
    assert env.status == "insufficient" and env.answer is None and [s.ids for s in env.related] == [["p4"]]
    assert [(v["ok"], v["rule"]) for v in verdicts] == [(True, "V9")]
    # with nothing explained as empty, the same finish is still a wrong kind
    env2, verdicts2, _ = run("Which cities does Di live in?", [DI, fin(["set:1"], "Di."), "stop"])
    assert [(v["ok"], v["rule"]) for v in verdicts2] == [(False, "V5")] and env2.status == "insufficient"


def test_start_only_without_an_empty_is_an_answer(run):
    env, verdicts, _ = run("Is there someone called Di?", [DI, fin(["set:1"], "Yes.")])
    assert env.status == "answered" and verdicts[-1]["rule"] == "V5" and env.related == []


def test_same_link_reached_another_way_is_insufficient(run):
    steps = [BO_KNOWS, THEY_KNOW, KNOW_THEM, AROUND, fin(["set:2", "set:3"], "Nobody directly; through p2, p3.")]
    env, verdicts, results = run("Who do the friends of p2 know?", steps)
    assert results[1]["content"]["code"] == "empty"
    assert env.status == "insufficient" and env.answer is None and env.citations == []
    assert verdicts[-1]["rule"] == "V9" and "set:3 was reached through ['set:2']" in verdicts[-1]["detail"]
    assert [s.handle for s in env.related] == ["set:2", "set:3"] and "related" in env.reason


def test_a_step_the_question_names_is_not_a_way_around(run):
    steps = [BO_KNOWS, THEY_KNOW, KNOW_THEM, AROUND, fin(["set:3"], "p3.")]
    env, verdicts, _ = run("Which persons do the persons who know them know?", steps)
    assert env.status == "answered" and verdicts[-1]["rule"] == "V5"


def test_a_second_try_from_the_same_set_is_an_answer(run):
    # the first direction was empty and the other one answers: a correction, not a way around
    env, verdicts, _ = run("Who knows the friends of p2?", [BO_KNOWS, THEY_KNOW, KNOW_THEM, fin(["set:2"], "p2.")])
    assert env.status == "answered" and verdicts[-1]["rule"] == "V5"


def test_stop_rule_model_does_not_apply_v9(run):
    steps = [BO_KNOWS, THEY_KNOW, KNOW_THEM, AROUND, fin(["set:3"], "p3.")]
    env, _, _ = run("Who do the friends of p2 know?", steps, stop_rule="model")
    assert env.status == "answered"


def test_v9_can_be_switched_off_for_a_control(run, monkeypatch):
    monkeypatch.setenv("ARIADNE_AGENT_V9", "off")
    steps = [BO_KNOWS, THEY_KNOW, KNOW_THEM, AROUND, fin(["set:2", "set:3"], "Nobody directly; through p2, p3.")]
    env, _, _ = run("Who do the friends of p2 know?", steps)
    assert env.status == "answered"


# -- V10 --------------------------------------------------------------------

LINK_Q = "How are p1 and c2 connected?"


def ex(start, rel, d="out"):
    return ("expand", {"from": start, "relation": rel, "direction": d})


def test_two_entities_never_linked_in_the_run_are_no_answer(run):
    steps = [[ex(["p1"], "livesIn")], fin(["set:1"], "Both are linked to the same city."),
             [ex(["p1"], "knows")], [ex(["p2"], "livesIn")], fin(["set:2", "set:3"], "p1 knows p2, who lives in c2.")]
    env, verdicts, results = run(LINK_Q, steps)
    assert [(v["ok"], v["rule"]) for v in verdicts] == [(False, "V10"), (True, "V5")]
    refusal = results[1]["content"]
    assert "no link between p1 and c2" in refusal["detail"]
    assert "citing no set" in refusal["fix"]
    assert env.status == "answered"


def test_a_shared_neighbour_links_two_entities(run):
    steps = [[ex(["p1"], "livesIn")], [ex(["p3"], "livesIn")], fin(["set:1"], "Both live in c1.")]
    env, verdicts, _ = run("How are p1 and p3 connected?", steps)
    assert env.status == "answered"
    assert verdicts[-1]["ok"]


def test_one_expand_from_both_entities_links_neither(run):
    # p1 lives in c1 and p2 in c2: the one set holds both cities and does not say whose is whose
    _, verdicts, _ = run("How are p1 and p2 connected?", [[ex(["p1", "p2"], "livesIn")], fin(["set:1"], "By their city."), "stop"])
    assert (verdicts[0]["ok"], verdicts[0]["rule"]) == (False, "V10")


def test_a_comparison_of_two_entities_needs_no_link(run):
    sides = [[ex(["p1"], "livesIn")], [ex(["p2"], "livesIn")]]
    for op in ("intersect", "union", "minus"):
        env, verdicts, _ = run("Which cities do p1 and p2 live in?", [*sides, [("set_op", {"op": op, "a": "set:1", "b": "set:2"})],
                                                                     fin(["set:3"], "These.")])
        assert env.status == "answered", (op, verdicts)


def test_a_second_try_without_a_link_ends_insufficient(run):
    env, verdicts, _ = run(LINK_Q, [[ex(["p1"], "livesIn")], fin(["set:1"], "By a city."), fin(["set:1"], "By that city.")])
    assert [(v["ok"], v["rule"], v["status"]) for v in verdicts] == [(False, "V10", "answered"), (True, "V10", "insufficient")]
    assert env.status == "insufficient"
    assert env.reason == "This run found no link between p1 and c2."      # not the sentence that was refused
    assert [s.handle for s in env.related] == ["set:1"]


def test_one_entity_or_none_in_the_question_is_not_v10s_business(run):
    for q in (CITY_Q, "Which cities does p1 (that is, p1) live in?", "Which cities are there?"):
        _, verdicts, _ = run(q, [TO_CITY, fin(["set:1"])])
        assert verdicts[-1]["ok"], q


def test_stop_rule_model_does_not_apply_v10(run):
    env, _, _ = run(LINK_Q, [[ex(["p1"], "livesIn")], fin(["set:1"], "By a city.")], stop_rule="model")
    assert env.status == "answered"


def test_after_v10_a_finish_that_cites_nothing_is_taken_as_nothing_found(run):
    env, verdicts, _ = run(LINK_Q, [[ex(["p1"], "livesIn")], fin(["set:1"], "By a city."), fin([], "I found no link.")])
    assert (verdicts[-1]["ok"], verdicts[-1]["rule"], env.status) == (True, "V10", "insufficient")
    assert env.reason == "This run found no link between p1 and c2."


def test_only_a_rule_that_gives_a_sentence_replaces_the_models_text(run):
    from utils.agent.loop import Verdict

    def ends(**kw):
        def check(request, args, events, handles):
            return Verdict(True, "V9", "d", status="insufficient", reason="the store found nothing", **kw)

        check.stop_rule = "validator"
        return run(CITY_Q, [TO_CITY, fin(["set:1"], "None that I can see.")], check=check)[0].reason

    assert ends() == "None that I can see.; the store found nothing"
    assert ends(said="The rule's own words.") == "The rule's own words."


# -- V11 --------------------------------------------------------------------

# p1 knows p2 and nobody knows p1: "in" from p1 is empty, "out" gives p2
WHO_Q = "Who knows p1?"
WRONG_WAY = [[ex(["p1"], "knows", "in")], [ex(["p1"], "knows", "out")]]


class Ways:
    """A judge that answers V11 by what the statement says, whatever its letter."""

    def __init__(self, *ways, wait=0.0):
        self.ways, self.wait, self.asked = list(ways), wait, []
        self.lock = threading.Lock()

    def __call__(self, messages, tools):
        text = messages[-1]["content"]
        first = "out" if "\nA: P1 -[" in text else "in"
        with self.lock:
            self.asked.append((first, text))
        way = self.ways[0] if len(self.ways) == 1 else self.ways[0 if first == "out" else 1]
        if way == "slow":
            time.sleep(self.wait)
            way = "in"
        if way == "broken":
            raise RuntimeError("no server")
        letter = {"C": "C", "D": "D", "?": "?"}.get(way) or ("A" if way == first else "B")
        return SimpleNamespace(status="ok", text=letter)


@pytest.fixture
def v11(monkeypatch):
    monkeypatch.setenv(V.V11_SWITCH, "on")


def names(ids):
    return {i: TT.NODES[i][1] for i in ids if i in TT.NODES}


def way(judge):
    return Validator(catalog_for(TT.CARD), held_ids=_held, judge=judge, names=names)


def test_v11_is_off_unless_switched_on(run, monkeypatch):
    for value in (None, "off", "1"):
        monkeypatch.delenv(V.V11_SWITCH, raising=False)
        if value:
            monkeypatch.setenv(V.V11_SWITCH, value)
        judge = Ways("in")
        env, verdicts, _ = run(WHO_Q, [*WRONG_WAY, fin(["set:1"], "Bo knows Ann.")], check=way(judge))
        assert env.status == "answered"
        assert not judge.asked
        assert verdicts[-1]["detail"] == ""


def test_a_link_cited_the_other_way_round_is_refused_once_then_insufficient(run, v11):
    judge = Ways("in")
    env, verdicts, results = run(WHO_Q, [*WRONG_WAY, fin(["set:1"], "Bo knows Ann."), fin(["set:1"], "Bo does.")], check=way(judge))
    assert [(v["ok"], v["rule"]) for v in verdicts] == [(False, "V11"), (True, "V11")]
    assert len(judge.asked) == 2                                          # the second finish asks nothing new
    assert results[2]["content"]["rule"] == "V11"
    assert env.status == "insufficient"
    assert env.reason == "I found no knows link pointing to Ann. The graph does have one the other way round: Ann knows Bo."
    assert [s.handle for s in env.related] == ["set:1"]


def test_after_v11_a_finish_that_cites_nothing_mentions_the_other_way_separately(run, v11):
    env, verdicts, _ = run(WHO_Q, [*WRONG_WAY, fin(["set:1"], "Bo."), fin([], "Nobody, it seems.")], check=way(Ways("in")))
    assert (verdicts[-1]["rule"], env.status) == ("V11", "insufficient")
    assert env.reason.startswith("I found no knows link pointing to Ann. ")
    assert [s.ids for s in env.related] == [["p2"]]


def test_v11_refuses_only_when_both_replies_name_the_empty_way(run, v11):
    for ways in (("in", "out"), ("out", "in"), ("out",), ("C",), ("D",), ("?",), ("in", "C"), ("broken", "in")):
        env, verdicts, _ = run(WHO_Q, [*WRONG_WAY, fin(["set:1"], "Bo.")], check=way(Ways(*ways)))
        assert env.status == "answered", ways
        assert way_judged(verdicts[-1]["detail"])["empty"] == "in"


def test_a_late_reply_refuses_nothing_and_does_not_hold_the_run(run, v11, monkeypatch):
    monkeypatch.setattr(V, "WAY_SECONDS", 0.2)
    started = time.monotonic()
    env, verdicts, _ = run(WHO_Q, [*WRONG_WAY, fin(["set:1"], "Bo.")], check=way(Ways("in", "slow", wait=3)))
    assert time.monotonic() - started < 2
    assert env.status == "answered"
    assert way_judged(verdicts[-1]["detail"])["replies"] == ["in", "late"]


def test_v11_logs_both_replies_and_shows_the_question_only(run, v11):
    judge = Ways("in")
    _, verdicts, _ = run(WHO_Q, [*WRONG_WAY, fin(["set:1"], "SECRET answer."), "stop"], check=way(judge))
    got = way_judged(verdicts[0]["detail"])
    assert (got["relation"], got["empty"], got["replies"], got["calls"]) == ("knows", "in", ["in", "in"], 2)
    assert sorted(first for first, _ in judge.asked) == ["in", "out"]
    for _, text in judge.asked:
        assert WHO_Q in text
        assert "SECRET" not in text
        assert "empty" not in text


def test_v11_asks_only_about_a_link_found_empty_the_other_way(run, v11):
    judge = Ways("in")
    for q, steps in ((WHO_Q, [[ex(["p1"], "knows", "out")]]),                                      # nothing was empty
                     ("Which cities does p1 live in?", [[ex(["p1"], "livesIn", "in")], TO_CITY]),  # two kinds
                     (WHO_Q, [[ex(["p1"], "knows", "in")], [ex(["p2"], "knows", "out")]])):         # another start
        run(q, [*steps, fin(["set:1"], "These."), "stop"], check=way(judge))
    assert not judge.asked


def test_a_filter_of_the_turned_set_rests_on_it_too(run, v11):
    steps = [*WRONG_WAY, [("filter", {"set": "set:1", "property": "age", "op": "<", "value": 90})], fin(["set:2"], "Bo."), "stop"]
    _, verdicts, _ = run(WHO_Q, steps, check=way(Ways("in")))
    assert (verdicts[0]["ok"], verdicts[0]["rule"]) == (False, "V11")


@pytest.mark.parametrize(("empty", "start", "members", "complete", "want"), [
    ("out", ("p1",), ("p2",), True, "I found no knows link going out from Ann. The graph does have one the other way round: Bo knows Ann."),
    ("in", ("p1",), ("p2", "p3"), True,
     "I found no knows link pointing to Ann. The graph does have some the other way round: Ann knows Bo, Cy (2 in total)."),
    ("in", ("p1",), tuple(f"x{n}" for n in range(7)), True,
     "I found no knows link pointing to Ann. The graph does have some the other way round: Ann knows x0, x1, x2, x3, x4 and others (7 in total)."),
    ("in", ("p1", "p4"), ("p2", "p3"), False,
     "I found no knows link pointing to Ann, Di (2 in total). The graph does have some the other way round: "
     "Ann, Di (2 in total) knows Bo, Cy (at least 2 in total)."),
])
def test_v11s_sentence_names_up_to_five_and_gives_the_total(empty, start, members, complete, want):
    assert way(None)._other_way(V._Turned("set:1", "knows", empty, start, members, complete)) == want


def test_a_finish_that_claims_no_answer_may_not_name_what_the_run_never_met():
    """X12: its identifiers are checked like any other finish's."""
    from utils.agent.loop import UNFINISHED

    v = Validator.__new__(Validator)
    v.stop_rule, v._held, v._store = "validator", (lambda text: ()), (lambda written: (written,))
    said = lambda text: v(AgentRequest(question="Which fairs?", graph="g"), {"answer": text, "handles": [], UNFINISHED: True}, [], _NoSets())  # noqa: E731
    assert said("I found no answer.").status == "insufficient"
    assert (refused := said("I found no answer. See E77.")).rule == "V4" and not refused.ok


class _NoSets:
    def handles(self):
        return []
