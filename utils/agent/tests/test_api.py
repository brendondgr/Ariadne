"""The Python interface (utils/agent/api.py): a scripted model and an in-memory graph, then the live stores."""

from __future__ import annotations

import multiprocessing as mp
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

import pytest

from utils.agent import agent as agent_module
from utils.agent import clarify as C
from utils.agent import api as A
from utils.agent.catalog import catalog_for
from utils.agent.contracts import AgentRequest, AnswerEnvelope, Budget, Caller
from utils.agent.log import RunLog
from utils.agent.tests import test_readings as TR
from utils.agent.tests import test_tools as TT
from utils.agent.tests.scripted import ScriptedModel

Q = "Which cities does p1 live in?"
LIVES = [[("expand", {"from": ["p1"], "relation": "livesIn", "direction": "out"})],
         [("finish", {"answer": "p1 lives in one city.", "handles": ["set:1"]})]]
#: One script per way a run can end without a pause.
ENDINGS = {
    "answered": LIVES,
    "insufficient": [[("expand", {"from": ["p4"], "relation": "livesIn", "direction": "out"})],
                     [("finish", {"answer": "The graph holds no city for p4.", "handles": []})]],
    "not_expressible": [[("not_expressible", {"part": "the average age", "needs": "an average"})]],
}


class Broken:
    served_model = "broken/0"

    def __call__(self, messages, tools):
        raise ConnectionError("the server went away")


@pytest.fixture(autouse=True)
def in_memory(monkeypatch):
    monkeypatch.setattr(agent_module, "backend_for", lambda catalog, client: client)
    monkeypatch.setattr(A, "backend_for", lambda catalog, client: client)


def make(tmp_path, steps=None, model=None, graphs=("toy",)):
    return A.Ariadne({g: catalog_for(TT.CARD) for g in graphs}, {g: TT.MemoryBackend() for g in graphs},
                     model=model or ScriptedModel(steps or LIVES), log_path=tmp_path / "runs.sqlite")


def same(a: AnswerEnvelope, b: AnswerEnvelope) -> bool:
    return a.comparable() | {"run_id": None} == b.comparable() | {"run_id": None}


@pytest.mark.parametrize("status", ENDINGS)
def test_the_envelope_is_the_one_a_direct_call_gives(tmp_path, status):
    budget = Budget(steps=16, seconds=600)
    direct = agent_module.ask(AgentRequest(question=Q, graph="toy", budget=budget), ScriptedModel(ENDINGS[status]),
                              {"toy": catalog_for(TT.CARD)}, {"toy": TT.MemoryBackend()}, tmp_path / "direct.sqlite")
    with make(tmp_path, ENDINGS[status]) as ariadne:
        env = ariadne.ask(Q)
        assert env.status == status and same(env, direct)
        assert ariadne.envelope(env.run_id) == env
    if status == "answered":
        assert env.answer.sets[0].ids == ["c1"]


def kitchen(tmp_path, monkeypatch, steps):
    TR.kitchen(monkeypatch)
    return A.Ariadne({"kitchen": TR.CAT}, {"kitchen": TT.MemoryBackend()}, model=ScriptedModel(steps),
                     log_path=tmp_path / "runs.sqlite")


def test_a_shared_name_gives_one_list_per_entry(tmp_path, monkeypatch):
    ariadne = kitchen(tmp_path, monkeypatch, TR.MINT)
    env = ariadne.ask(TR.Q)
    (i,) = env.interpretations
    assert env.status == "answered" and (i.name, i.by, i.chosen) == ("Garden Mint", "every", None)
    assert TR.lists(env) == {"HB1": [["DS1"]], "HB2": [["DS2", "DS3"]]}
    assert [r.label for r in i.others] == ["Garden Mint (HB1)", "Garden Mint (HB2)"]
    assert all(r.label in env.answer.text for r in i.others) and ariadne.envelope(env.run_id) == env


def test_above_four_entries_there_is_no_answer_but_each_is_named(tmp_path, monkeypatch):
    five = [f"HC{i}" for i in range(1, 6)]
    env = kitchen(tmp_path, monkeypatch, [TR.look("Many Basil"), TR.dishes(*five), TR.finish("set:1")]).ask(TR.BASIL)
    assert env.status == "insufficient" and env.answer is None and "5 entries" in env.reason
    assert [(a.id, a.label) for a in env.alternatives] == [(i, f"Many Basil ({i})") for i in five]
    assert all(a.set.ids for a in env.alternatives)


