"""Free queries only read: what is refused before it is sent, and what the databases refuse themselves.

The last tests write to real servers and run only against throwaway ones: set ``STEP15_THROWAWAY_NEO4J`` (with
``STEP15_THROWAWAY_PASSWORD``) and ``STEP15_THROWAWAY_GREMLIN`` to addresses nobody else uses."""

from __future__ import annotations

import os
from types import SimpleNamespace
from typing import Any

import pytest

from utils.study import tables as T
from utils.study.guard import READ_ONLY, NotAllowed, check_cypher, check_gremlin

GOOD_GREMLIN = [
    "g.V().has('Bread', 'id', 'b7').out('SELLS').dedup().project('id', 'name').by('id').by('name')",
    "g.V().hasLabel('Bread').filter(__.values('grains').unfold().is('rye')).count()",
    "x = g.V().hasLabel('Bread').toList(); g.V(x).in('SELLS').dedup().values('id')",
    "def x = g.V().hasLabel('Bread').id().toList()\ng.V(x).count()",
    "g.V().order().by('name', desc).limit(3)", "g.V().order().by('name', Order.desc).limit(3)",
    "g.V().has('name', TextP.regex('(?i)rye {2}$'))  // a comment with { and new File\n.valueMap(true)",
    "g.V().has('age', P.gt(-3.5d)).group().by(label).by(count())", "g.V().where(__.not(__.in('SELLS').has('id', 'drop()')))",
    "g.V().groupCount().by('name').order(local).by(values, desc)", "g.V().has('id', within(['a', 'b']))",
    "g.V().repeat(__.out('R')).emit().times(5).dedup().path().by('name')",
    "g.V().choose(__.has('a'), constant(1), constant(0)).sum()"]
BAD_GREMLIN = [
    "g.addV('X')", "g.V().drop()", "g.V().property('a', 1)", "g.V().addE('R').to(__.V(1))", "g.mergeV([id: 1])", "g.V().mergeE([a: 1])",
    "graph.addVertex('X')", "graph.traversal().addV('X')", "g.withoutStrategies(ReadOnlyStrategy).addV('X')",
    "g.withoutStrategies(ReadOnlyStrategy).V()", "g.getGraph().addVertex()", "g.graph.addVertex()", "g.V().next().property('a', 1)",
    "g.V().next().remove()", "g.io('x').write()", "g.call('x')", "g = graph.traversal(); g.V()", "def g = 1", "__ = 1",
    "new File('/etc/passwd').text", "'ls'.execute()", "'a'.class", "['ls'].execute()", "x = 'a'; x.class", "g.V().class",
    "g.V().map{ it.get() }", "g.V().sideEffect{ graph.addVertex() }", "g.V().has('a', \"${graph.addVertex()}\")", "g.V().has('a', \"$graph\")",
    "@Grab('x') g.V()", "System.exit(0)", "Runtime.getRuntime()", "java.lang.System.exit(0)", "import java.io.File", "evaluate('1')",
    "Eval.me('1')", "this.x", "g.tx().commit()", "g.V().iterate(); graph.tx()", "g.with('evaluationTimeout', 1).V()", "T.metaClass",
    "g.V().has(/a/, 1)", "", "  // only a comment", "g.V().values(name)", '"""a ${1}"""', "x.y = 1", "g::V", "g.V().&next", "g.V().has('\\u0027, 1)')"]
BAD_CYPHER = ["", "// nothing", "LOAD CSV FROM 'file:///etc/passwd' AS l RETURN l", "match (n) load   csv from 'x' as l return l",
              "TERMINATE TRANSACTION 'x'", "SHOW TRANSACTIONS", "SHOW TRANSACTIONS YIELD * TERMINATE TRANSACTIONS 'x'", "SHOW SETTINGS",
              "CALL dbms.listConfig()", "CALL db.clearQueryCaches()", "CALL `dbms`.`listConfig`()", "CALL db.createLabel('X')",
              "CALL /* db.labels */ dbms.listConfig() YIELD name RETURN name", "SHOW CURRENT USER", "CALL // db.labels()\n dbms.listConfig()",
              "RETURN '\\u0027 AS a LOAD CSV FROM \\u0027x' AS b", "MATCH (`a'b`) CALL dbms.listConfig() RETURN 'x'"]
GOOD_CYPHER = ["MATCH (n:Bread) RETURN n.id", "MATCH (n) WHERE n.name = 'LOAD CSV' RETURN n", "CALL db.labels()", "CALL db.schema.visualization()",
               "MATCH (n) CALL (n) { MATCH (n)--(m) RETURN count(m) AS c } RETURN c", "CALL { MATCH (n) RETURN n } RETURN n", "SHOW INDEXES",
               "MATCH (n) RETURN n.show, n.call // SHOW SETTINGS"]


@pytest.mark.parametrize("script", GOOD_GREMLIN)
def test_reading_gremlin_is_let_through(script):
    check_gremlin(script)


