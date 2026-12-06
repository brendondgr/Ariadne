"""Step 8 live smoke: the tools against the loaded ATT&CK (Neo4j) and CAPEC (Gremlin) stores.

Read-only; nothing is loaded or wiped. Skipped when a store is unreachable.
"""

from __future__ import annotations

import os
from pathlib import Path

import pytest

pytestmark = pytest.mark.live

REPO = Path(__file__).resolve().parents[3]


@pytest.fixture(scope="module")
def views():
    from utils.config import load_env
    from utils.planner.cards import load_source_cards

    load_env()
    return load_source_cards(REPO / "data")


@pytest.fixture(scope="module")
def neo4j_driver(views):
    try:
        from neo4j import GraphDatabase

        drv = GraphDatabase.driver(os.environ["NEO4J_URI"], auth=(os.environ["NEO4J_USER"],
                                                                 os.environ["NEO4J_PASSWORD"]),
                                   notifications_min_severity="OFF")
        drv.verify_connectivity()
    except Exception as exc:  # noqa: BLE001
        pytest.skip(f"Neo4j store unreachable: {exc}")
    yield drv
    drv.close()


@pytest.fixture(scope="module")
def gremlin_client(views):
    try:
        from gremlin_python.driver import client as gc
        from gremlin_python.driver.serializer import GraphSONSerializersV3d0

        cli = gc.Client(os.environ["GREMLIN_URI"], "g", message_serializer=GraphSONSerializersV3d0())
        if cli.submit("g.V().limit(1).count()").all().result(timeout=10)[0] == 0:
            pytest.skip("Gremlin store is empty")
    except pytest.skip.Exception:
        raise
    except Exception as exc:  # noqa: BLE001
        pytest.skip(f"Gremlin store unreachable: {exc}")
    yield cli
    cli.close()


def _tools(view, client, tmp_path):
    from utils.agent.catalog import catalog_for
    from utils.agent.handles import HandleStore
    from utils.agent.tools import Tools, backend_for

    cat = catalog_for(view)
    return Tools(cat, backend_for(cat, client), HandleStore(tmp_path / "h.db", "live"))


def test_cypher_store_expand_view_and_wrong_direction(views, neo4j_driver, tmp_path):
    t = _tools(views["attack"], neo4j_driver, tmp_path)
    r = t.call("resolve_entity", {"text": "Windows Management Instrumentation"})
    assert r["ok"] and r["status"] == "found" and r["total"] == 1
    out = t.call("expand", {"from": r["handle"], "relation": "uses", "to_label": "Group"})
    assert out["ok"] and out["total"] > 0 and out["sample"] and out["handle"].startswith("set:")
    assert out["reading"] == "the groups that use this technique"
    wrong = t.call("expand", {"from": r["ids"], "relation": "USES", "direction": "out"})
    assert wrong["code"] == "empty" and wrong["reason"] == "direction_reversed"
    assert "only as direction=in" in wrong["fix"] and "USES in -> Group" in wrong["fix"]


def test_gremlin_store_expand_view_depth_and_wrong_direction(views, gremlin_client, tmp_path):
    t = _tools(views["capec"], gremlin_client, tmp_path)
    r = t.call("resolve_entity", {"text": "SQL Injection", "label": "AttackPattern"})
    assert r["ok"] and r["status"] == "found"
    weak = t.call("expand", {"from": r["handle"], "relation": "EXPLOITS_WEAKNESS"})
    assert weak["ok"] and weak["total"] > 0 and weak["kind"] == "Weakness"
    one = t.call("expand", {"from": r["handle"], "relation": "ChildOf", "direction": "in"})
    two = t.call("expand", {"from": r["handle"], "relation": "ChildOf", "direction": "in", "depth": 2})
    assert one["ok"] and two["ok"] and two["total"] >= one["total"] > 0
    wrong = t.call("expand", {"from": r["ids"], "relation": "EXPLOITS_WEAKNESS", "direction": "in"})
    assert wrong["code"] == "empty" and wrong["reason"] == "direction_reversed"
    assert "EXPLOITS_WEAKNESS out -> Weakness" in wrong["fix"]  # card names, not the store's


