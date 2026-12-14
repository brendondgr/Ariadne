"""The route into the loop, and a run over two graphs, against their rules
(docs/era-2-expansion/agent-loop.md § 6: R1-R6).

Era 2 Step 11, Phase F. Two invented graphs, a scripted model, no model server, no store.
"""

from __future__ import annotations

import importlib.util
from typing import Any

import pytest

from utils.agent import errors as E
from utils.agent import loop as L
from utils.agent import route
from utils.agent.agent import open_graphs_session, open_session
from utils.agent.catalog import catalog_for
from utils.agent.contracts import AgentRequest, Answer, AnswerEnvelope, Budget
from utils.agent.handles import HandleStore
from utils.agent.log import RunLog
from utils.agent.tests import test_tools as TT
from utils.agent.tests.scripted import ScriptedModel
from utils.planner.join_keys import JoinKey, JoinKeyEndpoint


def _env(status: str, path: str) -> AnswerEnvelope:
    if status == "answered":
        return AnswerEnvelope(run_id="r", status=status, path=path, answer=Answer(text=f"from the {path} path"))
    return AnswerEnvelope(run_id="r", status=status, path=path, reason=f"the {path} path found nothing")


class Paths:
    """A fast path and a loop that record whether they were called."""

    def __init__(self, fast: str = "answered", loop: str = "answered") -> None:
        self.called: list[str] = []
        self._fast, self._loop = _env(fast, "fast"), _env(loop, "loop")

    def fast(self, request: AgentRequest) -> AnswerEnvelope:
        self.called.append("fast")
        return self._fast

    def loop(self, request: AgentRequest) -> AnswerEnvelope:
        self.called.append("loop")
        return self._loop


def req(mode: str = "auto") -> AgentRequest:
    return AgentRequest(question="Which cities does p1 live in?", graph="toy", mode=mode,
                        budget=Budget(steps=8, seconds=60))


# --------------------------------------------------------------------------- #
# R1-R4: the route
# --------------------------------------------------------------------------- #


def test_switch_off_is_byte_identical(monkeypatch):
    monkeypatch.setenv(route.SWITCH, "0")
    assert route.loop_on() is False
    for mode in ("fast", "auto", "thorough"):
        for fast in ("answered", "insufficient"):
            p = Paths(fast=fast)
            assert route.answer(req(mode), p.fast, p.loop) is p._fast and p.called == ["fast"]
    # the pipeline's own entry: off needs no loop, never builds one, and returns the pipeline's answer
    import utils.orchestration.main as M
    from utils.agent.contracts import envelope_from_synthesis

    answer = {"headline": "Oslo.", "claims": [{"text": "p1 lives in Oslo.", "citations": [
        {"primary_id": "c1", "source": "toy"}]}], "abstentions": []}

    class Run:
        status, evidence = "ok", None

        def __init__(self) -> None:
            self.answer = answer

    seen: list[tuple[str, dict[str, Any]]] = []
    monkeypatch.setattr(M, "run_pipeline", lambda q, **kw: seen.append((q, kw)) or Run())
    got = M.answer_request(req("thorough"), use_llm=False)
    want = envelope_from_synthesis(answer, "x")
    assert seen == [("Which cities does p1 live in?", {"use_llm": False})]
    assert got.comparable() | {"run_id": None} == want.comparable() | {"run_id": None} and got.path == "fast"
    monkeypatch.setenv(route.SWITCH, "1")
    with pytest.raises(ValueError):
        M.answer_request(req("auto"))
    # on, a request in mode fast needs no loop
    assert M.answer_request(req("fast"), use_llm=False).path == "fast"


