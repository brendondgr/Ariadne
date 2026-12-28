"""Agent turns in a thread: ask, wait, answer, switch, reload, restart (Era 2 Step 12, Phase C).

The invented kitchen graph of the loop's own tests, a scripted model, real thread and run files.
"""

from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient

from api.main import app
from api.services import agent as agent_service
from api.services import conversations as convo_service
from utils.agent import service as V
from utils.agent.tests import test_tools as TT
from utils.agent.tests.test_readings import CAT, MINT, Model, Q, graph  # noqa: F401 - graph is the fixture
from utils.conversation.store import ConversationStore

client = TestClient(app)


class NoModel:
    served_model = "none"

    def __call__(self, *a):
        raise AssertionError("no model call is expected here")


@pytest.fixture
def boot(tmp_path, monkeypatch):
    """Start the service over the same files, as a restart would."""
    monkeypatch.setattr("utils.agent.agent.backend_for", lambda catalog, c: c)
    monkeypatch.setattr(V, "backend_for", lambda catalog, c: c)
    monkeypatch.setattr(agent_service, "POLL_S", 0.01)

    def start(steps=None):
        runs = V.Runs(tmp_path / "runs.sqlite", model=Model(steps) if steps else NoModel(), catalogs={"kitchen": CAT},
                      clients={"kitchen": TT.MemoryBackend()}, max_lists=start.lists)
        monkeypatch.setattr(agent_service, "_runs", runs)
        monkeypatch.setattr(convo_service, "_store", ConversationStore(tmp_path / "threads.sqlite3"))
        return runs
    start.lists = V.MAX_LISTS
    return start


@pytest.fixture
def one_list(boot):
    """The limit lowered to one, so that two entries are already too many to show together (A7)."""
    boot.lists = 1


asks = pytest.mark.usefixtures("one_list")


def post(path, **body):
    r = client.post(path, json=body)
    assert r.status_code == 200, r.text
    out = []
    for frame in r.text.strip().split("\n\n"):
        if not frame.startswith(":"):
            head, _, data = frame.partition("\n")
            out.append((head.removeprefix("event: "), json.loads(data.removeprefix("data: "))))
    return out


def ask(cid, question=Q):
    return post("/api/conversation-query", question=question, conversation_id=cid, agent=True, graph="kitchen")


def thread():
    return client.post("/api/conversations", json={}).json()["id"]


def shown(cid):
    turns = client.get(f"/api/conversations/{cid}").json()["turns"]
    return [t["payload"]["events"][0]["data"] for t in turns if t["role"] == "assistant"]


@asks
def test_ask_reload_restart_answer_finishes_the_same_run(boot):
    boot(MINT)
    cid = thread()
    events = ask(cid)
    assert [n for n, _ in events][-2:] == ["conversation", "done"]
    snap = [d for n, d in events if n == "agent"][-1]
    assert snap["state"] == "waiting" and [o["id"] for o in snap["clarification"]["questions"][0]["options"]] == ["HB2", "HB1"]
    assert shown(cid) == [snap]                                         # a reload shows the same card
    boot()                                                              # a restart, and no model from here on
    assert shown(cid) == [snap]
    events = post("/api/agent/answer", conversation_id=cid, run_id=snap["run_id"], answers=[{"question": 0, "text": "HB1"}])
    last = [d for n, d in events if n == "agent"][-1]
    assert (last["run_id"], last["state"]) == (snap["run_id"], "done")
    assert last["envelope"]["answer"]["sets"][0]["ids"] == ["DS1"] and last["told"][0]["id"] == "HB1"
    assert events[-1] == ("done", {"status": "answered", "exit_code": 0})
    assert shown(cid) == [last] and last["clarification"] == snap["clarification"]


def test_a_second_answer_shows_the_first_ones_result(boot):
    boot(MINT)
    cid = thread()
    rid = ask(cid)[-3][1]["run_id"]
    first = post("/api/agent/answer", conversation_id=cid, run_id=rid, answers=[{"question": 0, "text": "HB1"}])
    second = post("/api/agent/answer", conversation_id=cid, run_id=rid, answers=[{"question": 0, "text": "HB2"}])
    assert second[-3:] == first[-3:]


@asks
def test_a_bad_answer_keeps_the_question_open(boot):
    boot(MINT)
    cid = thread()
    rid = ask(cid)[-3][1]["run_id"]
    [(name, data)] = post("/api/agent/answer", conversation_id=cid, run_id=rid, answers=[{"question": 0, "choice": "Basil"}])
    assert name == "error" and "not recorded" in data["message"]
    assert shown(cid)[0]["state"] == "waiting"


@asks
def test_an_interrupted_run_is_carried_on(boot):
    runs = boot(MINT)
    cid = thread()
    rid = runs.start(Q, "kitchen", interactive=True)                    # stored, and stopped before its first step
    agent_service._turn(convo_service.get_store(), cid, Q, rid)
    assert shown(cid)[0]["state"] == "running"
    assert post("/api/agent/answer", conversation_id=cid, run_id=rid)[-3][1]["state"] == "waiting"
    runs.accept(rid, [{"question": 0, "all": True}])                    # answered, and stopped again
    assert shown(cid)[0]["state"] == "running"
    boot()
    assert post("/api/agent/answer", conversation_id=cid, run_id=rid)[-3][1]["state"] == "done"


