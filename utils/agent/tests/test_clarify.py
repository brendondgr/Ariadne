"""Pausing for the caller and taking the answer (docs/era-2-expansion/agent-loop.md: C1-C7).

Era 2 Step 12, Phase A. A scripted model, toy tools, a real run log and a real handle store; no
model server and no graph.
"""

from __future__ import annotations

import json
import multiprocessing as mp
import os
import sqlite3
from typing import Any

import pytest

from utils.agent import clarify as C
from utils.agent import loop as L
from utils.agent.contracts import (AgentRequest, Alternative, AnswerEnvelope, AnswerSet, Budget, ClarifyAnswer,
                                   ClarifyOption, ClarifyQuestion)
from utils.agent.handles import HandleStore
from utils.agent.log import RunLog
from utils.agent.tests.test_loop import FINISH_1, MAKE_A, Recorder, Toy

REQ = AgentRequest(question="Which things are in a?", graph="toy", interactive=True,
                   budget=Budget(steps=8, seconds=60))
OPTIONS = [{"label": "a (T1)", "id": "T1"}, {"label": "a (T2)", "id": "T2"}]
ASK = [("ask_caller", {"why": "two readings", "questions": [
    {"header": "Which a?", "question": "Which a do you mean?", "options": OPTIONS, "allow_all": True}]})]
MAKE_B = [("make", {"name": "b"})]
FINISH_B = [("finish", {"answer": "The things in b.", "handles": ["set:2"]})]
STEPS = [MAKE_A, ASK, MAKE_B, FINISH_B]
PICK = [ClarifyAnswer(choice="a (T1)")]


def _drive(path, rid, steps=STEPS, model=None) -> AnswerEnvelope:
    with RunLog(path, commit="c") as log:
        handles = HandleStore(path, rid)
        try:
            return L.drive(log, rid, model or Recorder(steps), L.Session(box=Toy(handles).box(), handles=handles))
        finally:
            handles.close()


def _paused(path, req=REQ, steps=STEPS) -> str:
    with RunLog(path, commit="c") as log:
        rid = L.start(log, req)
    env = _drive(path, rid, steps)
    assert env.status == "needs_clarification"
    return rid


def _dump(path, rid) -> list[tuple[int, str, str]]:
    with RunLog(path, commit="c") as log:
        return [(e.seq, e.type, json.dumps(e.payload, sort_keys=True)) for e in log.events(rid)] + [
            (0, "state", log.run(rid)["state"])]


@pytest.fixture
def path(tmp_path):
    return str(tmp_path / "runs.sqlite")


# --------------------------------------------------------------------------- #
# C1, C7
# --------------------------------------------------------------------------- #


def _in_process(fn, *args) -> int:
    p = mp.get_context("fork").Process(target=fn, args=args)
    p.start()
    p.join()
    return p.exitcode


def _pause_child(path: str, rid: str) -> None:
    os._exit(0 if _drive(path, rid).status == "needs_clarification" else 1)


def _answer_child(path: str, rid: str) -> None:
    with RunLog(path, commit="c") as log:
        C.accept(log, rid, PICK)
    os._exit(0)


def test_a_waiting_run_is_answered_and_finished_by_other_processes(path):
    with RunLog(path, commit="c") as log:
        rid = L.start(log, REQ)
    assert _in_process(_pause_child, path, rid) == 0
    assert _in_process(_answer_child, path, rid) == 0
    env = _drive(path, rid)
    assert env.status == "answered" and env.run_id == rid and env.answer.sets[0].ids == ["b:0", "b:1", "b:2"]
    assert _drive(path, rid) == env                                  # a finished run gives its stored envelope


def test_waiting_reads_the_log_not_the_state(path):
    rid = _paused(path)
    with RunLog(path, commit="c") as log:
        assert C.waiting(log, rid).questions[0].options[0].id == "T1"
        log._c.execute("UPDATE runs SET state = 'running' WHERE id = ?", (rid,))    # died before the state change
        assert C.waiting(log, rid) is not None
        C.accept(log, rid, PICK)
        assert C.waiting(log, rid) is None
        with pytest.raises(C.ResumeError) as e:
            C.waiting(log, "r_none")
        assert e.value.code == "unknown_run"


