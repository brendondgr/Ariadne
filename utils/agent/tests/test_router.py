"""The router and the shared rules (docs/era-2-expansion/grounding-and-routing.md, G1-G6, R1-R11).

Every test here is named in that document's § 8.
"""

from __future__ import annotations

import inspect
import json

import pytest

from utils.agent import router as R
from utils.agent.router import Facts, route

SWITCHES = ("ARIADNE_GROUND_LADDER", "ARIADNE_GROUND_DECIDER", "ARIADNE_LINK_BY_MEANING",
            "ARIADNE_READING_CHECK", "ARIADNE_FAST_ROUTER")
FOUND = {"status": "found", "matches": [{"id": "T1", "label": "Technique", "name": "X", "how": "id"}], "rule": "L3"}
CANDS = {"status": "candidates", "matches": [{"id": "T1"}, {"id": "T2"}], "rule": "L7"}
AMBIG = {"status": "ambiguous", "matches": [{"id": "G1"}, {"id": "S1"}], "rule": "L6.4"}
GOOD = Facts(grounding=FOUND, relation_accepted=True, relation_rule="K3.kind", validator_ok=True,
             check={"ok": True, "failed": []}, result_empty=False)


@pytest.fixture()
def off(monkeypatch):
    for s in SWITCHES:
        monkeypatch.delenv(s, raising=False)


# -- G1 ---------------------------------------------------------------------


def test_all_switches_off_is_byte_identical(off, monkeypatch):
    """With every switch off, no Step 10 code runs: the three entry points are never reached."""
    from utils.agent import link_choice, reading_check
    from utils.planner.canonical import deterministic_fill
    from utils.planner.cards import load_source_cards
    from utils.specialists.resolve import ladder

    def boom(*a, **k):
        raise AssertionError("Step 10 code ran with every switch off")

    monkeypatch.setattr(ladder, "ground", boom)
    monkeypatch.setattr(link_choice, "choose", boom)
    monkeypatch.setattr(reading_check, "check", boom)
    monkeypatch.setattr(R, "route", boom)
    try:
        cards = load_source_cards()
    except Exception:  # noqa: BLE001 - no cards on this machine: nothing to run
        pytest.skip("no source cards")
    if not cards:
        pytest.skip("no source cards")
    for q in ("What mitigations address T1055?", "What is Process Injection?", "Which groups use Cozy Bear tools?",
              "What steps defend against T1055?"):
        form = deterministic_fill(q, cards)
        assert "ladder" not in form.sources and "link" not in form.sources and "route" not in form.sources
    assert not ladder.ladder_on() and not link_choice.link_on() and not reading_check.check_on() and not R.router_on()


def test_off_keeps_planner_prompt_and_tools(off, monkeypatch):
    """The model path's prompt and tool list do not depend on any Step 10 switch."""
    import hashlib

    from utils.planner import typed

    def fingerprint() -> str:
        text = json.dumps([getattr(typed, "PLANNER_TOOLS"), getattr(typed, "SYSTEM_PROMPT", ""),
                           inspect.getsource(typed).count("ARIADNE_GROUND"),
                           inspect.getsource(typed).count("ARIADNE_FAST_ROUTER")], sort_keys=True)
        return hashlib.sha256(text.encode()).hexdigest()

    before = fingerprint()
    for s in SWITCHES:
        monkeypatch.setenv(s, "1")
    assert fingerprint() == before
    src = inspect.getsource(typed)
    assert "ARIADNE_GROUND" not in src and "ARIADNE_FAST_ROUTER" not in src and "ARIADNE_LINK_BY_MEANING" not in src


# -- G2 ---------------------------------------------------------------------


def test_no_fast_answer_without_exact_evidence():
    for g in (CANDS, AMBIG, {"status": "none"}, {"status": "not_found"}, None):
        r = route(Facts(grounding=g, relation_accepted=True, validator_ok=True, result_empty=False))
        assert r.outcome != R.ANSWER_NOW, g
    assert route(Facts(grounding=FOUND, relation_accepted=False)).outcome != R.ANSWER_NOW


