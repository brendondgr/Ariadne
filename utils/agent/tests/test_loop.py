"""The agent loop against its rules (docs/era-2-expansion/agent-loop.md: T, X, G).

Era 2 Step 11, Phase C. A scripted model and toy tools over a real run log and a real handle
store; no model server, no graph. The labels and tools here are invented for the test.
"""

from __future__ import annotations

import json
import threading
import time
from typing import Any

import pytest

from utils.agent import errors as E
from utils.agent import loop as L
from utils.agent.contracts import AgentRequest, Budget, strip_clock, validate_envelope
from utils.agent.handles import HandleStore
from utils.agent.log import RunLog
from utils.agent.rebuild import rebuild
from utils.agent.runner import ToolBox
from utils.agent.tests.scripted import ScriptedModel
from utils.llm.client import RawCompletion
from utils.llm.toolcalls import finalize

REQ = AgentRequest(question="Which things are in a?", graph="toy", budget=Budget(steps=8, seconds=60))


def _spec(name: str) -> dict[str, Any]:
    return {"type": "function", "function": {"name": name, "parameters": {"type": "object", "properties": {}}}}


class Toy:
    """Tools that make sets in a real handle store, and count how often each really ran."""

    def __init__(self, handles: HandleStore) -> None:
        self.handles = handles
        self.ran: list[str] = []
        self.active = 0
        self.peak = 0
        self._lock = threading.Lock()
        self.boom_left = 0

    def make(self, name: str, n: int = 3, sleep: float = 0.0, complete: bool = True) -> dict[str, Any]:
        with self._lock:
            self.ran.append(name)
            self.active += 1
            self.peak = max(self.peak, self.active)
        try:
            time.sleep(sleep)
            ids = [f"{name}:{i}" for i in range(n)]
            rec = self.handles.put("Thing", ids, complete=complete, total=None if complete else n + 5)
            return {"ok": True, "handle": rec.handle, "kind": rec.kind, "total": rec.total,
                    "complete": rec.complete, "sample": list(rec.ids[:2])}
        finally:
            with self._lock:
                self.active -= 1

    def bad(self, name: str = "") -> dict[str, Any]:
        self.ran.append("bad")
        return E.refusal("invalid_request", "no such thing", "choose a thing that exists")

    def boom(self, name: str = "") -> dict[str, Any]:
        self.ran.append("boom")
        if self.boom_left > 0:
            self.boom_left -= 1
            raise RuntimeError("the store went away")
        return {"ok": True, "note": "fine now"}

    def box(self) -> ToolBox:
        box = ToolBox()
        for name in ("make", "bad", "boom"):
            box.add(_spec(name), getattr(self, name))
        return box


class Recorder(ScriptedModel):
    """A scripted model that keeps what it was shown."""

    def __init__(self, steps: list[Any]) -> None:
        super().__init__(steps)
        self.seen: list[tuple[list[dict[str, Any]], list[str]]] = []

    def __call__(self, messages, tools):
        self.seen.append((json.loads(json.dumps(messages)), [t["function"]["name"] for t in tools]))
        return super().__call__(messages, tools)


@pytest.fixture
def run(tmp_path):
    """``go(steps, request=REQ, **session) -> (envelope, log, run_id, toy, model)`` on one log file."""
    opened: list[Any] = []

    def go(steps, request=REQ, *, path="runs.sqlite", run_id=None, toy=None, model=None, **kw):
        log = RunLog(tmp_path / path, commit="c")
        rid = run_id or L.start(log, request)
        handles = HandleStore(tmp_path / path, rid)
        opened.extend([log, handles])
        toy = toy or Toy(handles)
        toy.handles = handles
        model = model or Recorder(steps)
        session = L.Session(box=toy.box(), handles=handles, **kw)
        return L.drive(log, rid, model, session), log, rid, toy, model

    yield go
    for o in opened:
        o.close()


def _results(log, rid):
    return [e.payload for e in log.events(rid) if e.type == "tool_result"]