def test_accept_opens_no_store_and_no_model(path, monkeypatch):
    rid = _paused(path)

    def refuse(*a: Any, **k: Any) -> None:
        raise AssertionError("accept opened a store")

    monkeypatch.setattr(HandleStore, "__init__", refuse)
    with RunLog(path, commit="c") as log:
        before = len(log.events(rid))
        C.accept(log, rid, PICK)
        new = log.events(rid)[before:]
        assert [e.type for e in new] == ["clarification", "tool_result", "state"]
        assert log.run(rid)["state"] == "running"


# --------------------------------------------------------------------------- #
# C2
# --------------------------------------------------------------------------- #


def test_a_run_pauses_once(path):
    steps = [ASK, ASK, MAKE_A, FINISH_1]
    rid = _paused(path, steps=steps)
    with RunLog(path, commit="c") as log:
        C.accept(log, rid, PICK)
    model = Recorder(steps)
    env = _drive(path, rid, model=model)
    assert env.status == "answered"
    assert all("ask_caller" not in names for _, names in model.seen)
    with RunLog(path, commit="c") as log:
        said = [e.payload["content"] for e in log.events(rid) if e.type == "tool_result"]
        assert sum(e.type == "clarification" and e.payload["phase"] == "asked" for e in log.events(rid)) == 1
    assert "already answered" in said[1]["detail"] and said[1]["fix"]


# --------------------------------------------------------------------------- #
# C3
# --------------------------------------------------------------------------- #


@pytest.mark.parametrize("answers", [
    [], "a (T1)", {"choice": "a (T1)"}, None, [None], [{"choice": "a (T3)"}], [{}], [{"text": "  "}],
    [{"choice": "a (T1)", "all": True}], [{"choice": "a (T1)", "question": 1}], [{"choice": "a (T1)"}] * 2,
    [{"choice": "a (T1)", "extra": 1}],
])
def test_a_bad_answer_changes_nothing(path, answers):
    rid = _paused(path)
    before = _dump(path, rid)
    with RunLog(path, commit="c") as log:
        with pytest.raises(C.ResumeError) as e:
            C.accept(log, rid, answers)
        assert e.value.code == "bad_answer" and C.waiting(log, rid) is not None
    assert _dump(path, rid) == before


def test_each_refusal_has_its_own_code(path):
    with RunLog(path, commit="c") as log:
        rid = L.start(log, REQ)
        for run_id, code in (("r_none", "unknown_run"), (rid, "not_waiting")):
            with pytest.raises(C.ResumeError) as e:
                C.accept(log, run_id, PICK)
            assert e.value.code == code
    _drive(path, rid)
    with RunLog(path, commit="c") as log:
        C.accept(log, rid, PICK)
        for again in (PICK, [ClarifyAnswer(choice="a (T2)")]):
            with pytest.raises(C.ResumeError) as e:
                C.accept(log, rid, again)
            assert e.value.code == "already_answered"


@pytest.mark.parametrize("answer, told", [
    ({"text": "t2"}, {"chosen": "a (T2)", "id": "T2"}),
    ({"text": "A  (t1)"}, {"chosen": "a (T1)", "id": "T1"}),
    ({"text": "the older one"}, {"said": "the older one"}),
    ({"choice": "a (T2)"}, {"chosen": "a (T2)", "id": "T2"}),
])
def test_words_that_name_an_option_choose_it(path, answer, told):
    rid = _paused(path)
    with RunLog(path, commit="c") as log:
        C.accept(log, rid, [answer])
        content = [e for e in log.events(rid) if e.type == "tool_result"][-1].payload["content"]
    assert content == {"answers": [{"question": "Which a do you mean?", **told}]}