# -- a question back ---------------------------------------------------------- #

FIVE = [TR.look("Many Basil"), TR.dishes(*[f"HC{i}" for i in range(1, 6)]), TR.finish("set:1")]
PICK = [{"question": 0, "choice": "Many Basil (HC4)"}]


def test_a_run_that_asks_back_is_answered_and_carried_on(tmp_path, monkeypatch):
    ariadne = kitchen(tmp_path, monkeypatch, FIVE)
    asked = ariadne.ask(TR.BASIL, interactive=True)
    assert asked.status == "needs_clarification" and asked.clarification.resume == asked.run_id
    assert ariadne.waiting(asked.run_id) == asked.clarification and ariadne.envelope(asked.run_id) == asked
    # another process would open the log like this
    again = kitchen(tmp_path, monkeypatch, FIVE)
    env = again.resume(asked.run_id, PICK)
    assert env.status == "answered" and env.run_id == asked.run_id and env.answer.sets[0].ids == ["DS1", "DS2", "DS4"]
    assert env.interpretations[0].by == "caller" and again.waiting(asked.run_id) is None
    # the same through Step 12's own functions
    req = AgentRequest(question=TR.BASIL, graph="kitchen", interactive=True)
    args = (ScriptedModel(FIVE), {"kitchen": TR.CAT}, {"kitchen": TT.MemoryBackend()}, tmp_path / "direct.sqlite")
    first = agent_module.ask(req, *args)
    with RunLog(args[3]) as log:
        C.accept(log, first.run_id, PICK)
    direct = agent_module.ask(req, *args, run_id=first.run_id)
    assert same(asked.model_copy(update={"clarification": None, "status": "error", "reason": "x"}),
                first.model_copy(update={"clarification": None, "status": "error", "reason": "x"}))
    assert same(env, direct) and not list(tmp_path.glob("*.locks/*"))


def test_each_wrong_answer_has_its_own_error_and_changes_nothing(tmp_path, monkeypatch):
    ariadne = kitchen(tmp_path, monkeypatch, FIVE)
    rid = ariadne.ask(TR.BASIL, interactive=True).run_id
    for bad in ([], [{"question": 0, "choice": "Basil"}], [{"question": 1, "choice": "x"}], [{"question": 0}], PICK * 2, "HC4", PICK[0]):
        with pytest.raises(A.InvalidRequest):
            ariadne.resume(rid, bad)
        assert ariadne.waiting(rid) is not None
    with pytest.raises(A.InvalidRequest, match="waiting for an answer"):
        ariadne.resume(rid)
    for call in (ariadne.resume, ariadne.waiting):
        with pytest.raises(A.RunNotFound):
            call("r_none")
    env = ariadne.resume(rid, [{"question": 0, "all": True}])
    assert env.status == "answered" and len(env.answer.sets) == 5
    with pytest.raises(A.AlreadyAnswered):
        ariadne.resume(rid, PICK)
    assert ariadne.resume(rid) == env                                    # asking how it ended is always allowed
    done = make(tmp_path / "other")
    with pytest.raises(A.RunNotWaiting):
        done.resume(done.ask(Q).run_id, PICK)


def test_a_model_that_is_down_leaves_the_run_waiting(tmp_path, monkeypatch):
    ariadne = kitchen(tmp_path, monkeypatch, FIVE)
    rid = ariadne.ask(TR.BASIL, interactive=True).run_id

    def down(self):
        raise A.ModelUnavailable("down")

    with monkeypatch.context() as m:
        m.setattr(A.Ariadne, "_connected_model", down)
        with pytest.raises(A.ModelUnavailable):
            ariadne.resume(rid, PICK)
    assert ariadne.waiting(rid) is not None and ariadne.resume(rid, PICK).status == "answered"


def test_a_run_cut_off_after_its_answer_is_carried_on_without_one(tmp_path, monkeypatch):
    ariadne = kitchen(tmp_path, monkeypatch, FIVE)
    rid = ariadne.ask(TR.BASIL, interactive=True).run_id
    with monkeypatch.context() as m:
        m.setattr(A, "run_question", lambda *a, **k: (_ for _ in ()).throw(KeyboardInterrupt()))
        with pytest.raises(KeyboardInterrupt):
            ariadne.resume(rid, PICK)
    with pytest.raises(A.AlreadyAnswered):
        ariadne.resume(rid, PICK)
    env = ariadne.resume(rid)
    assert env.status == "answered" and env.interpretations[0].chosen.id == "HC4"