FINISH_1 = [("finish", {"answer": "The things in a.", "handles": ["set:1"]})]
MAKE_A = [("make", {"name": "a"})]


# --------------------------------------------------------------------------- #
# T: the turn
# --------------------------------------------------------------------------- #


class _Stop(BaseException):
    pass


def _history(log, rid):
    """A run's events without clock fields, state changes and its own id."""
    return [(e.type, json.loads(json.dumps(strip_clock(e.payload)).replace(rid, "RUN")))
            for e in log.events(rid) if e.type != "state"]


def test_resumed_run_equals_uninterrupted(tmp_path, run, monkeypatch):
    steps = [[("make", {"name": "a"}), ("make", {"name": "b"})], [("bad", {})], [("make", {"name": "a"})],
             [("finish", {"answer": "Both.", "handles": ["set:1", "set:2"]})]]
    ref, log, rid, _, _ = run(steps, path="ref.sqlite")
    reference = ref.comparable() | {"run_id": None}
    ref_events = _history(log, rid)
    appends = len(log.events(rid)) - 1
    real = RunLog.append
    for k in range(1, appends + 1):
        path = f"crash{k}.sqlite"
        count = [0]

        def append(self, *a, _count=count, _k=k, **kw):
            seq = real(self, *a, **kw)
            _count[0] += 1
            if _count[0] == _k:
                raise _Stop()
            return seq

        with RunLog(tmp_path / path, commit="c") as lg:
            crashed = L.start(lg, REQ)
        monkeypatch.setattr(RunLog, "append", append)
        with pytest.raises(_Stop):
            run(steps, path=path, run_id=crashed)
        monkeypatch.setattr(RunLog, "append", real)
        env, log2, _, _, _ = run(steps, path=path, run_id=crashed)
        assert env.comparable() | {"run_id": None} == reference, k
        assert _history(log2, crashed) == ref_events, k


def test_pending_calls_run_before_the_model_is_asked(tmp_path, run, monkeypatch):
    real = RunLog.append
    seen = [0]

    def append(self, run_id, type, payload, **kw):
        seq = real(self, run_id, type, payload, **kw)
        if type == "model_call":
            seen[0] += 1
            if seen[0] == 1:
                raise _Stop()
        return seq

    with RunLog(tmp_path / "p.sqlite", commit="c") as lg:
        rid = L.start(lg, REQ)
    monkeypatch.setattr(RunLog, "append", append)
    with pytest.raises(_Stop):
        run([MAKE_A, FINISH_1], path="p.sqlite", run_id=rid)
    monkeypatch.setattr(RunLog, "append", real)
    env, log, _, toy, model = run([MAKE_A, FINISH_1], path="p.sqlite", run_id=rid)
    assert env.status == "answered" and toy.ran == ["a"]
    # the model was asked once after the restart (for the finish), never again for the first turn
    assert model.calls == 1 and sum(1 for e in log.events(rid) if e.type == "model_call") == 2


def test_calls_of_one_turn_run_concurrently(run):
    turn = [("make", {"name": n, "sleep": 0.25}) for n in "abcd"]
    started = time.monotonic()
    env, log, rid, toy, _ = run([turn, [("finish", {"answer": "x", "handles": ["set:1"]})]])
    assert env.status == "answered"
    assert toy.peak >= 2 and time.monotonic() - started < 0.8


def test_parallel_log_is_stable(run):
    # the first call is the slowest, and still gets the first handle
    turn = [("make", {"name": "a", "sleep": 0.2}), ("make", {"name": "b"}), ("make", {"name": "c", "sleep": 0.05})]
    steps = [turn, [("finish", {"answer": "x", "handles": ["set:1", "set:3"]})]]
    logs = []
    for path in ("one.sqlite", "two.sqlite"):
        env, log, rid, _, _ = run(steps, path=path)
        res = _results(log, rid)
        assert [r["content"].get("handle") for r in res[:3]] == ["set:1", "set:2", "set:3"]
        assert [r["content"]["sample"][0] for r in res[:3]] == ["a:0", "b:0", "c:0"]
        logs.append(_history(log, rid))
    assert logs[0] == logs[1]