@pytest.mark.parametrize("answer", [{"all": True}, {"choice": C.ALL_LABEL}])
def test_all_only_where_offered(tmp_path, answer):
    ok, no = str(tmp_path / "ok.sqlite"), str(tmp_path / "no.sqlite")
    rid = _paused(ok)
    with RunLog(ok, commit="c") as log:
        C.accept(log, rid, [answer])
        assert [e for e in log.events(rid) if e.type == "tool_result"][-1].payload["content"]["answers"][0]["all"]
    ask = json.loads(json.dumps(ASK))
    ask[0][1]["questions"][0]["allow_all"] = False
    rid = _paused(no, steps=[ask])
    with RunLog(no, commit="c") as log, pytest.raises(C.ResumeError) as e:
        C.accept(log, rid, [answer])
    assert e.value.code == "bad_answer"


# --------------------------------------------------------------------------- #
# C4
# --------------------------------------------------------------------------- #


def _whole_child(path: str, rid: str, k: int) -> None:
    """Pause, answer and finish a run, dying right after the k-th write."""
    count = [0]

    def counted(real):
        def fn(self, *a, **kw):
            out = real(self, *a, **kw)
            count[0] += 1
            if count[0] == k:
                os._exit(17)
            return out
        return fn

    RunLog.append = counted(RunLog.append)
    RunLog.append_together = counted(RunLog.append_together)
    _drive(path, rid)
    with RunLog(path, commit="c") as log:
        C.accept(log, rid, PICK)
    _drive(path, rid)
    os._exit(0)


def test_a_crash_at_every_append_of_a_paused_run(tmp_path):
    def finish(path, rid) -> AnswerEnvelope:
        env = _drive(path, rid)
        if env.status == "needs_clarification":
            with RunLog(path, commit="c") as log:
                C.accept(log, rid, PICK)
            env = _drive(path, rid)
        return env

    ref = str(tmp_path / "ref.sqlite")
    with RunLog(ref, commit="c") as log:
        ref_id = L.start(log, REQ)
    reference = finish(ref, ref_id).comparable()
    types = [t for _, t, _ in _dump(ref, ref_id)]
    k, codes = 1, []
    while not codes or codes[-1] == 17:
        path = str(tmp_path / f"k{k}.sqlite")
        with RunLog(path, commit="c") as log:
            rid = L.start(log, REQ)
        codes.append(_in_process(_whole_child, path, rid, k))
        assert codes[-1] in (0, 17), (k, codes[-1])
        got = finish(path, rid).comparable()
        got["run_id"] = reference["run_id"]
        assert got == reference, f"a crash after write {k} gave a different envelope"
        now = [t for _, t, _ in _dump(path, rid)]
        for t in ("clarification", "tool_call", "tool_result", "model_call", "envelope"):
            assert now.count(t) == types.count(t), (k, t)
        k += 1
    assert len(codes) > 15


def _race_child(path: str, rid: str, choice: str, gate, out) -> None:
    with RunLog(path, commit="c") as log:
        gate.wait()
        try:
            C.accept(log, rid, [{"choice": choice}])
            out.put((choice, "recorded"))
        except C.ResumeError as exc:
            out.put((choice, exc.code))


def test_of_two_answers_at_once_one_is_recorded(tmp_path):
    ctx = mp.get_context("fork")
    for i in range(100):
        path = str(tmp_path / f"race{i}.sqlite")
        rid = _paused(path)
        gate, out = ctx.Barrier(2), ctx.Queue()
        ps = [ctx.Process(target=_race_child, args=(path, rid, c, gate, out)) for c in ("a (T1)", "a (T2)")]
        for p in ps:
            p.start()
        got = dict(out.get(timeout=30) for _ in ps)
        for p in ps:
            p.join()
        assert sorted(got.values()) == ["already_answered", "recorded"], got
        with RunLog(path, commit="c") as log:
            answered = [e for e in log.events(rid) if e.type == "clarification" and e.payload["phase"] == "answered"]
        assert len(answered) == 1 and got[answered[0].payload["answers"][0]["choice"]] == "recorded"


