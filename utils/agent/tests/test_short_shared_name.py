"""A two-letter name two entries carry is a shared name (Era 2, Steps 12 and 14 together).

Step 14 makes the look-up find names as short as "At"; Step 12 shows every entry of a shared name. Neither branch
passes this alone. Put it in ``utils/agent/tests/`` when both are merged.
"""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from utils.agent.catalog import catalog_for
from utils.agent.handles import HandleStore
from utils.agent.readings import Readings
from utils.agent.tools import Tools
from utils.planner.cards import load_source_cards
from utils.specialists.resolve import ladder

BOTH = {"S0110", "T1053.002"}


@pytest.fixture
def tools(tmp_path):
    card = load_source_cards().get("attack")
    if card is None or not any(e.entity_id in BOTH for e in ladder.exact_index("attack").entries):
        pytest.skip("the ATT&CK card or its names are not on this machine")
    handles = HandleStore(tmp_path / "runs.sqlite", "r")
    yield Tools(catalog_for(card), None, handles, for_loop=True)
    handles.close()


@pytest.mark.parametrize("text, kind", [("At", None), ("at", None), ("At", "Software"), ("At", "SubTechnique")])
def test_at_is_a_shared_name(tools, text, kind):
    args = {"text": text, **({"label": kind} if kind else {})}
    content = tools.toolbox().tools["resolve_entity"].fn(**args)
    events = [SimpleNamespace(type="request", payload={"question": f"Which groups use {text}?"}),
              SimpleNamespace(type="tool_call", payload={"id": "c1", "name": "resolve_entity", "arguments": args}),
              SimpleNamespace(type="tool_result", payload={"id": "c1", "name": "resolve_entity", "content": content})]
    assert [set(m.id for m in g.members) for g in Readings(catalog_for(load_source_cards()["attack"]), tools).shared(events)] == [BOTH]