def test_model_sees_views_not_ids(tmp_path, monkeypatch):
    from utils.agent.catalog import catalog_for
    from utils.agent.tests import test_tools as TT
    from utils.agent.tools import build_toolbox

    nodes = dict(TT.NODES) | {f"q{i:02d}": ("Person", f"Q{i}") for i in range(40)}
    edges = list(TT.EDGES) + [(f"q{i:02d}", "livesIn", "c1") for i in range(40)]
    monkeypatch.setattr(TT, "NODES", nodes)
    monkeypatch.setattr(TT, "EDGES", edges)
    with RunLog(tmp_path / "v.sqlite", commit="c") as log:
        rid = L.start(log, REQ)
        handles = HandleStore(tmp_path / "v.sqlite", rid)
        box, _ = build_toolbox(catalog_for(TT.CARD), TT.MemoryBackend(), handles)
        model = Recorder([[("expand", {"from": ["c1"], "relation": "livesIn", "direction": "in"})],
                          [("finish", {"answer": "The people of c1.", "handles": ["set:1"]})]])
        env = L.drive(log, rid, model, L.Session(box=box, handles=handles))
        handles.close()
    shown = json.dumps(model.seen[-1][0])
    assert '"set:1"' in shown.replace("\\", "") and "42" in shown
    assert "q35" not in shown                       # beyond the view's sample
    assert "q35" in env.answer.sets[0].ids and env.answer.sets[0].total == 42 == len(env.answer.sets[0].ids)


def test_messages_are_rebuilt_from_the_log(run):
    env, log, rid, _, model = run([MAKE_A, [("bad", {})], FINISH_1], system="SYSTEM", user_text="PUT THIS WAY")
    events = log.events(rid)
    calls = [e for e in events if e.type == "model_call"]
    assert len(calls) == len(model.seen) == 3
    for call, (messages, _) in zip(calls, model.seen):
        before = [e for e in events if e.seq < call.seq]
        assert messages == rebuild(before, "SYSTEM", user_text="PUT THIS WAY")
    assert model.seen[0][0][:2] == [{"role": "system", "content": "SYSTEM"}, {"role": "user", "content": "PUT THIS WAY"}]


def test_a_shortened_look_is_said_at_the_end(run):
    """T7. The rule that shortens is tested in ``test_large_entries.py``; here the run's last word."""
    class Looks(Toy):
        def bad(self, name: str = "") -> dict[str, Any]:
            return {"ok": True, "kind": "entity", "id": "T1", "rows": [{"id": "T1", "label": "Thing", "name": "Big One"}],
                    "properties": {"notes": "abc"}, "shortened": {"notes": {"shown": 3, "of": 90_000, "unit": "characters"}}}

    env, log, rid, _, _ = run([[("make", {"name": "a"}), ("bad", {})], FINISH_1], toy=Looks(None))
    said = "A look at Big One (T1) showed the model only the start of some very long values: notes (3 of 90,000 characters)."
    assert env.status == "answered" and env.answer.text == "The things in a."      # the answer does not rest on it
    assert [(n.code, n.entity, n.text) for n in env.notices] == [("shortened", "T1", said)]
    assert validate_envelope(env.model_dump(mode="json")) == env
    assert run([MAKE_A, FINISH_1], path="b.sqlite")[0].notices == []


def test_tool_failure_is_a_result(run):
    def prepared(handles_path="f.sqlite"):
        return None

    steps = [[("boom", {})], [("nothing_like_this", {})], MAKE_A, FINISH_1]
    toy = Toy(None)  # type: ignore[arg-type]
    toy.boom_left = 5
    env, log, rid, toy, _ = run(steps, toy=toy)
    res = _results(log, rid)
    assert env.status == "answered"
    assert E.is_refusal(res[0]["content"]) and res[0]["content"]["broke"] and "the store went away" in res[0]["content"]["detail"]
    assert E.is_refusal(res[1]["content"]) and "make" in res[1]["content"]["fix"]


