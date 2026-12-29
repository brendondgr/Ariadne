"""The switches of a sitting (scripts/era2_step11.py run): the shared-name lists and the protection.

An invented graph, a scripted model and a real run log. No model server and no database.
"""

from __future__ import annotations

import json
import os
from types import SimpleNamespace

import pytest

from scripts import era2_step11 as S
from utils.agent.tests import test_readings as TR
from utils.agent.tests import test_tools as TT


@pytest.fixture
def sitting(monkeypatch, tmp_path):
    TR.kitchen(monkeypatch)
    # ``main`` and ``cmd_run`` write these themselves: set here, so that they are put back afterwards
    monkeypatch.setenv("ARIADNE_AGENT_CLARIFY", "")
    monkeypatch.setenv("ARIADNE_GROUND_LADDER", "1")
    monkeypatch.setattr("utils.config.load_env", lambda *a, **k: None)
    monkeypatch.setattr("utils.llm.registry.load", lambda *a, **k: {"m": SimpleNamespace(name="m", reasoning_param=None)})

    class Model(TR.Model):
        served_model = "scripted"

    monkeypatch.setattr("utils.agent.runner.RegistryModel", lambda spec, **kw: Model(TR.MINT))
    monkeypatch.setattr("utils.planner.cards.load_source_cards", lambda *a, **k: {"kitchen": TR.CARD})
    monkeypatch.setattr("utils.agent.agent.backend_for", lambda catalog, client: TT.MemoryBackend())
    monkeypatch.setattr(S, "clients", lambda pool=4: {"kitchen": object()})
    items = tmp_path / "set.json"
    items.write_text(json.dumps([{"id": "q1", "question": TR.Q, "graphs": ["kitchen"]}]))

    def run(name, *flags, protect=""):
        monkeypatch.setenv("ARIADNE_UNTRUSTED_WRAP", protect)
        out = tmp_path / "out"
        assert S.main(["run", "--out", str(out), "--set", str(items), "--model", "m", "--lookups", "ladder",
                       "--workers", "1", "--name", name, *flags]) == 0
        data = json.loads((out / f"{name}.json").read_text())
        return data["meta"], data["rows"][0]
    return run


def test_a_sitting_runs_without_the_lists_unless_it_asks_for_them(sitting):
    meta, row = sitting("as_step_11")
    assert (meta["shared_names_on"], meta["protected"]) == (0, 0)
    assert row["status"] == "answered" and (row["shared_names"], row["names_read"], len(row["sets"])) == (False, 0, 1)

    meta, row = sitting("lists", "--shared-names", "on")
    assert (meta["shared_names_on"], meta["protected"]) == (1, 0)
    assert row["status"] == "answered" and (row["shared_names"], row["names_read"], len(row["sets"])) == (True, 1, 2)


def test_the_protection_is_read_from_the_run_and_does_not_move_the_lists(sitting):
    for flags, lists in (((), 0), (("--shared-names", "on"), 1)):
        meta, row = sitting(f"on{lists}", *flags, protect="1")
        assert (meta["shared_names_on"], meta["protected"], row["protected"]) == (lists, 1, True)


def test_every_other_command_keeps_the_lists_off(monkeypatch):
    seen = {}
    for cmd, argv in {"replay": ["--out", "x"], "faults": ["--out", "x"], "score": ["--out", "x"],
                      "runscore": ["--out", "x", "--set", "s"]}.items():
        monkeypatch.setenv("ARIADNE_AGENT_CLARIFY", "on")
        monkeypatch.setattr(S, f"cmd_{cmd}", lambda args, c=cmd: seen.setdefault(c, os.environ["ARIADNE_AGENT_CLARIFY"]) and 0)
        S.main([cmd, *argv])
    assert seen == dict.fromkeys(("replay", "faults", "score", "runscore"), "off")