# -- G3 ---------------------------------------------------------------------


def test_every_non_answer_names_status_and_rule():
    cases = [Facts(grounding=CANDS), Facts(grounding=AMBIG), Facts(grounding={"status": "none"}),
             Facts(grounding={"status": "not_found"}), Facts(grounding=FOUND),
             Facts(grounding=FOUND, relation_accepted=True, validator_ok=False)]
    for f in cases:
        for mode in ("auto", "fast"):
            r = route(f, mode=mode)
            assert r.outcome != R.ANSWER_NOW and r.rule and r.reason
            assert r.hint.get("stopped_by") and r.hint.get("entity", {}).get("status")


# -- G4 ---------------------------------------------------------------------


def test_unfitted_rule_does_not_fire(monkeypatch):
    from utils.agent import link_choice, reading_check
    from utils.specialists.resolve import ladder

    monkeypatch.delenv("ARIADNE_GROUND_NONE", raising=False)
    assert ladder.none_rule() is None  # L8: § 7 holds no value, so the fitted rule cannot fire
    monkeypatch.setenv("ARIADNE_LINK_MARGIN", "")
    if link_choice.FITTED is None:
        assert link_choice.fitted() is None  # K6: refuses rather than accepts
    if reading_check.READ_BACK_MARGIN is None:
        assert "read_back" not in reading_check.SHIPPED


# -- G5 ---------------------------------------------------------------------


def test_decider_never_changes_status_or_acceptance():
    from utils.agent import link_choice
    from utils.specialists.resolve import ladder

    g = ladder.Grounding(ladder.CANDIDATES, "phrase", (
        ladder.Match("d", "A", "K", "a", "ranked", "", 2.0), ladder.Match("d", "B", "K", "b", "ranked", "", 1.0)))
    moved = ladder.reorder(g, ["B"])
    assert moved.status == g.status and [m.entity_id for m in moved.matches] == ["B", "A"]
    ch = link_choice.LinkChoice(link_choice.REFUSED, "K7.many")
    assert link_choice.reorder(ch, []).status == link_choice.REFUSED and not link_choice.reorder(ch, []).accepted


# -- G6 ---------------------------------------------------------------------


def test_result_carries_evidence_and_rule():
    r = route(Facts(grounding=FOUND, link={"status": "refused", "rule": "K6.floor", "options": []}))
    d = r.to_dict()
    assert d["rule"] == "R8" and d["hint"]["entity"]["matches"] and d["hint"]["relation"]["rule"] == "K6.floor"
    json.dumps(d)  # serialisable


# -- R1 ---------------------------------------------------------------------


def test_exactly_one_outcome_logged_with_rule():
    from utils.agent.log import EVENT_TYPES

    assert "fast_path" in EVENT_TYPES
    for f in (GOOD, Facts(grounding=CANDS), Facts(scan=True), Facts(grounding={"status": "not_found"})):
        r = route(f)
        assert r.outcome in R.OUTCOMES and r.rule.startswith("R")


# -- R2 ---------------------------------------------------------------------


def test_answer_now_needs_all_five():
    r = route(GOOD)
    assert r.outcome == R.ANSWER_NOW and r.rule == "R2"
    describe = route(Facts(grounding=FOUND, needs_relation=False, validator_ok=True, result_empty=False))
    assert describe.outcome == R.ANSWER_NOW


def test_each_condition_alone_blocks():
    from dataclasses import replace

    broken = [replace(GOOD, grounding=CANDS), replace(GOOD, grounding={**FOUND, "kind_mismatch": True}),
              replace(GOOD, relation_accepted=False), replace(GOOD, validator_ok=False),
              replace(GOOD, check={"ok": False, "failed": ["C2"]}),
              replace(GOOD, result_empty=True, empty_explained=False)]
    rules = [route(f).rule for f in broken]
    assert all(route(f).outcome != R.ANSWER_NOW for f in broken)
    assert rules == ["R7.go_on", "R2.1", "R8", "R2.3", "R2.4", "R2.5"]