def test_loop_is_the_default(monkeypatch):
    """D-043: unset means on, and mode auto goes to the loop without the fast path being run."""
    monkeypatch.delenv(route.SWITCH, raising=False)
    assert route.loop_on() is True and route.fast_first() is False
    for fast in ("answered", "insufficient"):
        p = Paths(fast=fast)
        assert route.answer(req("auto"), p.fast, p.loop) is p._loop and p.called == ["loop"]
    p = Paths(fast="answered")
    assert route.answer(req("fast"), p.fast, p.loop) is p._fast and p.called == ["fast"]


def test_mode_picks_the_path(monkeypatch):
    monkeypatch.setenv(route.SWITCH, "1")
    p = Paths(fast="insufficient")
    assert route.answer(req("fast"), p.fast, p.loop) is p._fast and p.called == ["fast"]
    p = Paths(fast="answered")
    assert route.answer(req("thorough"), p.fast, p.loop) is p._loop and p.called == ["loop"]
    p = Paths(fast="insufficient")
    assert route.answer(req("auto"), p.fast, p.loop) is p._loop and p.called == ["loop"]
    monkeypatch.setenv(route.SWITCH, "fallback")       # the route as first built: the fast path first
    p = Paths(fast="insufficient")
    assert route.answer(req("auto"), p.fast, p.loop) is p._loop and p.called == ["fast", "loop"]
    p = Paths(fast="answered")
    assert route.answer(req("thorough"), p.fast, p.loop) is p._loop and p.called == ["loop"]
    for off in ("0", "off", "no", "false"):
        monkeypatch.setenv(route.SWITCH, off)
        assert route.loop_on() is False
    for on in ("", "1", "true", "ON", "yes", "fallback"):
        monkeypatch.setenv(route.SWITCH, on)
        assert route.loop_on() is True


def test_fast_answer_stands(monkeypatch):
    monkeypatch.setenv(route.SWITCH, "fallback")
    p = Paths(fast="answered")
    assert route.answer(req("auto"), p.fast, p.loop) is p._fast and p.called == ["fast"]
    partial = AnswerEnvelope(run_id="r", status="partial", path="fast", answer=Answer(text="some"))
    assert route.answered(partial) and not route.answered(_env("insufficient", "fast"))


def test_envelope_names_its_path(monkeypatch, tmp_path):
    monkeypatch.setenv(route.SWITCH, "1")
    p = Paths(fast="insufficient")
    assert route.answer(req("auto"), p.fast, p.loop).path == "loop"
    assert route.answer(req("fast"), p.fast, p.loop).path == "fast"
    # and the real loop writes "loop" on every exit it makes
    with RunLog(tmp_path / "r.sqlite", commit="c") as log:
        rid = L.start(log, req())
        handles = HandleStore(tmp_path / "r.sqlite", rid)
        session, _ = open_session(catalog_for(TT.CARD), TT.MemoryBackend(), handles, name_dataset="")
        steps = [[("expand", {"from": ["p1"], "relation": "livesIn", "direction": "out"})],
                 [("finish", {"answer": "Oslo.", "handles": ["set:1"]})]]
        env = L.drive(log, rid, ScriptedModel(steps), session)
        handles.close()
    assert env.status == "answered" and env.path == "loop"


def test_lookup_follows_the_ladder_switch(monkeypatch, tmp_path):
    from utils.agent.tools import Tools
    from utils.specialists.schema import namesearch as ns

    monkeypatch.setattr(Tools, "_resolve_by_ladder", lambda self, text, label: {"ok": True, "via": "ladder"})
    monkeypatch.setattr(ns, "exact_name_matches", lambda *a, **kw: [])
    monkeypatch.setattr(ns, "resolve_in", lambda *a, **kw: None)
    monkeypatch.setattr(ns, "search_in", lambda *a, **kw: [])
    seen: dict[str, Any] = {}
    for name, value in (("today", "0"), ("ladder", "1")):
        monkeypatch.setenv("ARIADNE_GROUND_LADDER", value)
        path = tmp_path / f"{name}.sqlite"
        with RunLog(path, commit="c") as log:
            rid = L.start(log, req())
            handles = HandleStore(path, rid)
            session, _ = open_session(catalog_for(TT.CARD), TT.MemoryBackend(), handles, name_dataset="")
            L.drive(log, rid, ScriptedModel([[("resolve_entity", {"text": "Ann"})], "stop"]), session)
            result = [e.payload["content"] for e in log.events(rid) if e.type == "tool_result"][0]
            seen[name] = (result, session.system, session.prompt_hash, sorted(session.box.tools))
            handles.close()
    assert seen["ladder"][0] == {"ok": True, "via": "ladder"}
    assert seen["today"][0].get("via") is None and seen["today"][0]["code"] == "empty"
    # nothing else in the loop depends on the switch: the same prompt, the same tools
    assert seen["today"][1:] == seen["ladder"][1:]