def test_a_run_being_carried_on_is_busy_until_its_driver_is_gone(tmp_path, monkeypatch):
    ariadne = kitchen(tmp_path, monkeypatch, FIVE)
    rid = ariadne.ask(TR.BASIL, interactive=True).run_id

    def hold(ready):
        with ariadne._driving(rid):
            ready.set()
            mp.Event().wait()

    ctx = mp.get_context("fork")
    ready = ctx.Event()
    other = ctx.Process(target=hold, args=(ready,), daemon=True)
    other.start()
    assert ready.wait(20)
    with pytest.raises(A.RunBusy):
        ariadne.resume(rid, PICK)
    other.kill()                                                         # its lock goes with it
    other.join(20)
    assert ariadne.resume(rid, PICK).status == "answered"


def test_of_two_processes_that_answer_at_once_one_carries_on(tmp_path, monkeypatch):
    ariadne = kitchen(tmp_path, monkeypatch, FIVE)
    rids = [ariadne.ask(TR.BASIL, interactive=True).run_id for _ in range(100)]
    ctx = mp.get_context("fork")
    gate, out = ctx.Barrier(2), ctx.Queue()

    def answer():
        got = []
        for rid in rids:
            gate.wait(30)
            try:
                got.append(ariadne.resume(rid, PICK).status)
            except (A.RunBusy, A.AlreadyAnswered) as exc:
                got.append(type(exc).__name__)
        out.put(got)

    both = [ctx.Process(target=answer) for _ in range(2)]
    for p in both:
        p.start()
    a, b = out.get(timeout=120), out.get(timeout=120)
    for p in both:
        p.join(20)
    assert all(sorted((x, y))[1] == "answered" and sorted((x, y))[0] in ("AlreadyAnswered", "RunBusy") for x, y in zip(a, b, strict=True))
    with RunLog(tmp_path / "runs.sqlite") as log:
        assert all(sum(e.type == "envelope" for e in log.events(r)) == 2 for r in rids)


def test_an_answer_resting_on_a_cut_set_is_partial(tmp_path):
    class Cut(TT.MemoryBackend):
        def stream(self, spec, ceiling):
            return super().stream(spec, ceiling)[0], False

        def count(self, spec):
            return 5

    ariadne = A.Ariadne({"toy": catalog_for(TT.CARD)}, {"toy": Cut()}, model=ScriptedModel(LIVES),
                        log_path=tmp_path / "runs.sqlite")
    env = ariadne.ask(Q)
    assert env.status == "partial" and env.answer.sets[0].complete is False


def test_a_failing_model_is_an_envelope_not_an_exception(tmp_path):
    env = make(tmp_path, model=Broken()).ask(Q)
    assert env.status == "error" and "went away" in env.reason


def test_a_question_gets_the_measured_budget_unless_told_otherwise(tmp_path):
    ariadne = make(tmp_path)

    def budget(env):
        with RunLog(tmp_path / "runs.sqlite") as log:
            return log.request(env.run_id).budget

    assert budget(ariadne.ask(Q)) == Budget(steps=16, seconds=600)
    assert budget(ariadne.ask(AgentRequest(question=Q, graph="toy"))) == Budget(steps=16, seconds=600)
    assert budget(ariadne.ask(Q, budget=Budget(steps=3))) == Budget(steps=3)
    assert budget(ariadne.ask(AgentRequest(question=Q, graph="toy", budget=Budget(steps=4)))) == Budget(steps=4)


def test_mistakes_in_the_call_are_raised_before_anything_runs(tmp_path):
    model = ScriptedModel(LIVES)
    ariadne = make(tmp_path, model=model, graphs=("toy", "other"))
    with pytest.raises(A.UnknownGraph, match="toy, other"):
        ariadne.ask(Q, "nowhere")
    for kw in ({}, {"graph": []}, {"graph": ["toy", "toy"]}):
        with pytest.raises(A.InvalidRequest):
            ariadne.ask(Q, **kw)
    for question in ("", "   ", AgentRequest(question=Q, graph="toy", mode="fast")):
        with pytest.raises(A.InvalidRequest):
            ariadne.ask(question, *([] if isinstance(question, AgentRequest) else ["toy"]))
    with pytest.raises(A.InvalidRequest, match="not both"):
        ariadne.ask(AgentRequest(question=Q, graph="toy"), "toy")
    with pytest.raises(A.RunNotFound):
        ariadne.envelope("r_none")
    ariadne.close()
    with pytest.raises(A.InvalidRequest, match="closed"):
        ariadne.ask(Q, "toy")
    assert model.calls == 0