def test_switching_adds_a_turn_and_changes_none(boot):
    boot(MINT)
    cid = thread()
    ask(cid, "Which dishes does HB1 Garden Mint season?")
    before = shown(cid)
    boot()
    events = post("/api/agent/switch", conversation_id=cid, run_id=before[0]["run_id"], reading="HB2")
    assert events[0][1]["envelope"]["answer"]["sets"][0]["ids"] == ["DS2", "DS3"]
    after = shown(cid)
    assert after[:1] == before and after[1]["envelope"]["interpretations"][0]["chosen"]["id"] == "HB2"
    turns = client.get(f"/api/conversations/{cid}").json()["turns"]
    assert turns[2]["question"] == "Show Garden Mint (HB2) instead"
    assert post("/api/agent/switch", conversation_id=cid, run_id=before[0]["run_id"], reading="HB9")[0][0] == "error"
    assert len(shown(cid)) == 2


@asks
def test_a_run_of_another_thread_is_not_touched(boot):
    boot(MINT)
    mine, other = thread(), thread()
    rid = ask(mine)[-3][1]["run_id"]
    for path, more in (("answer", {"answers": [{"question": 0, "all": True}]}), ("switch", {"reading": "HB1"})):
        [(name, _)] = post(f"/api/agent/{path}", conversation_id=other, run_id=rid, **more)
        assert name == "error"
    assert shown(mine)[0]["state"] == "waiting"


def test_a_failure_is_shown_and_the_turn_is_kept(boot, monkeypatch):
    runs = boot(MINT)
    cid = thread()
    monkeypatch.setattr(runs, "_client", lambda g: (_ for _ in ()).throw(ConnectionError("the store is down")))
    name, data = ask(cid)[-1]
    assert name == "error" and "the store is down" in data["message"]
    assert shown(cid)[0]["state"] == "running"                          # it can be carried on later


def test_a_missing_run_log_does_not_break_the_thread(boot, tmp_path):
    boot(MINT)
    cid = thread()
    ask(cid)
    for f in tmp_path.glob("runs.sqlite*"):
        f.unlink()
    boot()
    assert shown(cid)[0]["state"] == "missing"


@asks
def test_agent_turns_are_remembered_by_ordinary_ones(boot):
    boot(MINT)
    cid = thread()
    ask(cid)
    turns = agent_service.hydrate(convo_service.get_store().list_turns(cid))
    from utils.conversation.persistence import history_from_turns
    assert "Which one do you mean?" in history_from_turns(turns)[-1]["content"]


def test_an_ordinary_turn_never_opens_the_agent(boot, monkeypatch):
    boot()
    monkeypatch.setattr(agent_service, "get_runs", lambda: pytest.fail("the agent was opened"))
    seen = {}

    def ordinary(question, conversation_id, **kw):
        seen.update(kw)
        yield 'event: done\ndata: {}\n\n'
    monkeypatch.setattr(convo_service, "stream_conversation_events", ordinary)
    post("/api/conversation-query", question="x", conversation_id="c")
    assert "agent" not in seen and "graph" not in seen
    convo = client.post("/api/conversations", json={}).json()
    assert client.get(f"/api/conversations/{convo['id']}").status_code == 200


def test_the_switch_needs_a_graph_and_says_which_exist(boot):
    boot()
    r = client.post("/api/conversation-query", json={"question": "x", "conversation_id": "c", "agent": True})
    assert r.status_code == 422
    assert client.get("/api/agent").json() == {"graphs": ["kitchen"], "asks": True}


def test_with_the_switch_off_a_turn_gives_the_answer_as_cited(boot, monkeypatch):
    monkeypatch.setenv("ARIADNE_AGENT_CLARIFY", "off")
    boot(MINT)
    assert client.get("/api/agent").json()["asks"] is False
    cid = thread()
    ask(cid)
    [snap] = shown(cid)
    assert snap["state"] == "done" and not snap["envelope"]["interpretations"]
    assert [sorted(s["ids"]) for s in snap["envelope"]["answer"]["sets"]] == [["DS1", "DS2", "DS3"]]


def test_every_list_is_one_answer_and_one_entry_can_be_taken(boot):
    boot(MINT)
    cid = thread()
    ask(cid)
    snap = shown(cid)[0]
    i = snap["envelope"]["interpretations"][0]
    assert snap["state"] == "done" and i["by"] == "every" and [len(r["handles"]) for r in i["others"]] == [1, 1]
    post("/api/agent/switch", conversation_id=cid, run_id=snap["run_id"], reading="HB2")
    assert client.get(f"/api/conversations/{cid}").json()["turns"][2]["question"] == "Show only Garden Mint (HB2)"
    assert shown(cid)[0] == snap and shown(cid)[1]["envelope"]["answer"]["sets"][0]["ids"] == ["DS2", "DS3"]