# --------------------------------------------------------------------------- #
# R6: two graphs and a declared key
# --------------------------------------------------------------------------- #

LIB_CARD = {"name": "lib",
            "entities": [{"label": "Shelf", "key": "name", "properties": {"name": "str", "shelf_code": "str", "room": "str"}},
                         {"label": "Book", "key": "name", "properties": {"name": "str"}}],
            "relations": [{"label": "holds", "subj_label": "Shelf", "obj_label": "Book", "properties": {}}]}

#: toy's Person.code is "7" or "8"; lib writes the same key as "S7", "S8" on a Shelf of the east room.
KEY = JoinKey(name="person-shelf-code", description="a person's code is their shelf's code",
              endpoints=(JoinKeyEndpoint(dataset="toy", labels=("Person",), property="code"),
                         JoinKeyEndpoint(dataset="lib", labels=("Shelf",), property="shelf_code", prefix="S",
                                         where=(("room", "east"),))))


def _lib_backend() -> Any:
    spec = importlib.util.spec_from_file_location("ariadne_test_lib_graph", TT.__file__)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    mod.NODES = {"s7": ("Shelf", "Seven"), "s8": ("Shelf", "Eight"), "w8": ("Shelf", "West eight"),
                 "b1": ("Book", "Atlas"), "b2": ("Book", "Fables"), "b3": ("Book", "Maps")}
    mod.PROPS = {"s7": {"name": "Seven", "shelf_code": "S7", "room": "east"},
                 "s8": {"name": "Eight", "shelf_code": "S8", "room": "east"},
                 "w8": {"name": "West eight", "shelf_code": "S8", "room": "west"},
                 "b1": {"name": "Atlas"}, "b2": {"name": "Fables"}, "b3": {"name": "Maps"}}
    mod.EDGES = [("s7", "holds", "b1"), ("s8", "holds", "b2"), ("w8", "holds", "b3")]
    return mod.MemoryBackend()


@pytest.fixture
def two(tmp_path):
    opened: list[Any] = []
    n = [0]

    def go(steps, keys=(KEY,)):
        n[0] += 1
        path = tmp_path / f"g{n[0]}.sqlite"
        log = RunLog(path, commit="c")
        request = AgentRequest(question="Which books are on the shelves of the people of c1?", graph=["toy", "lib"],
                               budget=Budget(steps=10, seconds=60))
        rid = L.start(log, request)
        between = lambda a, b: [k for k in keys if k.endpoint_for(a) and k.endpoint_for(b) and a != b]  # noqa: E731
        session, graphs, close = open_graphs_session(
            {"toy": catalog_for(TT.CARD), "lib": catalog_for(LIB_CARD)},
            {"toy": TT.MemoryBackend(), "lib": _lib_backend()}, path, rid, keys_between=between,
            name_datasets={"toy": "", "lib": ""}, parallel=1)
        opened.extend([log, close])
        env = L.drive(log, rid, ScriptedModel(steps), session)
        results = [e.payload for e in log.events(rid) if e.type == "tool_result"]
        return env, results, session

    yield go
    for o in opened:
        o() if callable(o) else o.close()