def test_a_failed_write_leaves_the_run_waiting(path):
    rid = _paused(path)
    before = _dump(path, rid)
    with RunLog(path, commit="c") as log:
        log._c.execute("CREATE TRIGGER no BEFORE INSERT ON events WHEN NEW.type = 'tool_result' "
                       "BEGIN SELECT RAISE(ABORT, 'disk full'); END")
        with pytest.raises(sqlite3.Error):
            C.accept(log, rid, PICK)
        log._c.execute("DROP TRIGGER no")
        assert _dump(path, rid) == before and C.waiting(log, rid) is not None
        C.accept(log, rid, PICK)
    assert _drive(path, rid).status == "answered"


# --------------------------------------------------------------------------- #
# C5
# --------------------------------------------------------------------------- #


def test_labels_are_made_distinct(path):
    def labels(*given):
        q = ClarifyQuestion(header="h", question="q", options=[ClarifyOption(label=x) for x in given])
        return [o.label for o in C.distinct_labels([q])[0].options]

    assert labels("a", "b") == ["a", "b"]
    assert labels("a", "A") == ["a", "A (2)"]
    assert labels("a", "a", "a (2)", "a") == ["a", "a (3)", "a (2)", "a (4)"]
    assert labels(C.ALL_LABEL, "b")[0] == f"{C.ALL_LABEL} (2)"
    same = [("ask_caller", {"why": "x", "questions": [{"header": "h", "question": "q",
                                                       "options": [{"label": "a"}, {"label": "a"}]}]})]
    rid = _paused(path, steps=[same])
    with RunLog(path, commit="c") as log:
        assert [o.label for o in C.waiting(log, rid).questions[0].options] == ["a", "a (2)"]


# --------------------------------------------------------------------------- #
# C6
# --------------------------------------------------------------------------- #


def _resume(path, rid, steps):
    with RunLog(path, commit="c") as log:
        C.accept(log, rid, PICK)
    model = Recorder(steps)
    return _drive(path, rid, model=model), model


def test_an_answer_at_the_step_cap_leaves_four_calls(path):
    many = [MAKE_A, ASK] + [[("make", {"name": n})] for n in "bcdefgh"]
    rid = _paused(path, REQ.model_copy(update={"budget": Budget(steps=2, seconds=60)}), many)
    env, model = _resume(path, rid, many)
    assert model.calls == C.CALLS_AFTER_ANSWER == 4
    assert env.status == "insufficient" and "step budget of 6" in env.reason


def test_an_answer_at_the_time_budget_leaves_time(path):
    slow = [[("make", {"name": "a", "sleep": 0.06})] + ASK, MAKE_B, FINISH_B]
    rid = _paused(path, REQ.model_copy(update={"budget": Budget(steps=8, seconds=0.05)}), slow)
    env, _ = _resume(path, rid, slow)
    assert env.status == "answered"


def test_waiting_time_is_not_charged(path):
    rid = _paused(path)
    with RunLog(path, commit="c") as log:
        log._c.execute("UPDATE events SET ts = ts - 86400 WHERE run_id = ?", (rid,))     # asked yesterday
    env, _ = _resume(path, rid, STEPS)
    assert env.status == "answered" and env.trace.seconds < 60


# --------------------------------------------------------------------------- #
# The contract, and callers who cannot answer
# --------------------------------------------------------------------------- #


def test_alternatives_only_with_insufficient():
    alt = Alternative(label="a (T1)", id="T1", set=AnswerSet(handle="set:1", kind="Thing", total=1, complete=True, ids=["x"]))
    AnswerEnvelope(run_id="r", status="insufficient", path="loop", reason="two readings", alternatives=[alt])
    with pytest.raises(ValueError, match="alternatives"):
        AnswerEnvelope(run_id="r", status="error", path="loop", reason="x", alternatives=[alt])


def test_a_non_interactive_run_is_never_paused(path):
    with RunLog(path, commit="c") as log:
        rid = L.start(log, REQ.model_copy(update={"interactive": False}))
    env = _drive(path, rid, [ASK] * 3 + [MAKE_A, FINISH_1])
    assert env.status == "answered" and "needs_clarification" not in [s for _, t, s in _dump(path, rid) if t == "state"]
    with RunLog(path, commit="c") as log, pytest.raises(C.ResumeError) as e:
        C.accept(log, rid, PICK)
    assert e.value.code == "not_waiting"