# --------------------------------------------------------------------------- #
# X: the exits
# --------------------------------------------------------------------------- #


def test_every_exit_is_one_valid_envelope(run):
    ask = [("ask_caller", {"why": "two readings", "questions": [
        {"header": "Which", "question": "Which a?", "options": [{"label": "one"}, {"label": "two"}]}]})]
    cases = {
        "answered": ([MAKE_A, FINISH_1], REQ),
        "partial": ([[("make", {"name": "a", "complete": False})], FINISH_1], REQ),
        "not_expressible": ([[("not_expressible", {"part": "the average", "needs": "an aggregate"})]], REQ),
        "needs_clarification": ([ask], REQ.model_copy(update={"interactive": True})),
        "insufficient": (["I do not know."], REQ),
        "error": ([[("make", {"name": "a"})]] * 9, None),
    }
    for i, (status, (steps, req)) in enumerate(cases.items()):
        if status == "error":
            class Broken(ScriptedModel):
                def __call__(self, messages, tools):
                    raise ConnectionError("refused")
            env, log, rid, _, _ = run(steps, path=f"x{i}.sqlite", model=Broken(steps))
        else:
            env, log, rid, _, _ = run(steps, req, path=f"x{i}.sqlite")
        assert env.status == status and env.path == "loop"
        validate_envelope(env.model_dump(mode="json"))
        assert sum(1 for e in log.events(rid) if e.type == "envelope") == 1


def test_finish_carries_every_member(run):
    env, _, _, _, _ = run([[("make", {"name": "a", "n": 250})], FINISH_1])
    s = env.answer.sets[0]
    assert env.status == "answered" and s.total == 250 == len(s.ids) and len(env.citations) == 250


def test_incomplete_set_is_partial(run):
    env, _, _, _, _ = run([[("make", {"name": "a", "complete": False})], FINISH_1])
    assert env.status == "partial" and env.answer.sets[0].complete is False and env.answer.sets[0].total == 8


def test_refused_finish_continues(run):
    steps = [MAKE_A, [("finish", {"answer": "x", "handles": ["set:9"]})], FINISH_1]
    env, log, rid, _, model = run(steps)
    res = _results(log, rid)
    assert env.status == "answered" and model.calls == 3
    assert E.is_refusal(res[1]["content"]) and "set:1" in res[1]["content"]["fix"]


def test_explained_empty_finish_is_insufficient(run):
    def check(request, args, events, handles):
        return L.Verdict(True, "V3", status="insufficient", reason="the entity has no such link")

    env, _, _, _, _ = run([[("finish", {"answer": "Nothing uses it.", "handles": []})]], check=check,
                          stop_rule="validator")
    assert env.status == "insufficient" and env.answer is None
    assert "Nothing uses it." in env.reason and "no such link" in env.reason


def test_not_expressible_ends_the_run(run):
    steps = [MAKE_A, [("not_expressible", {"part": "the average age", "needs": "an aggregate over a property"})]]
    env, _, _, _, model = run(steps)
    assert env.status == "not_expressible" and "the average age" in env.reason and "aggregate" in env.reason
    assert model.calls == 2
    env2, log, rid, _, model2 = run([[("not_expressible", {"part": "", "needs": ""})], FINISH_1], path="n2.sqlite")
    assert E.is_refusal(_results(log, rid)[0]["content"]) and env2.status != "not_expressible"


ASK = [("ask_caller", {"why": "two readings", "questions": [
    {"header": "Which", "question": "Which a?", "options": [{"label": "one"}, {"label": "two"}]}]})]


