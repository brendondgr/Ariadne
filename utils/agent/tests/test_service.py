"""The door for people: the shared run service and the four commands (Era 2 Step 12, Phase C).

The invented kitchen graph of ``test_readings`` behind the real loop, a scripted model, a real run log.
"""

from __future__ import annotations

import io
import subprocess
import sys
from pathlib import Path

import pytest

from utils.agent import cli
from utils.agent import service as V
from utils.agent.clarify import ResumeError
from utils.agent.tests import test_tools as TT
from utils.agent.tests.test_readings import CAT, MINT, Model, Q, graph  # noqa: F401 - graph is the fixture

REPO = Path(__file__).resolve().parents[3]


class NoModel:
    served_model = "none"

    def __call__(self, *a):
        raise AssertionError("no model call is expected here")


@pytest.fixture
def make(tmp_path, monkeypatch):
    """A new service over one log file each time, as a restarted program would open it."""
    monkeypatch.setattr("utils.agent.agent.backend_for", lambda catalog, client: client)
    monkeypatch.setattr(V, "backend_for", lambda catalog, client: client)
    def new(steps=None, **kw):
        return V.Runs(tmp_path / "runs.sqlite", model=Model(steps, **kw) if steps else NoModel(),
                      catalogs={"kitchen": CAT}, clients={"kitchen": TT.MemoryBackend()}, max_lists=new.lists)
    new.lists = V.MAX_LISTS
    return new


@pytest.fixture
def one_list(make):
    """The limit lowered to one, so that two entries are already too many to show together (A7)."""
    make.lists = 1


asks = pytest.mark.usefixtures("one_list")


def test_every_run_states_the_measured_budget(make):
    with make(MINT) as r:
        rid = r.start(Q, "kitchen", interactive=True)
        r.drive(rid)
        logged = next(e for e in r.events(rid) if e.type == "request").payload
    assert logged["budget"] == {"steps": 16, "seconds": 600.0}


@asks
def test_ask_restart_answer_finishes_the_same_run(make):
    with make(MINT) as r:
        rid = r.start(Q, "kitchen", interactive=True)
        assert r.drive(rid).status == "needs_clarification"
    with make() as r:                                   # another process, no model
        assert [o.id for o in r.waiting(rid).questions[0].options] == ["HB2", "HB1"]
        r.accept(rid, [{"question": 0, "text": "HB1"}])
    with make() as r:                                   # it stopped again before it could finish
        assert r.unfinished_answer(rid)
        env = r.drive(rid)
        assert (env.run_id, env.status, env.answer.sets[0].ids) == (rid, "answered", ["DS1"])
        assert r.drive(rid) == env and not r.unfinished_answer(rid)


@asks
def test_a_paused_run_is_finished_by_the_rules_with_the_switch_off(make, monkeypatch):
    with make(MINT) as r:
        rid = r.start(Q, "kitchen", interactive=True)
        r.drive(rid)
    monkeypatch.setenv("ARIADNE_AGENT_CLARIFY", "off")
    with make() as r:
        r.accept(rid, [{"question": 0, "text": "HB1"}])
        assert r.drive(rid).answer.sets[0].ids == ["DS1"]


def test_with_the_switch_off_nobody_is_asked(make, monkeypatch):
    monkeypatch.setenv("ARIADNE_AGENT_CLARIFY", "off")
    with make(MINT) as r:
        rid = r.start(Q, "kitchen", interactive=True)
        env = r.drive(rid)
        assert env.status == "answered" and not env.interpretations
        assert "ask_caller" not in r.model.shown[0][1]


def test_an_unknown_graph_starts_nothing(make):
    with make() as r:
        with pytest.raises(ValueError, match="the graphs are kitchen"):
            r.start(Q, "garage", interactive=False)
        assert r.readings() == []


# -- the commands ---------------------------------------------------------------- #


@asks
def test_a_person_is_asked_and_answers(make, capsys):
    typed = iter(["7", "2"])
    assert cli.run_ask(Q, None, runs=make(MINT), interactive=True, read=lambda prompt: next(typed)) == 0
    out = capsys.readouterr().out
    assert '"Garden Mint" is the name of 2 entries. Which one do you mean?' in out
    assert "1  Garden Mint (HB2)  herb  (2 results)" in out and "a  all of them, listed separately" in out
    assert "there is no choice 7." in out
    assert "Lamb Roast" in out and "Green Tea" not in out
    assert 'You chose Garden Mint (HB1) for "Garden Mint".' in out and "--switch r_" in out


@asks
@pytest.mark.parametrize("stop", ["", EOFError, KeyboardInterrupt])
def test_deciding_later_leaves_the_run_waiting(make, capsys, stop):
    def read(prompt):
        if stop == "":
            return ""
        raise stop
    assert cli.run_ask(Q, "kitchen", runs=make(MINT), interactive=True, read=read) == 0
    line = capsys.readouterr().out.strip().splitlines()[-1]
    assert "--answer r_" in line
    rid = line.split("--answer ")[1].split()[0]
    assert cli.run_answer(rid, [], runs=make()) == 0                    # shows the question again
    assert "Which one do you mean?" in capsys.readouterr().out
    assert cli.run_answer(rid, ["9"], runs=make()) == 1
    assert "Nothing was recorded" in capsys.readouterr().out
    assert cli.run_answer(rid, ["a"], runs=make()) == 0
    out = capsys.readouterr().out
    assert "Lamb Roast" in out and "Green Tea" in out and "every entry" in out
    assert cli.run_answer(rid, ["1"], runs=make()) == 1                 # one answer only
    assert "already has its answer" in capsys.readouterr().out