PEOPLE = [("expand", {"graph": "toy", "from": ["c1"], "relation": "livesIn", "direction": "in"})]      # set:1: p1, p3
JOIN = [("join", {"set": "set:1", "to_graph": "lib"})]                                                # set:2: s7, s8
BOOKS = [("expand", {"graph": "lib", "from": "set:2", "relation": "holds", "direction": "out"})]      # set:3: b1, b2


def test_join_carries_a_set_by_a_declared_key(two):
    env, results, session = two([PEOPLE, JOIN, BOOKS, [("finish", {"answer": "These books.", "handles": ["set:3"]})]])
    joined = results[1]["content"]
    # p1 has code 7 and p3 code 8; lib writes them S7 and S8; the west-room shelf with S8 does not carry the key
    assert joined["ok"] and joined["graph"] == "lib" and joined["key"] == "person-shelf-code"
    assert (joined["total"], joined["matched"], joined["of"], joined["kind"]) == (2, 2, 2, "Shelf")
    assert env.status == "answered" and env.answer.sets[0].ids == ["b1", "b2"] and env.answer.sets[0].kind == "Book"
    assert "- b1 Atlas" in env.answer.text and "- b2 Fables" in env.answer.text      # named by lib's own store
    assert "Every call names the graph it reads" in session.system and "Graph toy." in session.system
    # a set stays in its graph: using toy's set in lib is refused, and the fix says how to carry it
    env2, results2, _ = two([PEOPLE, [("expand", {"graph": "lib", "from": "set:1", "relation": "holds"})], "stop"])
    wrong = results2[1]["content"]
    assert E.is_refusal(wrong) and "set of graph 'toy'" in wrong["detail"] and "join(set='set:1'" in wrong["fix"]
    # every call names its graph
    env3, results3, _ = two([[("expand", {"from": ["c1"], "relation": "livesIn", "direction": "in"})], "stop"])
    assert E.is_refusal(results3[0]["content"]) and results3[0]["content"]["problems"][0]["options"] == ["toy", "lib"]


def test_join_without_a_key_is_refused(two):
    env, results, _ = two([PEOPLE, JOIN, "stop"], keys=())
    refused = results[1]["content"]
    assert E.is_refusal(refused) and refused["code"] == "not_in_card"
    assert "no declared key joins 'toy' and 'lib'" in refused["detail"] and "not_expressible" in refused["fix"]
    # members that do not carry the key: the fix says what to expand to first
    cities = [("expand", {"graph": "toy", "from": ["p1"], "relation": "livesIn", "direction": "out"})]
    env2, results2, _ = two([cities, JOIN, "stop"])
    no_key = results2[1]["content"]
    assert no_key["code"] == "empty" and no_key["reason"] == "no_key_on_members" and "Person" in no_key["fix"]


def test_ladder_is_the_loops_default_and_not_the_pipelines(monkeypatch):
    """D-043: unset, the loop's tool set uses the ladder and every other caller's uses today's look-up."""
    from utils.specialists.resolve import ladder

    monkeypatch.delenv("ARIADNE_GROUND_LADDER", raising=False)
    assert ladder.loop_ladder_on() is True and ladder.ladder_on() is False
    for value, want in (("1", (True, True)), ("0", (False, False)), ("off", (False, False))):
        monkeypatch.setenv("ARIADNE_GROUND_LADDER", value)
        assert (ladder.loop_ladder_on(), ladder.ladder_on()) == want
    monkeypatch.delenv("ARIADNE_GROUND_LADDER", raising=False)
    import inspect

    from utils.agent.agent import open_session as _open
    from utils.agent.tools import Tools

    assert Tools(catalog_for(TT.CARD), None, None).for_loop is False       # the typed planner's construction
    assert inspect.signature(Tools.__init__).parameters["for_loop"].default is False
    assert "for_loop=True" in inspect.getsource(_open)                     # the loop's