def test_ask_caller_pauses_and_resumes(run):
    req = REQ.model_copy(update={"interactive": True})
    steps = [ASK, MAKE_A, FINISH_1]
    env, log, rid, _, model = run(steps, req)
    assert env.status == "needs_clarification" and env.clarification.resume == rid
    assert "ask_caller" in model.seen[0][1]
    L.resume(log, rid, [{"choice": "one"}])
    env2, log2, _, _, model2 = run(steps, req, run_id=rid)
    assert env2.status == "answered"
    assert '"one"' in json.dumps(model2.seen[0][0]).replace("\\", "")


def test_ask_caller_refused_when_not_interactive(run):
    env, log, rid, _, model = run([ASK, MAKE_A, FINISH_1])
    assert env.status == "answered" and "ask_caller" not in model.seen[0][1]
    first = _results(log, rid)[0]["content"]
    assert E.is_refusal(first) and "not interactive" in first["detail"]


def test_step_cap_is_honest(run):
    req = REQ.model_copy(update={"budget": Budget(steps=3, seconds=60)})
    steps = [[("make", {"name": n})] for n in "abcdef"]
    env, log, rid, _, model = run(steps, req)
    assert env.status == "insufficient" and "step budget of 3" in env.reason and model.calls == 3
    assert env.trace.steps == 3


@pytest.mark.parametrize("budget, calls", [({}, 16), ({"budget": Budget(steps=4)}, 4)])
def test_a_run_stops_at_the_default_limit_or_at_a_smaller_one(run, budget, calls):
    req = AgentRequest(question=REQ.question, graph="toy", **budget)
    env, _, _, _, model = run([[("make", {"name": f"n{i}"})] for i in range(20)], req)
    assert env.status == "insufficient" and f"step budget of {calls} model calls" in env.reason and model.calls == calls


LONG = REQ.model_copy(update={"budget": Budget(steps=8, seconds=60)})
MAKES = [[("make", {"name": f"n{i}"})] for i in range(6)]


def test_the_last_calls_are_for_the_exit(run):
    env, log, rid, _, model = run([*MAKES, FINISH_1], LONG)
    offered = [names for _, names in model.seen]
    assert all("make" in n for n in offered[:6]) and offered[6] == ["not_expressible", "finish"]
    assert model.seen[6][0][-1] == {"role": "user", "content": L.FINAL_NOTE} and L.FINAL_NOTE not in str(model.seen[5][0])
    assert env.status == "answered" and env.answer.text == "The things in a."         # a whole answer is still an answer
    assert [bool(e.payload.get("final")) for e in log.events(rid) if e.type == "model_call"] == [False] * 6 + [True]


def _only_in_the_log(env, log, rid, text, handles):
    """X12: the caller gets the words of the code, and the log holds the model's, labelled as unchecked."""
    assert env.status == "insufficient" and env.answer is None and env.reason == L.NOT_FULL and env.related == []
    kept = [e.payload for e in log.events(rid) if e.type == "unchecked_text"]
    assert kept == [{"text": text, "handles": handles, "note": L.UNCHECKED}]
    assert "ZEBRA" not in env.model_dump_json()


def test_a_finish_of_the_last_calls_that_is_no_full_answer_ends_in_the_words_of_the_code(run):
    said = "I did not find a full answer. Found: ZEBRA goes to Ada (n0). Not found: a date."
    env, log, rid, _, _ = run([*MAKES, [("finish", {"answer": said, "handles": ["set:1"]})]], LONG)
    _only_in_the_log(env, log, rid, said, ["set:1"])
    said = "I found no answer. No ZEBRA is given."
    env, log, rid, _, _ = run([*MAKES, [("finish", {"answer": said, "handles": []})]], LONG, path="b.sqlite")
    _only_in_the_log(env, log, rid, said, [])


