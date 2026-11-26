"""The routed fast path (utils/agent/fast_path.py) on stub pipelines: no store, no model."""

from __future__ import annotations

import pytest

from utils.agent import fast_path as F
from utils.agent import router as R


def _cards():
    try:
        from utils.planner.cards import load_source_cards

        cards = load_source_cards()
    except Exception:  # noqa: BLE001
        cards = {}
    if not cards:
        pytest.skip("no source cards on this machine")
    return cards


def row(ids):
    return {"entity_ids": list(ids), "abstentions": [], "queries": [], "claims": []}


def test_strict_is_off_by_default(monkeypatch):
    monkeypatch.delenv("ARIADNE_FAST_STRICT", raising=False)
    assert not F.strict()
    monkeypatch.setenv("ARIADNE_FAST_STRICT", "1")
    assert F.strict()


def test_not_found_never_runs_the_pipeline(monkeypatch):
    cards = _cards()
    monkeypatch.setenv("ARIADNE_GROUND_LADDER", "1")
    calls = []
    out = F.answer("Which tactic contains T9198?", lambda q: calls.append(q) or row(["X"]), cards=cards)
    assert not calls and out["entity_ids"] == []
    assert out["rewrite"]["route"]["rule"] == "R4" and out["rewrite"]["route"]["say"] == "not found"


def test_candidates_decline_and_carry_the_hint(monkeypatch):
    cards = _cards()
    calls = []
    out = F.answer("Which groups use the quiet takeover of somebody's legitimate remote desktop session?",
                   lambda q: calls.append(q) or row(["X"]), cards=cards)
    route = out["rewrite"]["route"]
    assert not calls and route["outcome"] == R.ASK_OR_DECLINE and route["rule"].startswith("R7")
    assert route["hint"]["entity"]["status"] == "candidates" and route["ask"]


def test_todays_answer_stands_by_default_and_not_under_strict(monkeypatch):
    cards = _cards()
    monkeypatch.setenv("ARIADNE_GROUND_LADDER", "1")
    monkeypatch.delenv("ARIADNE_FAST_STRICT", raising=False)
    q = "What third-party write-ups and curious giveaways back up T1055?"
    alone = lambda _q: row(["T1055"])  # noqa: E731 - today's rules answer with the entity alone
    kept = F.answer(q, alone, cards=cards)
    assert kept["entity_ids"] == ["T1055"] and kept["rewrite"]["route"]["outcome"] == R.ANSWER_NOW
    monkeypatch.setenv("ARIADNE_FAST_STRICT", "1")
    held = F.answer(q, alone, cards=cards)
    assert held["entity_ids"] == [] and held["rewrite"]["route"]["rule"] == "R8"
    assert held["rewrite"]["withheld_ids"] == ["T1055"]


def test_the_wrapper_does_not_re_enter():
    assert F.INSIDE.get() is False
    seen = []
    F.answer("What is T1055?", lambda q: seen.append(F.INSIDE.get()) or row(["T1055"]), cards=_cards())
    assert seen and all(seen) and F.INSIDE.get() is False