# -- R3 ---------------------------------------------------------------------


def test_scan_shape_answers_as_today():
    r = route(Facts(scan=True))  # no grounding at all: the ladder is not consulted
    assert r.outcome == R.ANSWER_NOW and r.rule == "R3"


# -- R4, R5 -----------------------------------------------------------------


def test_not_found_declines_never_goes_on():
    for mode in R.MODES:
        r = route(Facts(grounding={"status": "not_found", "missing_ids": ["T9999"]}), mode=mode)
        assert r.outcome == R.ASK_OR_DECLINE and r.rule == "R4" and r.say == "not found"


def test_none_declines():
    r = route(Facts(grounding={"status": "none", "scores": [1.2]}))
    assert r.outcome == R.ASK_OR_DECLINE and r.rule == "R5" and r.hint["entity"]["scores"] == [1.2]


# -- R6 ---------------------------------------------------------------------


def test_explained_empty_is_answer():
    from dataclasses import replace

    r = route(replace(GOOD, result_empty=True, empty_explained=True))
    assert r.outcome == R.ANSWER_NOW and r.rule == "R6"


def test_unexplained_empty_goes_on():
    from dataclasses import replace

    f = replace(GOOD, result_empty=True, empty_explained=False)
    assert route(f).outcome == R.GO_ON
    assert route(f, mode="fast").outcome == R.ASK_OR_DECLINE


# -- R7 ---------------------------------------------------------------------


def test_ambiguous_asks_when_interactive():
    r = route(Facts(grounding=AMBIG), interactive=True)
    assert r.outcome == R.ASK_OR_DECLINE and r.rule == "R7.ask" and len(r.ask) == 2 and not r.say


def test_candidates_go_on_in_auto():
    r = route(Facts(grounding=CANDS))
    assert r.outcome == R.GO_ON and r.hint["entity"]["matches"]


def test_candidates_decline_in_fast():
    r = route(Facts(grounding=CANDS), mode="fast")
    assert r.outcome == R.ASK_OR_DECLINE and r.say == "not enough to answer" and len(r.ask) == 2


# -- R8 ---------------------------------------------------------------------


def test_found_without_relation_goes_on():
    r = route(Facts(grounding=FOUND, relation_accepted=False))
    assert r.outcome == R.GO_ON and r.rule == "R8"
    assert route(Facts(grounding=FOUND, relation_accepted=False), mode="fast").say == "not enough to answer"


# -- R9 ---------------------------------------------------------------------


def test_hint_is_typed():
    r = route(Facts(grounding=FOUND, link={"status": "none", "rule": "K5"}, handles=("h1",)))

    def typed(v):
        if isinstance(v, dict):
            return all(isinstance(k, str) and typed(x) for k, x in v.items())
        if isinstance(v, (list, tuple)):
            return all(typed(x) for x in v)
        return isinstance(v, (str, int, float, bool)) or v is None

    assert typed(r.hint) and set(r.hint) <= {"stopped_by", "entity", "relation", "check", "handles", "fast_result"}
    assert r.hint["handles"] == ["h1"]


# -- R10 --------------------------------------------------------------------


def test_fast_never_goes_on():
    for f in (GOOD, Facts(grounding=CANDS), Facts(grounding=FOUND), Facts(grounding=AMBIG), Facts(scan=True)):
        assert route(f, mode="fast").outcome != R.GO_ON


def test_thorough_always_goes_on():
    r = route(GOOD, mode="thorough")
    assert r.outcome == R.GO_ON and r.rule == "R10" and r.hint["fast_result"] == "R2"
    assert route(Facts(grounding=FOUND), mode="thorough").outcome == R.GO_ON


# -- R11 --------------------------------------------------------------------


def test_routing_is_deterministic():
    src = inspect.getsource(R)
    assert "import time" not in src and "random" not in src and "os.environ.get(\"ARIADNE_FAST_ROUTER\"" in src
    for f in (GOOD, Facts(grounding=CANDS), Facts(grounding=FOUND)):
        assert route(f).to_dict() == route(f).to_dict()