def test_no_full_answer_is_not_lost_to_its_form(run):
    said = "I did not find a full answer. Found: ZEBRA. Not found: a date."
    odd = [("finish", {"answer": said, "handles": ["n0:1", "set:2"], "values": [{"id": "n0:1", "property": "ZEBRA", "value": 38}]})]
    env, log, rid, _, _ = run([*MAKES, odd], LONG)
    _only_in_the_log(env, log, rid, said, ["n0:1", "set:2"])
    env, log, rid, _, _ = run([*MAKES, said], LONG, path="b.sqlite")
    _only_in_the_log(env, log, rid, said, [])


def test_the_unchecked_words_are_logged_once_when_a_run_is_taken_up_again(run):
    """A process that dies between the words and the envelope: the next drive closes the run the same way."""
    said = "I found no answer. No ZEBRA is given."
    env, log, rid, toy, model = run([*MAKES, [("finish", {"answer": said})]], LONG)
    last = max(e.seq for e in log.events(rid) if e.type == "unchecked_text")
    log._c.execute("DELETE FROM events WHERE run_id = ? AND seq > ?", (rid, last))
    again, log, *_ = run([], LONG, run_id=rid, toy=toy, model=model)
    assert again.comparable() == env.comparable() and model.calls == 7
    _only_in_the_log(again, log, rid, said, [])


def test_the_last_calls_are_the_same_for_any_tools_and_any_checker(run):
    """X11, X12 stand in the loop itself: a session with other tools and its own checker gets them unchanged."""
    never = lambda req, args, events, handles: L.Verdict(False, "Z1", "cite a result", refusal=E.refusal("invalid_request", "cite a result", "cite one"))  # noqa: E731
    env, _, _, _, model = run([*MAKES, [("finish", {"answer": "I found no answer. No date is given."})]], LONG, check=never)
    assert env.status == "insufficient" and env.reason == L.NOT_FULL and model.seen[6][0][-1]["content"] == L.FINAL_NOTE
    env, *_ = run([[("make", {"name": f"n{i}"})] for i in range(9)], LONG, path="b.sqlite", check=never)
    assert env.reason == "I did not find a full answer. (step budget of 8 model calls spent without an accepted exit)"


def test_the_words_of_no_full_answer_count_only_in_the_last_calls(run):
    said = [("finish", {"answer": "I did not find a full answer. Found: a.", "handles": ["set:1"]})]
    assert run([MAKE_A, said], LONG)[0].status == "answered"


def test_a_spent_run_says_what_it_looked_at(run):
    class Looks(Toy):
        def make(self, name: str = "", **kw: Any) -> dict[str, Any]:
            return {"ok": True, "kind": "entity", "id": name, "rows": [{"id": name, "label": "Thing", "name": f"The {name}"}], "properties": {}}

        def box(self) -> ToolBox:
            box = ToolBox()
            box.add(_spec("describe"), self.make)
            return box

    env, *_ = run([[("describe", {"name": f"n{i % 2}", "n": i})] for i in range(9)], LONG, toy=Looks(None))
    assert env.status == "insufficient" and env.reason.startswith(
        'I did not find a full answer. I looked at the entries "The n0" and "The n1". (step budget of 8 model calls spent')


def test_time_budget_is_honest(run):
    req = REQ.model_copy(update={"budget": Budget(steps=8, seconds=0.05)})
    steps = [[("make", {"name": "a", "sleep": 0.1})], [("make", {"name": "b"})], FINISH_1]
    env, _, _, _, model = run(steps, req)
    assert env.status == "insufficient" and "time budget of 0.05 s" in env.reason and model.calls == 1


def test_cap_reason_carries_last_refusal(run):
    req = REQ.model_copy(update={"budget": Budget(steps=2, seconds=60)})
    steps = [MAKE_A, [("finish", {"answer": "x", "handles": ["set:7"]})], FINISH_1]
    env, _, _, _, _ = run(steps, req)
    assert env.status == "insufficient" and "the last finish was refused (V2" in env.reason and "set:7" in env.reason


def test_reply_without_calls_ends_the_run(run):
    env, _, _, _, model = run([MAKE_A, "That is all I can say."])
    assert env.status == "insufficient" and "stopped without an exit" in env.reason and model.calls == 2