@pytest.mark.parametrize("script", BAD_GREMLIN)
def test_anything_else_in_gremlin_is_refused(script):
    with pytest.raises(NotAllowed):
        check_gremlin(script)


def test_the_python_spelling_is_named():
    with pytest.raises(NotAllowed, match=r"__\.or\(\)"):
        check_gremlin("g.V().or_(__.has('a'), __.has('b'))")


@pytest.mark.parametrize("query", GOOD_CYPHER)
def test_reading_cypher_is_let_through(query):
    check_cypher(query)


@pytest.mark.parametrize("query", BAD_CYPHER)
def test_what_a_read_session_would_still_run_is_refused(query):
    with pytest.raises(NotAllowed):
        check_cypher(query)


class _Driver:
    def __init__(self) -> None:
        self.kw: dict[str, Any] = {}

    def session(self, **kw: Any) -> "_Driver":
        self.kw = kw
        return self

    def __enter__(self) -> "_Driver":
        return self

    def __exit__(self, *exc: Any) -> None: ...

    def run(self, query: Any) -> Any:
        from neo4j.exceptions import ClientError

        exc = ClientError()
        exc._message, exc._neo4j_code = "Writing in read access mode not allowed.", "Neo.ClientError.Statement.AccessMode"
        raise exc


def test_cypher_always_runs_in_a_read_session_and_its_error_comes_back():
    d = _Driver()
    store = T.CypherStore(SimpleNamespace(driver=d, database=None, id_props=("id",)), ["Bread"])
    with pytest.raises(T.QueryFailed, match="read access mode"):
        store.run("CREATE (n:X)")
    assert d.kw["default_access_mode"] == "READ"


def test_a_refused_script_is_never_sent_and_a_good_one_goes_read_only():
    sent = []

    class Client:
        def submit(self, script: str) -> Any:
            sent.append(script)
            return SimpleNamespace(all=lambda: SimpleNamespace(result=lambda timeout: [3]))

    store = T.GremlinStore(SimpleNamespace(client=Client(), id_props=("id",)), ["Bread"], ["SELLS"], ["name"])
    with pytest.raises(NotAllowed):
        store.run("g.addV('X')")
    assert sent == []
    assert store.run("g.V().count()").rows == [[3]] and sent == [READ_ONLY + "g.V().count()"]


# -- real servers ----------------------------------------------------------------------------- #

NEO4J, GREMLIN = os.environ.get("STEP15_THROWAWAY_NEO4J"), os.environ.get("STEP15_THROWAWAY_GREMLIN")
WRITES = ["CREATE (n:ZZ) RETURN n", "MERGE (n:ZZ {a: 1})", "MATCH (n) SET n.zz = 1", "MATCH (n) REMOVE n.name", "MATCH (n) DETACH DELETE n",
          "CALL { CREATE (n:ZZ) } RETURN 1", "MATCH (n) CALL (n) { SET n.zz = 1 } IN TRANSACTIONS", "CREATE INDEX zz FOR (n:ZZ) ON (n.a)",
          "CREATE USER zz SET PASSWORD 'abcdefgh1'", "ALTER CURRENT USER SET PASSWORD FROM 'a' TO 'b2345678'",
          "FOREACH (i IN [1] | CREATE (:ZZ))", "DROP DATABASE neo4j", "EXPLAIN CREATE (n:ZZ)"]


@pytest.mark.skipif(not NEO4J, reason="no throwaway Neo4j")
@pytest.mark.parametrize("query", WRITES)
def test_neo4j_itself_refuses_every_write(query):
    from neo4j import GraphDatabase

    with GraphDatabase.driver(NEO4J, auth=("neo4j", os.environ["STEP15_THROWAWAY_PASSWORD"])) as d:
        def state() -> Any:
            with d.session() as s:
                return s.run("MATCH (n) RETURN count(n) AS n, count(n.name) AS names, count(n.zz) AS zz").single().data()

        before = state()
        store = T.CypherStore(SimpleNamespace(driver=d, database=None, id_props=("id",)), [])
        if query.startswith("EXPLAIN"):
            assert store.run(query).rows == []
        else:
            with pytest.raises((T.QueryFailed, NotAllowed)):
                store.run(query)
        assert state() == before


@pytest.mark.skipif(not GREMLIN, reason="no throwaway Gremlin server")
def test_the_gremlin_server_refuses_writes_that_pass_no_check():
    """The second wall: the strategy, for a write the name check would have let through."""
    from gremlin_python.driver import client
    from gremlin_python.driver.protocol import GremlinServerError

    c = client.Client(GREMLIN, "g")
    try:
        before = c.submit("g.V().count()").all().result(timeout=30)
        for q in ("g.addV('ZZ')", "g.V().limit(1).property('zz', 1)", "g.V().drop()", "g.V().limit(1).addE('R').to(__.V().limit(1))"):
            with pytest.raises(GremlinServerError, match="not read only"):
                c.submit(READ_ONLY + q).all().result(timeout=30)
        assert c.submit("g.V().count()").all().result(timeout=30) == before
    finally:
        c.close()