def test_a_run_without_an_envelope_says_so(tmp_path):
    ariadne = make(tmp_path)
    with RunLog(tmp_path / "runs.sqlite") as log:
        rid = log.create_run(AgentRequest(question=Q, graph="toy"))
    with pytest.raises(A.RunNotFinished):
        ariadne.envelope(rid)


def test_a_model_or_a_store_that_is_down_is_raised(tmp_path, monkeypatch):
    from utils.llm import registry

    def refuse(spec, **kw):
        raise registry.IdentityMismatch("another model answered")

    monkeypatch.setattr(registry, "require_identity", refuse)
    ariadne = A.Ariadne({"toy": catalog_for(TT.CARD)}, {"toy": TT.MemoryBackend()}, log_path=tmp_path / "r.sqlite")
    assert ariadne.workspace("toy").call("describe", {"target": "Person"})["ok"]          # needs no model
    with pytest.raises(A.ModelUnavailable, match="another model"):
        ariadne.ask(Q)
    with pytest.raises(A.InvalidRequest, match="no model"):
        A.Ariadne({"toy": catalog_for(TT.CARD)}, {"toy": 1}, model="nobody", log_path=tmp_path / "r.sqlite").ask(Q)
    monkeypatch.setenv("NEO4J_URI", "bolt://127.0.0.1:1")
    monkeypatch.setenv("NEO4J_USER", "x")
    monkeypatch.setenv("NEO4J_PASSWORD", "x")
    with pytest.raises(A.StoreUnavailable, match="does not answer"):
        A._connect("attack", "neo4j")
    monkeypatch.delenv("NEO4J_URI")
    with pytest.raises(A.StoreUnavailable, match="NEO4J_URI"):
        A._connect("attack", "neo4j")


@pytest.mark.parametrize("backend, shared, own", [("neo4j", "NEO4J_URI", "bolt://127.0.0.1:2"),
                                                  ("gremlin", "GREMLIN_URI", "ws://127.0.0.1:2/gremlin")])
def test_a_graph_with_a_store_of_its_own_is_opened_there(monkeypatch: pytest.MonkeyPatch, backend: str, shared: str, own: str) -> None:
    """Else a second graph on one kind of database would be answered from the first graph's store."""
    from gremlin_python.driver import client as gremlin
    from neo4j import GraphDatabase

    opened: list[str] = []

    def record(uri: str, *a: Any, **k: Any) -> Any:
        opened.append(uri)
        raise KeyError("stop")          # nothing is contacted

    monkeypatch.setattr(GraphDatabase, "driver", record)
    monkeypatch.setattr(gremlin, "Client", record)
    monkeypatch.setenv("NEO4J_USER", "neo4j")
    monkeypatch.setenv("NEO4J_PASSWORD", "x")
    monkeypatch.setenv(shared, "bolt://127.0.0.1:1")
    monkeypatch.setenv("ARIADNE_ENDPOINT_MY_GRAPH_2", own)
    for graph in ("my-graph-2", "attack"):
        with pytest.raises(A.StoreUnavailable):
            A._connect(graph, backend)
    assert opened == [own, "bolt://127.0.0.1:1"]
    monkeypatch.delenv(shared)          # its own address is enough
    with pytest.raises(A.StoreUnavailable, match="stop"):
        A._connect("my-graph-2", backend)
    assert opened[2:] == [own]


def test_every_error_is_an_ariadne_error():
    for name in A.__all__:
        obj = getattr(A, name)
        if isinstance(obj, type) and issubclass(obj, Exception):
            assert issubclass(obj, A.AriadneError)


def test_eight_questions_at_once_keep_their_sets_apart(tmp_path):
    ariadne = make(tmp_path)
    with ThreadPoolExecutor(8) as pool:
        envs = list(pool.map(lambda i: ariadne.ask(Q, caller=Caller(kind="agent", id=str(i))), range(8)))
    assert len({e.run_id for e in envs}) == 8
    assert all(e.status == "answered" and [s.handle for s in e.answer.sets] == ["set:1"] for e in envs)
    assert all(same(e, envs[0]) for e in envs)