def test_broken_reply_is_error(run):
    class Empty(ScriptedModel):
        def __call__(self, messages, tools):
            reply = finalize(RawCompletion(content="", finish_reason="stop"), "scripted", set())
            reply.status, reply.error = "empty", "no text and no calls"
            return reply

    env, _, _, _, _ = run([], model=Empty([]))
    assert env.status == "error" and "empty" in env.reason and "no text and no calls" in env.reason


def test_model_exception_is_an_error_envelope(run):
    class Broken(ScriptedModel):
        def __call__(self, messages, tools):
            raise ConnectionError("connection refused upstream")

    env, log, rid, _, _ = run([], model=Broken([]))
    assert env.status == "error" and "connection refused upstream" in env.reason
    assert any(e.type == "error" for e in log.events(rid)) and log.run(rid)["state"] == "done"


def test_exit_runs_after_the_turns_other_calls(run):
    # the finish is written first, cites the set its own turn makes, and is followed by a second exit
    turn = [("finish", {"answer": "x", "handles": ["set:1"]}), ("make", {"name": "a"}),
            ("not_expressible", {"part": "p", "needs": "n"})]
    env, log, rid, toy, _ = run([turn])
    assert env.status == "answered" and toy.ran == ["a"] and env.answer.sets[0].ids == ["a:0", "a:1", "a:2"]
    by_name = {r["name"]: r["content"] for r in _results(log, rid)}
    assert by_name["not_expressible"]["ok"] is False and "another exit" in by_name["not_expressible"]["detail"]
    order = [e.payload["name"] for e in log.events(rid) if e.type == "tool_result"]
    assert order.index("make") < order.index("finish")


# --------------------------------------------------------------------------- #
# G: the guards
# --------------------------------------------------------------------------- #


def test_call_identity_ignores_key_order(run):
    assert L.identity("make", {"name": "a", "n": 3}) == L.identity("make", {"n": 3, "name": "a"})
    assert L.identity("make", {"name": "a", "n": 3}) != L.identity("make", {"name": "a", "n": 4})
    steps = [[("make", {"name": "a", "n": 3})], [("make", {"n": 3, "name": "a"})], FINISH_1]
    env, log, rid, toy, _ = run(steps)
    assert toy.ran == ["a"] and _results(log, rid)[1]["content"]["code"] == "repeated_call"


def test_second_identical_call_points_to_its_handle(run):
    env, log, rid, toy, _ = run([MAKE_A, MAKE_A, [("bad", {})], [("bad", {})], FINISH_1])
    res = [r["content"] for r in _results(log, rid)]
    assert toy.ran == ["a", "bad"]
    assert res[1]["code"] == "repeated_call" and "use set:1" in res[1]["fix"]
    assert res[3]["code"] == "repeated_call" and "choose a thing that exists" in res[3]["fix"]


def test_call_that_broke_may_run_again(run):
    toy = Toy(None)  # type: ignore[arg-type]
    toy.boom_left = 1
    env, log, rid, toy, _ = run([[("boom", {})], [("boom", {})], [("boom", {})], MAKE_A, FINISH_1], toy=toy)
    res = [r["content"] for r in _results(log, rid)]
    assert toy.ran[:2] == ["boom", "boom"] and toy.ran.count("boom") == 2
    assert res[0]["broke"] and res[1] == {"ok": True, "note": "fine now"} and res[2]["code"] == "repeated_call"


def test_third_identical_call_refused(run):
    toy = Toy(None)  # type: ignore[arg-type]
    toy.boom_left = 9
    steps = [[("boom", {})], [("boom", {})], [("boom", {})], ["never reached"]]
    env, log, rid, toy, _ = run(steps[:3] + [MAKE_A, FINISH_1], toy=toy)
    res = [r["content"] for r in _results(log, rid)]
    assert toy.ran.count("boom") == 2                    # broke, ran again, broke again
    assert res[2]["code"] == "repeated_call" and "3 times" in res[2]["detail"]