def test_cypher_store_filter_and_property_values(views, neo4j_driver, tmp_path):
    from utils.agent.catalog import catalog_for
    from utils.agent.handles import HandleStore
    from utils.agent.tools import Tools, backend_for

    cat = catalog_for(views["attack"])
    store = HandleStore(tmp_path / "h.db", "r1")
    tools = Tools(cat, backend_for(cat, neo4j_driver), store)
    ent = tools.call("describe", {"target": "T1059"})
    assert ent["ok"] and ent["properties"]["name"] == "Command and Scripting Interpreter"
    assert isinstance(ent["properties"]["x_mitre_platforms"], list)
    subs = tools.call("expand", {"from": ["T1059"], "relation": "HAS_SUBTECHNIQUE", "direction": "out"})
    assert subs["ok"] and subs["total"] > 5
    win = tools.call("filter", {"set": subs["handle"], "property": "x_mitre_platforms", "op": "contains",
                                "value": "Windows"})
    assert win["ok"] and 0 < win["total"] < subs["total"] and win["kept"] + 0 == win["total"]
    held = store.get(win["handle"]).ids
    vals = tools.backend.property_values(list(store.get(subs["handle"]).ids), ("x_mitre_platforms",))
    assert set(held) == {i for i, v in vals.items() if "Windows" in (v.get("x_mitre_platforms") or [])}
    none = tools.call("filter", {"set": subs["handle"], "property": "x_mitre_platforms", "op": "contains",
                                 "value": "windows"})
    assert none["code"] == "empty" and "Windows" in none["fix"]       # exact: the fix lists the values held
    store.close()


def test_gremlin_store_filter_property_values_and_a_value_look_up(views, gremlin_client, tmp_path):
    from utils.agent.catalog import catalog_for
    from utils.agent.handles import HandleStore
    from utils.agent.tools import Tools, backend_for

    cat = catalog_for(views["capec"])
    store = HandleStore(tmp_path / "h.db", "r1")
    tools = Tools(cat, backend_for(cat, gremlin_client), store)
    ent = tools.call("describe", {"target": "capec:attack-pattern:1"})
    assert ent["ok"] and ent["properties"]["Abstraction"] == "Standard"       # the store's list-of-one is unwrapped
    entry = tools.call("resolve_entity", {"text": "1078.001", "label": "TaxonomyEntry"})
    assert entry["status"] == "found" and entry["match"] == "store_value"
    assert entry["ids"] == ["capec:taxonomy:ATTACK:1078.001"]
    pats = tools.call("expand", {"from": entry["handle"], "relation": "MAPS_TO", "direction": "in"})
    assert pats["ok"] and pats["kind"] == "AttackPattern"
    kids = tools.call("expand", {"from": ["capec:attack-pattern:1"], "relation": "MAPS_TO", "direction": "out"})
    att = tools.call("filter", {"set": kids["handle"], "property": "taxonomy_name", "op": "=", "value": "ATTACK"})
    assert att["ok"] and all(i.startswith("capec:taxonomy:ATTACK:") for i in store.get(att["handle"]).ids)
    store.close()


def test_with_the_ladder_a_written_id_binds_to_the_entity_the_store_holds(views, neo4j_driver, gremlin_client,
                                                                          tmp_path, monkeypatch):
    from utils.agent.catalog import catalog_for
    from utils.agent.handles import HandleStore
    from utils.agent.tools import Tools, backend_for

    monkeypatch.setenv("ARIADNE_GROUND_LADDER", "1")
    cat = catalog_for(views["attack"])
    store = HandleStore(tmp_path / "a.db", "r1")
    tools = Tools(cat, backend_for(cat, neo4j_driver), store)
    got = tools.call("resolve_entity", {"text": "T1059"})
    assert got["status"] == "found" and got["kind"] == "Technique" and got["ids"] == ["T1059"]
    store.close()
    cat = catalog_for(views["capec"])
    store = HandleStore(tmp_path / "c.db", "r1")
    tools = Tools(cat, backend_for(cat, gremlin_client), store)
    got = tools.call("resolve_entity", {"text": "CAPEC-174"})
    assert got["status"] == "found" and got["ids"] == ["capec:attack-pattern:174"]
    out = tools.call("expand", {"from": ["CAPEC-174"], "relation": "ChildOf", "direction": "out"})     # the analyst's id
    assert out["ok"] and out["total"] >= 1
    assert tools.call("describe", {"target": "CAPEC-174"})["properties"]["name"]
    store.close()