@asks
def test_an_answer_cut_short_is_finished(make, capsys):
    with make(MINT) as r:
        rid = r.start(Q, "kitchen", interactive=True)
        r.drive(rid)
        r.accept(rid, [{"question": 0, "text": "HB1"}])
    assert cli.run_answer(rid, ["2"], runs=make()) == 0
    out = capsys.readouterr().out
    assert "already had its answer" in out and "Lamb Roast" in out and "Green Tea" not in out


@asks
def test_piped_input_never_waits(make, capsys, monkeypatch):
    monkeypatch.setattr(sys, "stdin", io.StringIO("1\n"))

    def read(prompt):
        raise AssertionError("nobody is there to answer")
    assert cli.run_ask(Q, "kitchen", runs=make(MINT), read=read) == 0
    out = capsys.readouterr().out
    assert "No answer:" in out and out.count("--switch r_") == 2
    rid = out.split("--switch ")[1].split()[0]
    with make() as r:
        assert r.waiting(rid) is None


@pytest.mark.parametrize("interactive", [True, False])
def test_every_list_is_printed_and_nobody_is_asked(make, capsys, interactive):
    def read(prompt):
        raise AssertionError("nothing is asked")
    assert cli.run_ask(Q, "kitchen", runs=make(MINT), interactive=interactive, read=read) == 0
    out = capsys.readouterr().out
    assert out.startswith('"Garden Mint" is the name of 2 entries.') and "Lamb Roast" in out and "Green Tea" in out
    assert "For HB1 only:  uv run main.py --switch r_" in out and "For HB2 only:" in out
    rid = out.split("--switch ")[1].split()[0]
    assert cli.run_switch(rid, "HB1", runs=make()) == 0
    out = capsys.readouterr().out
    assert "Lamb Roast" in out and "Green Tea" not in out
    assert cli.run_readings(runs=make()) == 0
    assert "took every entry (every): your question does not say which" in capsys.readouterr().out


def test_the_command_with_the_switch_off_gives_the_answer_as_cited(make, capsys, monkeypatch):
    monkeypatch.setenv("ARIADNE_AGENT_CLARIFY", "off")
    assert cli.run_ask(Q, "kitchen", runs=make(MINT), interactive=True, read=lambda p: pytest.fail("asked")) == 0
    out = capsys.readouterr().out
    assert "Lamb Roast" in out and "Green Tea" in out and "is the name of" not in out and "--switch" not in out


def test_people_get_every_list_when_only_words_hint(make):
    with make(MINT, judge=[("HB2", "imported", "it is imported")]) as r:
        env = r.drive(r.start("Which dishes does imported Garden Mint season?", "kitchen", interactive=True))
        assert env.interpretations[0].by == "every" and r.model.judged == []


def test_switch_and_readings_commands(make, capsys):
    cli.run_ask("Which dishes does HB1 Garden Mint season?", "kitchen", runs=make(MINT), interactive=True)
    out = capsys.readouterr().out
    assert 'I took "Garden Mint" to mean Garden Mint (HB1), because your question writes HB1.' in out
    rid = out.split("--switch ")[1].split()[0]
    assert cli.run_switch(rid, "HB2", runs=make()) == 0
    assert "Green Tea" in capsys.readouterr().out
    assert cli.run_switch(rid, "HB9", runs=make()) == 1
    assert "it has HB1, HB2" in capsys.readouterr().out
    assert cli.run_readings(runs=make()) == 0
    out = capsys.readouterr().out
    assert "1  decided by identifier" in out and "1  decided by caller" in out and "other entries: HB2" in out


def test_the_names_are_only_a_convenience_when_switching(make, capsys):
    cli.run_ask("Which dishes does HB1 Garden Mint season?", "kitchen", runs=make(MINT), interactive=True)
    rid = capsys.readouterr().out.split("--switch ")[1].split()[0]
    r = make()
    r._clients["kitchen"] = object()                    # a store that cannot be read
    assert r.switch(rid, "HB2").answer.sets[0].ids == ["DS2", "DS3"]


@asks
def test_a_second_answer_is_refused(make):
    with make(MINT) as r:
        rid = r.start(Q, "kitchen", interactive=True)
        r.drive(rid)
        r.accept(rid, [{"question": 0, "text": "HB1"}])
        with pytest.raises(ResumeError) as exc:
            r.accept(rid, [{"question": 0, "text": "HB2"}])
    assert exc.value.code == "already_answered"


def test_the_commands_are_wired_and_need_no_store(tmp_path):
    env = {"PATH": "/usr/bin:/bin", "ARIADNE_AGENT_RUNS": str(tmp_path / "r.sqlite"), "HOME": str(tmp_path)}
    p = subprocess.run([sys.executable, str(REPO / "main.py"), "--readings"], cwd=tmp_path, env=env,
                       capture_output=True, text=True, timeout=300)
    assert p.returncode == 0 and "No run met a shared name." in p.stdout, p.stderr[-800:]