def test_repeat_count_survives_resume(run):
    # the run pauses for the caller; what continues it is a new process with no memory of its own
    req = REQ.model_copy(update={"interactive": True})
    steps = [MAKE_A, ASK, MAKE_A, FINISH_1]
    env, log, rid, toy, _ = run(steps, req, path="g.sqlite")
    assert env.status == "needs_clarification" and toy.ran == ["a"]
    L.resume(log, rid, [{"choice": "one"}])
    env2, log2, _, fresh, _ = run(steps, req, path="g.sqlite", run_id=rid, toy=Toy(None))  # type: ignore[arg-type]
    last = [r["content"] for r in _results(log2, rid) if r["name"] == "make"][-1]
    assert env2.status == "answered" and fresh.ran == []
    assert last["code"] == "repeated_call" and "use set:1" in last["fix"]


def test_two_repeat_refusals_force_wrap_up(run):
    steps = [MAKE_A, MAKE_A, MAKE_A, FINISH_1]
    env, log, rid, _, model = run(steps)
    assert env.status == "answered"
    assert L.repeat_refusals(log.events(rid)) == 2
    assert model.seen[2][0][-1]["role"] == "tool"                 # two refusals not yet in the log
    assert model.seen[3][0][-1] == {"role": "user", "content": L.WRAP_UP_NOTE}
    calls = [e.payload for e in log.events(rid) if e.type == "model_call"]
    assert [c["wrap_up"] for c in calls] == [False, False, False, True]


def test_wrap_up_offers_only_exits(run):
    req = REQ.model_copy(update={"interactive": True})
    env, _, _, _, model = run([MAKE_A, MAKE_A, MAKE_A, FINISH_1], req)
    assert "make" in model.seen[2][1]
    assert model.seen[3][1] == ["not_expressible", "finish", "ask_caller"]
    env2, _, _, _, model2 = run([MAKE_A, MAKE_A, MAKE_A, FINISH_1], path="w2.sqlite")
    assert model2.seen[3][1] == ["not_expressible", "finish"]


def test_repairs_are_logged_not_added(run):
    class Leaky(ScriptedModel):
        """Writes its call into the text, which the model layer recovers and records as a repair."""

        def __call__(self, messages, tools):
            turn = sum(1 for m in messages if m["role"] == "assistant")
            if turn == 0:
                raw = RawCompletion(content='<think>first</think><tool_call>{"name": "make", "arguments": {"name": "a"}}</tool_call>',
                                    finish_reason="stop")
                self.reply = finalize(raw, "scripted", {t["function"]["name"] for t in tools})
                return self.reply
            return super().__call__(messages, tools)

    model = Leaky([MAKE_A, FINISH_1])
    env, log, rid, toy, _ = run([], model=model)
    repairs = [e for e in log.events(rid) if e.type == "repair"]
    assert env.status == "answered" and toy.ran == ["a"]
    assert len(model.reply.repairs) >= 1 and len(repairs) == len(model.reply.repairs)
    assert env.trace.repairs == len(repairs)


def test_a_schema_search_that_finds_nothing_says_that_entries_were_not_searched(run):
    """T8. With entries to name it is tested in ``test_other_texts.py``."""
    from utils.agent.catalog import catalog_for
    from utils.agent.tools import Tools

    card = {"name": "no-such-graph", "entities": [{"label": "Thing", "key": "name", "properties": {"name": "str"}}], "relations": []}
    _, _, _, toy, _ = run([MAKE_A, FINISH_1])
    tools = Tools(catalog_for(card), None, toy.handles, for_loop=True)
    said = tools.call("find_schema", {"text": "zeppelin"})
    assert said["code"] == "not_in_card" and "not the entries" in said["detail"] and "resolve_entity" in said["fix"]
    assert tools.call("find_schema", {"text": "thing"})["ok"]