def test_graphs_lists_what_can_be_asked_about(tmp_path):
    (info,) = make(tmp_path).graphs()
    assert info.key == "toy" and "City" in info.labels and "livesIn" in info.relations


def test_a_workspace_offers_the_tools_that_only_look(tmp_path):
    ws = make(tmp_path).workspace("toy")
    names = {t["name"] for t in ws.tools()}
    assert names == set(A.WORKSPACE_TOOLS) and not names & {"finish", "ask_caller", "not_expressible", "rank"}
    for bad in ("finish", "drop_everything"):
        out = ws.call(bad)
        assert out["ok"] is False and "expand" in out["fix"]
    assert ws.call("expand", {"from": ["p1"], "relation": "nope"})["ok"] is False


def test_a_workspace_keeps_its_sets_and_only_its_own(tmp_path):
    ariadne = make(tmp_path, graphs=("toy", "other"))
    ws = ariadne.workspace("toy")
    first = ws.call("expand", {"from": ["p1"], "relation": "livesIn", "direction": "out"})
    assert first["handle"] == "set:1"
    again = ws.call("expand", {"from": ["p1"], "relation": "livesIn", "direction": "out"})
    assert again["ok"] is True                                      # a caller may ask twice
    ws.close()
    back = ariadne.workspace("toy", ws.id)
    assert back.call("count", {"set": "set:1"})["total"] == 1
    assert ariadne.workspace("toy").call("count", {"set": "set:1"})["ok"] is False
    with pytest.raises(A.RunNotFound):
        ariadne.workspace("toy", "w_none")
    with pytest.raises(A.InvalidRequest, match="toy"):
        ariadne.workspace("other", ws.id)


def test_members_pages_through_the_whole_set(tmp_path):
    ws = make(tmp_path).workspace("toy")
    ids = [f"n{i:04d}" for i in range(257)]
    handle = ws._handles.put("Person", ids).handle
    for size in (1, 50, 257, 1000):
        got, after, pages = [], None, 0
        while True:
            page = ws.members(handle, after, size)
            got += page["ids"]
            pages += 1
            after = page["next"]
            if after is None:
                break
        assert got == ids and page["total"] == 257 and pages == -(-257 // size)
    empty = ws._handles.put("Person", []).handle
    assert ws.members(empty)["ids"] == [] and ws.members(empty)["next"] is None
    for bad in (("set:99",), ("p1",), (handle, None, 0), (handle, None, 1001)):
        with pytest.raises(A.InvalidRequest):
            ws.members(*bad)


def test_a_store_that_fails_mid_call_is_named(tmp_path, monkeypatch):
    ws = make(tmp_path).workspace("toy")

    def gone(*a, **k):
        raise ConnectionResetError("gone")

    monkeypatch.setattr(ws._tools.backend, "anchors_found", gone)
    with pytest.raises(A.StoreUnavailable, match="describe"):
        ws.call("describe", {"target": "p1"})


# --------------------------------------------------------------------------- #
# The live stores, read only, with a scripted model
# --------------------------------------------------------------------------- #

LIVE = {"attack": ("G0016", "Which entry is G0016?"), "capec": ("CAPEC-66", "Which entry is CAPEC-66?")}


@pytest.mark.live
@pytest.mark.parametrize("graph", LIVE)
def test_one_question_on_each_live_graph(tmp_path, monkeypatch, graph):
    monkeypatch.undo()                                              # the real stores, not the in-memory one
    if not (Path(A.REPO) / "data" / "source_cards" / f"{graph}.json").exists():
        pytest.skip("no card here")
    written, question = LIVE[graph]
    script = ScriptedModel([[("resolve_entity", {"text": written})],
                            [("finish", {"answer": f"It is {written}.", "handles": ["set:1"]})]])
    try:
        ariadne = A.Ariadne.open([graph], model=script, log_path=tmp_path / "live.sqlite")
    except A.StoreUnavailable as exc:
        pytest.skip(str(exc))
    with ariadne:
        env = ariadne.ask(question)
        assert env.status == "answered" and env.answer.sets[0].total == 1, env
        assert AnswerEnvelope.model_validate(env.model_dump(mode="json")) == env
