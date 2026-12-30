#!/usr/bin/env python3
"""The five ways of answering of Era 2 Step 15, as sessions of the one agent loop.

=================  =========  ================================================================
way                store      tools
=================  =========  ================================================================
free-cypher        Neo4j      the look-ups, and ``run_cypher`` in place of the typed tools
free-gremlin       Gremlin    the look-ups, and ``run_gremlin`` in place of the typed tools
ariadne-neo4j      Neo4j      Ariadne as shipped (:func:`utils.agent.agent.open_session`)
ariadne-gremlin    Gremlin    Ariadne as shipped
ariadne-cypher     Neo4j      Ariadne as shipped, and ``run_cypher``
=================  =========  ================================================================

With ATT&CK and CAPEC together there are two more (:mod:`utils.study.layouts`): :func:`open_free_graphs` for a run that writes one
language for each of several databases, and the free Cypher way on one merged database. Both may use an earlier result in a query (``$set3``).

Nothing in :mod:`utils.agent` knows of this module. The free ways use the loop's own hooks: a toolbox, a
prompt, a checker. What is shared and what is not, with the reason for each answer check, is written in
``docs/era-2-expansion/step-15-ways.md``.
"""

from __future__ import annotations

import copy
import dataclasses
import json
import re
from collections.abc import Callable
from typing import Any

from utils.agent import errors as E
from utils.agent import loop as L
from utils.agent import prompt as P
from utils.agent.agent import _Labels, open_session
from utils.agent.answer import composer_for
from utils.agent.catalog import IMPLEMENTED, CardModel, Catalog, LabelModel, RelationModel, _fn
from utils.agent.handles import HandleStore, SetRecord
from utils.agent.log import Event
from utils.agent.loop import Verdict, cited, handles_exist
from utils.agent.multigraph import Graphs
from utils.agent.runner import ToolBox
from utils.agent.tools import Tools
from utils.agent.validator import _MISSING, Validator, _Facts, _key, _same
from utils.study.guard import NotAllowed
from utils.study.tables import CypherStore, GremlinStore, QueryFailed, Table, TableStore, bounded, entries_named, find_entries, is_empty, leaves, view

WAYS = {"free-cypher": "neo4j", "free-gremlin": "gremlin", "ariadne-neo4j": "neo4j", "ariadne-gremlin": "gremlin",
        "ariadne-cypher": "neo4j"}
FREE = ("free-cypher", "free-gremlin")
LOOKUPS = ("find_schema", "resolve_entity", "describe")
QUERY_TOOL = "run_query"        # the origin of a set that a free query made


# --------------------------------------------------------------------------- #
# The same card, with the names a query must use
# --------------------------------------------------------------------------- #


def as_stored(catalog: Catalog) -> Catalog:
    """The catalog with each link under the name the store has. The typed tools translate a card's name
    (``PartOf``) to the stored one (``PART_OF``) themselves; someone who writes the query has to be told it.
    ``expand``'s depth limit is not shown: it is no limit of a query."""
    m = catalog.model
    name = {r.name: (r.store_name or r.name) for r in m.relations.values()}
    rels = {name[r.name]: RelationModel(name[r.name], r.gloss, r.aliases, r.patterns, r.properties, name[r.name])
            for r in m.relations.values()}
    labels = {x.name: LabelModel(x.name, x.gloss, x.key, x.properties,
                                 [dataclasses.replace(o, relation=name[o.relation], repeating=False) for o in x.options])
              for x in m.labels.values()}
    return Catalog(CardModel(m.name, m.source_format, m.backend, labels, rels, 1, m.direction_source, None))


#: Words of the look-ups that point to a typed tool, and what they say to someone who writes queries.
_REWORDED = (("to expand or describe", "to describe, or use it in a query"),
             ("to describe or expand", "to describe, or use it in a query"),
             ("resolve_entity or expand", "resolve_entity or a query"))


def _reword(x: Any) -> Any:
    if isinstance(x, dict):
        return {k: (_say(v) if k in ("fix", "note", "detail") and isinstance(v, str) else _reword(v))
                for k, v in x.items() if k != "max_depth"}
    return [_reword(v) for v in x] if isinstance(x, list) else x


def _say(text: str) -> str:
    for a, b in _REWORDED:
        text = text.replace(a, b)
    return text


# --------------------------------------------------------------------------- #
# The query tool
# --------------------------------------------------------------------------- #


_QUOTED = re.compile(r"""'(?:\\.|[^'\\])*'|"(?:\\.|[^"\\])*"|//[^\n]*|/\*.*?\*/""", re.S)
#: Where a query uses an earlier result. A quoted text or a comment is matched first, and left as it is.
_USES_CYPHER = re.compile(_QUOTED.pattern + r"|\$(?P<set>set[_:]?(?P<n>\d+))\b", re.S)
_USES_GREMLIN = re.compile(_QUOTED.pattern + r"|(?<![\w.])\$?(?P<set>set[_:]?(?P<n>\d+))\b(?!\s*\()", re.S)


def _values(t: Table) -> list[Any]:
    """The single values of the first column: what a result that holds no entries is as a list."""
    got = [x for r in t.rows for x in leaves(r[0]) if x is not None and not isinstance(x, dict)] if t.columns else []
    return list(dict.fromkeys(got))


class QueryTool:
    """Runs one read-only query, keeps its whole result under a handle, and shows a bounded view of it."""

    def __init__(self, store: Any, backend: Any, handles: HandleStore, tables: TableStore, *, as_set: bool = False,
                 spelt: Callable[[str], list[str]] | None = None, lists: HandleStore | None = None, graph: str = "",
                 elsewhere: dict[str, str] | None = None) -> None:
        """``lists``: the sets of the run, when a query may use them (``$set3``). ``graph``: the graph it reads in a run over several, and
        ``elsewhere`` the tool that queries each of the others."""
        self.store, self.backend, self.handles, self.tables, self.as_set = store, backend, handles, tables, as_set
        self.spelt, self.lists, self.graph, self.elsewhere = spelt, lists, graph, elsewhere or {}
        self.name = f"run_{store.language.lower()}"

    @property
    def spec(self) -> dict[str, Any]:
        lang = self.store.language
        more = (" When a column holds entries, the handle can also be used as a set in the other tools: the set of the "
                "first such column.") if self.as_set else ""
        if self.lists is not None:
            more += " The query may use the entries of an earlier result or set as a list."
        spec = _fn(self.name, f"Run one read-only {lang} query on the graph{' ' + self.graph if self.graph else ''}. Returns a handle to the whole result and a "
                   "view of it: the number of rows, the kinds of entries it holds, and the first rows. An error of the "
                   "database comes back in full." + more, {"query": {"type": "string", "minLength": 1,
                                                                "description": f"one {lang} query"}}, ["query"])
        if self.graph:
            p = spec["function"]["parameters"]
            p["properties"] = {"graph": {"type": "string", "enum": [self.graph], "description": "the graph this call reads"}, **p["properties"]}
            p["required"] = ["graph", *p["required"]]
        return spec

    def __call__(self, query: str = "", **other: Any) -> dict[str, Any]:
        lang = self.store.language
        if self.graph and (g := other.pop("graph", self.graph)) != self.graph:      # one graph can be meant: a call without it is run
            return E.refusal("invalid_request", f"graph: {self.name} reads only the graph {self.graph!r}",
                             f"query {g!r} with {self.elsewhere[g]}" if g in self.elsewhere else f"send graph={self.graph!r}",
                             [E.problem("graph", g, [self.graph])])
        if other or not isinstance(query, str) or not query.strip():
            return E.refusal("invalid_request", f"{self.name} takes one argument, query, as text", "send the query as text",
                             [E.problem("query", query or sorted(other))])
        sent, lists, foreign = query, {}, []
        if self.lists is not None:
            sent, lists, foreign, unknown = self._earlier(query)
            if unknown:
                held = self.lists.handles()
                return E.refusal("invalid_request", f"the query uses {', '.join(unknown)}, and this run holds no such result",
                                 "use one you hold: " + ", ".join(held) if held else "this run holds no result yet: make one first",
                                 [E.problem("query", unknown, held)])
        try:
            t = self.store.run(sent, lists) if lists else self.store.run(sent)
        except NotAllowed as exc:
            return E.refusal("invalid_request", f"the query was not run: {exc}", "write it another way and run it again",
                             [E.problem("query", "")])
        except QueryFailed as exc:
            return E.refusal("invalid_request", bounded(str(exc)), f"this is what the database said: correct the {lang} and run it "
                             "again", [E.problem("query", "")])
        if all(is_empty(x) for r in t.rows for x in r):
            said = "the query ran and returned no rows" if not t.rows else "the query ran and returned only empty values"
            hints = t.hints + self._other_spellings(query) + [
                f"{h} holds entries of the graph {g!r}, and this query reads {self.graph!r}: carry it over with join" for h, g in foreign]
            if self.lists is not None and (m := re.search(r"""['"]\$?set[:_]?(\d+)['"]""", query)):
                hints.append(f"{m[0]} is only a text; without quotes, {'$' if lang == 'Cypher' else ''}set{m[1]} is the list of its entries")
            return E.refusal("empty", said, "check the direction of each link, the names, and the spelling of each value with "
                             "describe; if the query says what was asked, the graph holds nothing for it",
                             [], reason="no_rows", **({"warnings": hints} if hints else {}))
        find_entries(t, lambda texts: entries_named(self.backend, texts))
        kinds = list(dict.fromkeys(t.kinds.get(i, "") for i in t.ids))
        # over several graphs a result may go through join, which takes the entries that carry the key, whichever column holds them
        ids = list(dict.fromkeys(i for v in t.entries.values() for i in v)) if self.graph else t.ids
        rec = self.handles.put("|".join(k for k in kinds if k) or "result", ids, complete=not t.capped, query=query,
                               origin={"tool": QUERY_TOOL, "rows": len(t.rows), **({"lists": {k: len(v) for k, v in lists.items()}} if lists else {})})
        self.tables.put(rec.handle, t)
        return {"ok": True, **view(rec.handle, t), **({"graph": self.graph} if self.graph else {})}

    def _earlier(self, query: str) -> tuple[str, dict[str, list[Any]], list[tuple[str, str]], list[str]]:
        """``(query, lists, foreign, unknown)``: the query with each earlier result it uses written in one way, their entries, those of
        another graph, and handles this run doesn't hold. ``$set3`` in Cypher, ``set3`` in Gremlin; ``set_3`` and ``set:3`` are taken too."""
        assert self.lists is not None
        cypher, held = self.store.language == "Cypher", set(self.lists.handles())
        code = _QUOTED.sub(" ", query)
        own = set() if cypher else set(re.findall(r"\b(set_?\d+)\s*=(?!=)", code))           # a name the script gives itself
        lists: dict[str, list[Any]] = {}
        foreign, unknown = [], []

        def one(m: re.Match[str]) -> str:
            if m["set"] is None or m["set"] in own:
                return m[0]
            name, h = f"set{m['n']}", f"set:{m['n']}"
            if h not in held:
                unknown.append(h)
            elif name not in lists:
                rec, t = self.lists.get(h), self.tables.get(h)                                  # type: ignore[union-attr]
                lists[name] = list(rec.ids) if t is None else t.ids or _values(t)
                g = rec.origin.get("graph")
                if self.graph and g and g != self.graph and (t is None or t.ids):
                    foreign.append((h, g))
            return ("$" if cypher else "") + name

        sent = (_USES_CYPHER if cypher else _USES_GREMLIN).sub(one, query)
        return sent, lists, foreign, list(dict.fromkeys(unknown))

    def _other_spellings(self, query: str) -> list[str]:
        """An identifier the query writes as people do and the graph stores otherwise. The typed tools translate it."""
        out = []
        for x in list(dict.fromkeys(re.findall(r"'([^'\n]{1,80})'|\"([^\"\n]{1,80})\"", query)))[:10] if self.spelt else []:
            written = x[0] or x[1]
            if any(c.isdigit() for c in written) and (own := self.spelt(written)) != [written]:  # type: ignore[misc]
                out.append(f"the graph writes {written!r} as " + " or ".join(in_a_query(self.backend, own[:3]).values()))
        return out


def _held_as(backend: Any, ids: list[str]) -> dict[str, str]:
    """Each identifier the store has as it is written, with the words that find it."""
    held = backend.property_values(ids, tuple(backend.id_props)) if ids else {}
    return {i: f"{p} = '{i}'" for i in ids if (p := next((p for p in backend.id_props if str((held.get(i) or {}).get(p)) == i), None))}


def in_a_query(backend: Any, ids: list[str]) -> dict[str, str]:
    """How a query finds each of these entries: the property that holds the identifier, and its stored value."""
    held = _held_as(backend, ids)
    return {i: held.get(i) or f"{backend.id_props[-1]} = '{i}'" for i in ids}


# --------------------------------------------------------------------------- #
# The prompt of the free ways: Ariadne's, with the tools changed
# --------------------------------------------------------------------------- #

FREE_HEAD = (
    "You answer questions about one graph by calling tools. You write the {lang} queries yourself, and you never "
    "list a result's rows yourself: a query returns a handle (such as set:3) and a short view of the result, "
    "and the caller is given every row of each result you cite when you finish."
)
FREE_HOW = (
    "How to work\n"
    "1. Find where the question starts. Use resolve_entity for a name or an identifier the question writes. It also ranks "
    "entries by a description, so try it before you search the texts with queries.\n"
    "2. Find the link. Use find_schema with the question's own words, or describe a label, to see its "
    "relations, their directions, what each one reaches, and its properties.\n"
    "3. Query it. Use {tool}. Look at the view: do the kinds, the number of rows and the first rows fit the question? "
    "If not, or if there is an error, correct the query and run it again. You may run as many small queries as you need "
    "to find out how the graph is built before you write the one that answers. "
    "To read the properties of one entity, describe its id.\n"
    "4. End the run with exactly one exit, called alone."
)
FREE_EXITS = {
    "finish": (
        "finish(answer, handles): the results you hold answer the question. Write one or two sentences, and cite "
        "the handle of each result that is the answer. Put any property value you state in `values`. If a tool "
        "told you the result is empty and that is the honest answer, finish with no handles and say so: a result you cite as "
        "evidence, such as a count of 0 or what the entry is linked to instead, would be given to the caller as the answer."),
    "not_expressible": (
        "not_expressible(part, needs): the question asks for something this graph does not hold, or that no query on it "
        "can work out: a kind of thing, a link or a property that is not on the card. Say which part, and "
        "what would be needed. Use this exit instead of answering a narrower or a different question."),
}
ANSWER_QUERY = (
    "The query you cite\n"
    "- Its whole result is the answer, so it must return what was asked and nothing else. For entries, return each "
    "entry's identifier and name, each entry once. For a number, return the number. For a property, return its value.\n"
    "- Do not put a limit on it, unless the question asks for a number of entries. The view is short; the result is kept whole.\n"
    "- Leave out the entry the question starts from, unless it is part of what was asked.\n"
    "- If several entries share the name the question uses and it does not say which one, run the query for each of "
    "them and cite each result."
)

CYPHER_NOTES = """Writing Cypher (Neo4j 5.26, Cypher 5)
- An entry's identifier is {ids}. It is a property: do not use id() or elementId().
- The arrow matters. (a)-[:R]->(b) and (a)<-[:R]-(b) are different; describe shows which way each relation goes. Leave the arrow out only when the question means both ways.
- One entry can be reached by several paths. Use RETURN DISTINCT, and count(DISTINCT x).
- Text comparison is exact and case-sensitive. For parts of a text: toLower(n.name) CONTAINS 'word'.
- A property of type list holds several values: 'x' IN n.prop. A property an entry does not have is null; test it with IS NULL or IS NOT NULL.
- There is no GROUP BY and no HAVING: the other returned columns are the groups, and WITH ... WHERE filters after counting.
- "Without" and "not": WHERE NOT EXISTS {{ (a)-[:R]->(:Label) }}. The number of links: COUNT {{ (a)-[:R]->() }}. The length of a list: size(list).
- Several steps along one relation: (a)-[:R*1..5]->(b).
- One statement for each call, with the values written into it: there are no parameters, and APOC is not installed.
- If a query on an entry returns nothing, check the entry's identifier first, then the arrow, then the label at the other end.

Examples, on another graph (Bakery, Baker, Bread; (Bakery)-[:SELLS]->(Bread), (Baker)-[:WORKS_AT]->(Bakery), (Baker)-[:TRAINED]->(Baker))
- Which breads does bakery b7 sell?
  MATCH (:Bakery {{id: 'b7'}})-[:SELLS]->(x:Bread) RETURN DISTINCT x.id, x.name
- Who trained baker k2? (the arrow points at k2)
  MATCH (x:Baker)-[:TRAINED]->(:Baker {{id: 'k2'}}) RETURN DISTINCT x.id, x.name
- Which breads with rye are sold where baker k2 works, but not at bakery b7?
  MATCH (:Baker {{id: 'k2'}})-[:WORKS_AT]->(:Bakery)-[:SELLS]->(x:Bread) WHERE 'rye' IN x.grains AND NOT EXISTS {{ (:Bakery {{id: 'b7'}})-[:SELLS]->(x) }} RETURN DISTINCT x.id, x.name
- How many bakeries sell more than ten breads?
  MATCH (b:Bakery)-[:SELLS]->(x:Bread) WITH b, count(DISTINCT x) AS n WHERE n > 10 RETURN count(b) AS bakeries"""

GREMLIN_NOTES = """Writing Gremlin (TinkerPop 3.8 server, Groovy syntax, TinkerGraph)
- An entry's identifier is {ids}. It is a property: do not use hasId(), T.id or id(), which are the server's own numbers.
- The direction matters. out('R') follows the link, in('R') goes against it; describe shows which way each relation goes. Use both('R') only when the question means both ways.
- One entry can be reached by several paths. Use dedup() before you return or count.
- Inside a step, start with __. when the step is in, as, is, not or values: where(__.in('R')), where(__.not(__.out('R'))).
- Text comparison is exact and case-sensitive. For parts of a text: has('name', TextP.containing('word')), or has('name', TextP.regex('(?i)word')).
- A property of type list is stored as one list, so has('prop', 'x') does not look inside it. Use filter(__.values('prop').unfold().is('x')).
- by('prop') leaves out what an entry does not have. To keep the column: by(coalesce(__.values('prop'), constant(''))). Test with has('prop') or hasNot('prop').
- To name what you return: project('id', 'name').by('id').by('name'). To count for each entry: project('id', 'n').by('id').by(__.out('R').dedup().count()).
- To compare with an earlier step: as('a') ... where(neq('a')). To take another set away: where(__.not(__.in('R').has('id', 'x1'))).
- Several steps along one relation: repeat(__.out('R')).emit().times(5).dedup().
- Only reading steps can be used: no lambdas, no Java or Groovy calls. Order with order().by('name', desc).
- Misspelt names give an empty result and no error. If a query on an entry returns nothing, check the entry's identifier first, then the direction, then the label at the other end.

Examples, on another graph (Bakery, Baker, Bread; Bakery -SELLS-> Bread, Baker -WORKS_AT-> Bakery, Baker -TRAINED-> Baker)
- Which breads does bakery b7 sell?
  g.V().has('Bakery', 'id', 'b7').out('SELLS').hasLabel('Bread').dedup().project('id', 'name').by('id').by('name')
- Who trained baker k2? (the link points at k2)
  g.V().has('Baker', 'id', 'k2').in('TRAINED').hasLabel('Baker').dedup().project('id', 'name').by('id').by('name')
- Which breads with rye are sold where baker k2 works, but not at bakery b7?
  g.V().has('Baker', 'id', 'k2').out('WORKS_AT').out('SELLS').hasLabel('Bread').filter(__.values('grains').unfold().is('rye')).where(__.not(__.in('SELLS').has('id', 'b7'))).dedup().project('id', 'name').by('id').by('name')
- How many bakeries sell more than ten breads?
  g.V().hasLabel('Bakery').where(__.out('SELLS').hasLabel('Bread').dedup().count().is(gt(10))).count()"""

#: Way 5: Ariadne's prompt says that no query is ever written, which is not so here.
MIXED_HEAD = (P.HEAD.replace("You never write a query, and you never", "You never", 1).rstrip()
              + " One tool, run_cypher, runs a query you write: use it only for what the other tools cannot say.")
MIXED_NOTE = (
    "When to write a query\n"
    "- Use the other tools first: they check names, directions and kinds for you.\n"
    "- Use run_cypher when the question needs something they cannot do: a calculation, a comparison between entries, a "
    "condition on several links at once, a path of unknown length. Try it before you say not_expressible.\n"
    "- A result it returns can be cited like any other set.")


def id_words(backend: Any, catalog: Catalog) -> str:
    """Where a query finds the identifiers the look-ups give: ``its `id` ``, or the first a node has of several."""
    own = list(backend.id_props)
    if len(own) > 1:
        known = set(catalog.properties())
        own = [p for p in own if p in known] or own
    return "`" + "`, or where it has none `".join(own) + "`"


def notes_for(language: str, backend: Any, catalog: Catalog) -> str:
    text = {"Cypher": CYPHER_NOTES, "Gremlin": GREMLIN_NOTES}[language]
    ids = id_words(backend, catalog)
    return text.format(ids=ids) if language == "Cypher" else text.replace("{ids}", ids)


def list_notes(tools: list[QueryTool], catalogs: list[Catalog], joins: bool) -> str:
    """How a query uses an earlier result. Only for the ways over ATT&CK and CAPEC together."""
    said = ["Using an earlier result in a query",
            "- A query can use the entries of set:3 as a list, the list of their identifiers. You hold all of them, however many there are, so never write a long "
            "list out. It works with the result of any query and with every set that a look-up" + (" or join" if joins else "") + " returned.",
            "- If several columns of a result hold entries, the list is the first of these columns. If none does, it is the values of the first column."]
    for t, cat in zip(tools, catalogs, strict=True):
        own, where = [p.strip("`") for p in id_words(t.backend, cat).split("`, or where it has none `")], f" on the graph {t.graph}" if t.graph else ""
        if t.store.language == "Cypher":
            i = f"x.{own[0]}" if len(own) == 1 else f"coalesce({', '.join('x.' + p for p in own)})"
            said.append(f"- In Cypher{where} write $set3: MATCH (x)-[:R]->(y:Label) WHERE {i} IN $set3 RETURN DISTINCT ...")
        else:
            has = [f"has('{p}', within(set3))" for p in own]
            said.append(f"- In Gremlin{where} write set3, without $: g.V().{has[0] if len(has) == 1 else 'or(' + ', '.join('__.' + h for h in has) + ')'}.out('R')...")
    return "\n".join(said)


def _with_lists(notes: str) -> str:
    """The notes on Cypher say that there are no parameters: here there is one kind."""
    old = "there are no parameters, and"
    if old not in notes:
        raise ValueError("the notes on Cypher have changed: write this again")
    return notes.replace(old, "there are no parameters but the lists of earlier results (see below), and", 1)


def free_prompt_over(catalogs: dict[str, Catalog], specs: list[dict[str, Any]], tools: dict[str, QueryTool]) -> str:
    """:func:`free_prompt` for a run over several graphs: both cards and the notes on both languages, and Ariadne's words on going over."""
    langs = " and ".join(f"in {t.store.language} for the graph {g}" for g, t in tools.items())
    head = FREE_HEAD.replace("about one graph", "about several graphs", 1).replace("the {lang} queries yourself,", f"the queries yourself, {langs},", 1)
    several = P.SEVERAL.replace("A set belongs", "A set or result belongs", 1).replace("To use a set in", "To use one in", 1)
    notes = [notes_for(t.store.language, t.backend, catalogs[g]) for g, t in tools.items()]
    notes = [_with_lists(n) if t.store.language == "Cypher" else n for n, t in zip(notes, tools.values(), strict=True)]
    if langs not in head or "several graphs" not in head or "set or result" not in several:
        raise ValueError("the words this prompt is made from have changed: write it again")
    return "\n\n".join([
        head, "The graphs\n" + "\n\n".join(c.summary() for c in catalogs.values()) + "\n\n" + several,
        FREE_HOW.format(tool=" and ".join(f"{t.name} for the graph {g}" for g, t in tools.items())),
        "Tools\n" + "\n".join(P.tool_lines(specs)), *notes, list_notes(list(tools.values()), [catalogs[g] for g in tools], True), ANSWER_QUERY,
        "Exits\n" + "\n".join(f"- {FREE_EXITS[e]}" for e in ("finish", "not_expressible")), P.RULES]) + "\n"


def free_prompt(catalog: Catalog, specs: list[dict[str, Any]], tool: QueryTool, notes: str) -> str:
    """Ariadne's prompt, part for part (:func:`utils.agent.prompt.system_prompt`), for a run that writes queries."""
    lang = tool.store.language
    more = [] if tool.lists is None else [list_notes([tool], [catalog], False)]
    return "\n\n".join([
        FREE_HEAD.format(lang=lang), "The graph\n" + catalog.summary(), FREE_HOW.format(tool=tool.name),
        "Tools\n" + "\n".join(P.tool_lines(specs)), _with_lists(notes) if more else notes, *more, ANSWER_QUERY,
        "Exits\n" + "\n".join(f"- {FREE_EXITS[e]}" for e in ("finish", "not_expressible")), P.RULES]) + "\n"


def mixed_prompt(system: str, catalog: Catalog, specs: list[dict[str, Any]], notes: str) -> str:
    """Ariadne's own prompt with three changes: the head, the tool's line, and when and how to write a query."""
    old_tools = system[system.index("Tools\n"):system.index("\n\nExits\n")]
    out = system.replace(P.HEAD, MIXED_HEAD, 1).replace(
        old_tools, "Tools\n" + "\n".join(P.tool_lines(specs)) + "\n\n" + MIXED_NOTE + "\n\n" + notes, 1)
    if MIXED_HEAD not in out or MIXED_NOTE not in out:
        raise ValueError("Ariadne's prompt has changed: way 5 must be written again")
    return out


FREE_FINISH = copy.deepcopy(L.FINISH_SPEC)
FREE_FINISH["function"]["description"] = (
    "End the run with the answer. Cite the handles of the results that are the answer: the caller is given every row of "
    "each cited result, so do not list rows yourself. `values` holds any property values the answer states.")
FREE_NOT_EXPRESSIBLE = copy.deepcopy(L.NOT_EXPRESSIBLE_SPEC)
FREE_NOT_EXPRESSIBLE["function"]["description"] = (
    "Say that part of the question cannot be answered from this graph, and what would be needed. This ends the run.")


# --------------------------------------------------------------------------- #
# The answer checks
# --------------------------------------------------------------------------- #


def _texts(t: Table) -> list[str]:
    """What the result says that is no entry: the property values it read."""
    ids = {i for v in t.entries.values() for i in v}
    out = []
    for r in t.rows:
        for x in (y for c in r for y in leaves(c)):
            out += [str(v) for v in x["props"].values()] if isinstance(x, dict) else [] if x is None or str(x) in ids else [str(x)]
    return out


class TableValidator(Validator):
    """Ariadne's checks, for a run in which queries made some of the sets. A run without a query's result is
    checked by :class:`Validator` alone, unchanged."""

    tables: TableStore

    def _tables(self, records: list[SetRecord]) -> dict[str, Table]:
        return {r.handle: t for r in records if r.origin.get("tool") == QUERY_TOOL and (t := self.tables.get(r.handle)) is not None}

    # V3: a result with rows is not empty, also when it is a number and holds no entry
    def _v3(self, request: Any, args: dict[str, Any], records: list[SetRecord], facts: _Facts) -> Verdict | None:
        mine = self._tables(records)
        rest = [r for r in records if r.handle not in mine]
        return None if records and not rest else super()._v3(request, args, rest, facts)

    # V4: an identifier is allowed when any column of a cited result holds it; a value, when a result the run read holds it
    def _v4(self, request: Any, args: dict[str, Any], records: list[SetRecord], facts: _Facts) -> Verdict | None:
        every = self.tables.all()
        if not every:
            return super()._v4(request, args, records, facts)
        for h, t in self._tables(records).items():
            facts.named |= {i for v in every[h].entries.values() for i in v}
            facts.read_texts += _texts(t)
        facts.seen += " " + " ".join(_key(json.dumps(t.rows, ensure_ascii=False, default=str)) for t in every.values())
        left = [v for v in args.get("values") or [] if not (isinstance(v, dict) and self._in_a_result(v.get("value"), every))]
        return super()._v4(request, {**args, "values": left}, records, facts)

    @staticmethod
    def _in_a_result(value: Any, tables: dict[str, Table]) -> bool:
        def same(x: Any) -> bool:
            return any(_same(v, value) for v in [*x["props"].values(), x.get("name")]) if isinstance(x, dict) else _same(x, value)

        return value is not None and any(_same(c, value) if not isinstance(c, dict) else any(map(same, leaves(c)))
                                         for t in tables.values() for r in t.rows
                                         for cell in r for c in (cell, *(leaves(cell) if isinstance(cell, (list, dict)) else ())))

    def _confirmed(self, args: dict[str, Any], facts: _Facts) -> list[dict[str, Any]]:
        every = self.tables.all()
        out = super()._confirmed(args, facts)
        done = {(v["id"], v["property"]) for v in out}
        return out + [{"id": str(v.get("id")), "property": str(v.get("property")), "value": v["value"]}
                      for v in args.get("values") or [] if every and isinstance(v, dict) and v.get("value") is not None
                      and (str(v.get("id")), str(v.get("property"))) not in done and self._in_a_result(v["value"], every)
                      and facts.value(self._stored(str(v.get("id"))), str(v.get("property"))) is _MISSING]

    # V5: the kinds of a result are the kinds of every column
    def _v5(self, request: Any, args: dict[str, Any], records: list[SetRecord], facts: _Facts) -> Verdict | None:
        mine = self._tables(records)
        for h, t in mine.items():
            facts.kinds[h] = {t.kinds[i] for v in t.entries.values() for i in v if t.kinds.get(i)}
            if not facts.kinds[h]:
                return None                                 # a number or a value: no kinds, no evidence
        v = super()._v5(request, args, records, facts)
        if v is not None and not v.ok and v.refusal and mine:
            # Ariadne's V9 comes before V5, so that a finish which only reports an explained emptiness is not sent looking for a
            # set of the asked kind. V9 needs the typed steps; here the refusal says what to do in that case.
            v.refusal["fix"] = v.refusal["fix"].replace(
                "expand to that kind (to_label), then cite the set it returns", "return entries of that kind, then cite that result"
                + ("; or, if the graph holds none, finish with no handles and say so" if facts.empties else ""))
        return v

    # V10 reads the steps of expand; what a query followed is not known, as after a join of two graphs
    def _v10(self, request: Any, records: list[SetRecord], events: list[Event], handles: HandleStore) -> Verdict | None:
        return None if self.tables.all() else super()._v10(request, records, events, handles)


class FreeValidator(TableValidator):
    """The checks a free way gets: V2 to V5, and the part of V9 that needs no typed step."""

    def __call__(self, request: Any, args: dict[str, Any], events: list[Event], handles: HandleStore) -> Verdict:
        v = handles_exist(request, args, events, handles)                       # V2
        if not v.ok:
            return v
        records = [handles.get(h) for h in cited(args)]
        facts = _Facts(events)
        for step in (self._v3, self._v4):
            v2 = step(request, args, records, facts)
            if v2 is not None and (not v2.ok or v2.status == "insufficient"):
                return v2
        values = tuple(self._confirmed(args, facts))
        v2 = self._only_the_start(records, events, values) or self._v5(request, args, records, facts)
        return v2 or Verdict(True, "V5", facts.judged, values=values)

    def _only_the_start(self, records: list[SetRecord], events: list[Event], values: tuple[Any, ...]) -> Verdict | None:
        """V9 (a): the answer cites only the entry it started from, after a query about it came back empty."""
        if not records or values or any(r.origin.get("tool") != "resolve_entity" for r in records):
            return None
        calls = {e.payload["id"]: e.payload for e in events if e.type == "tool_call"}
        own = {_key(i) for r in records for i in r.ids} | {_key(r.origin.get("text")) for r in records}
        for e in reversed(events):
            c = e.payload.get("content") if e.type == "tool_result" else None
            if isinstance(c, dict) and c.get("reason") == "no_rows":
                asked = _key((calls.get(e.payload["id"]) or {}).get("arguments", {}).get("query"))
                if any(x in asked for x in own):
                    return Verdict(True, "V9", "the answer cites only the entity it started from, after a query about it "
                                   "returned nothing", status="insufficient", reason=str(c.get("detail")),
                                   related=tuple(r.handle for r in records))
        return None


# --------------------------------------------------------------------------- #
# The sessions
# --------------------------------------------------------------------------- #


def _composer(backend: Any, tables: TableStore) -> Callable[..., str]:
    """P4 for results of queries: the sentence, then every row; other sets as Ariadne lists them."""
    sets = composer_for(backend)

    def compose(request: Any, sentence: str, records: list[SetRecord]) -> str:
        plain = [r for r in records if r.origin.get("tool") != QUERY_TOOL]
        parts = [sets(request, sentence, plain)] if plain else [sentence.strip()]
        for r in records:
            t = tables.get(r.handle) if r not in plain else None
            if t is not None:
                parts.append("\n".join([" | ".join(t.columns) + f" ({len(t.rows):,} rows" + (", capped)" if t.capped else ")"),
                                        *("- " + " | ".join(_said(c) for c in row) for row in t.rows)]))
        return "\n\n".join(p for p in parts if p)

    return compose


def _said(c: Any) -> str:
    if isinstance(c, dict) and "~entry" in c:
        return f"{c['~entry']} {c.get('name') or ''}".strip()
    return c if isinstance(c, str) else json.dumps(c, ensure_ascii=False, default=str)


def store_for(backend: Any, catalog: Catalog) -> CypherStore | GremlinStore:
    """The free store over the same connection that Ariadne's own backend uses. ``catalog``: as stored."""
    if backend.name == "gremlin":
        return GremlinStore(backend, catalog.labels(), catalog.relations(), catalog.properties())
    return CypherStore(backend, catalog.labels())


def open_way(way: str, catalog: Catalog, backend: Any, handles: HandleStore, *, judge: Any, question: str,
             name_dataset: str | None = None, store: Any = None, lists: bool = False) -> tuple[L.Session, Any]:
    """The session of one way for one run, and the table store of its queries (``None`` for Ariadne as shipped). ``lists``: a free way
    may use earlier results in a query."""
    if way not in WAYS:
        raise ValueError(f"way must be one of {sorted(WAYS)}")
    if not question:
        raise ValueError("every way is told the question (rule L12 reads it)")
    if way not in FREE:
        session, tools = open_session(catalog, backend, handles, judge=judge, question=question, name_dataset=name_dataset)
        if way != "ariadne-cypher":
            return session, None
        tables = TableStore(handles.path, handles.run_id)
        tool = QueryTool(store or store_for(backend, as_stored(catalog)), backend, handles, tables, as_set=True,
                         spelt=tools.store_ids_for)
        session.box.add(tool.spec, tool)
        check = TableValidator.for_tools(tools, stop_rule=session.stop_rule, judge=session.check._judge)  # type: ignore[attr-defined]
        check.tables = tables
        session.check = check
        session.compose = _composer(backend, tables)
        session.system = mixed_prompt(str(session.system), catalog, L.specs_for(session.box, False),
                                      notes_for("Cypher", backend, catalog))
        session.prompt_hash = P.prompt_hash(session.system)
        return session, tables

    cat = as_stored(catalog)
    tools = Tools(cat, backend, handles, name_dataset=name_dataset, for_loop=True, question=question)
    tables = TableStore(handles.path, handles.run_id)
    tool = QueryTool(store or store_for(backend, cat), backend, handles, tables, spelt=tools.store_ids_for,
                     lists=handles if lists else None)
    box = ToolBox()
    for name, t in tools.toolbox().tools.items():
        if name in LOOKUPS:
            box.add(t.spec, _lookup(t.fn, tables, tools))
    box.add(tool.spec, tool)
    box.add(FREE_NOT_EXPRESSIBLE, lambda **kw: {"ok": True})        # an exit: the loop handles it
    check = FreeValidator.for_tools(tools, judge=judge)
    check.tables = tables
    system = free_prompt(cat, L.specs_for(box, False, finish_spec=FREE_FINISH), tool, notes_for(tool.store.language, backend, cat))
    return L.Session(box=box, handles=handles, check=check, stop_rule=check.stop_rule, system=system,
                     compose=_composer(backend, tables), finish_spec=FREE_FINISH, prompt_hash=P.prompt_hash(system),
                     offer_ask=False, wrap=False, extra={"result_form": "views"}), tables


def open_free_graphs(catalogs: dict[str, Catalog], backends: dict[str, Any], log_path: Any, run_id: str, *, judge: Any, question: str,
                     name_datasets: dict[str, str] | None = None, stores: dict[str, Any] | None = None,
                     keys_between: Callable[[str, str], list[Any]] | None = None) -> tuple[L.Session, TableStore, Callable[[], None]]:
    """A run that writes its own queries over several graphs, each in the language of its database: the free ways' look-ups, checks and
    prompt, in the frame of :func:`utils.agent.agent.open_graphs_session`, with the same tool ``join``."""
    if not question:
        raise ValueError("every way is told the question (rule L12 reads it)")
    if keys_between is None:
        from utils.planner.join_keys import value_keys_between as keys_between
    cats = {g: as_stored(c) for g, c in catalogs.items()}
    whole = HandleStore(log_path, run_id)
    own = {g: HandleStore(log_path, run_id, graph=g) for g in cats}
    typed = {g: Tools(cats[g], backends[g], own[g], name_dataset=(name_datasets or {}).get(g), for_loop=True, question=question) for g in cats}
    graphs, tables = Graphs(typed, whole, keys_between), TableStore(whole.path, run_id)
    runs = {g: (stores or {}).get(g) or store_for(backends[g], cats[g]) for g in cats}
    names = {g: f"run_{s.language.lower()}" for g, s in runs.items()}
    if len(set(names.values())) != len(names):
        raise ValueError("two graphs share a language: one tool can't tell them apart")
    tools = {g: QueryTool(runs[g], backends[g], own[g], tables, spelt=typed[g].store_ids_for, lists=whole, graph=g, elsewhere=names) for g in cats}

    offered, box = graphs.toolbox(IMPLEMENTED).tools, ToolBox()
    for name in LOOKUPS:
        box.add(offered[name].spec, _lookup_over(name, graphs, tables))
    for t in tools.values():
        box.add(t.spec, t)
    box.add(offered["join"].spec, _join(graphs))
    box.add(FREE_NOT_EXPRESSIBLE, lambda **kw: {"ok": True})        # an exit: the loop handles it

    # the checks read every graph of the run, as Ariadne's do
    def held(text: str) -> tuple[str, ...]:
        return tuple(dict.fromkeys(i for t in typed.values() for i in Validator.for_tools(t)._held(text)))

    def stored(written: str) -> tuple[str, ...]:
        return tuple(dict.fromkeys(i for t in typed.values() for i in t.store_ids_for(written)))

    def value(written: str, prop: str) -> Any:
        return next((v for t in typed.values() if (v := t.whole_value(written, prop)) is not None), None)

    check = FreeValidator(_Labels(cats), held_ids=held, store_ids=stored, judge=judge, whole=value)  # type: ignore[arg-type]
    check.tables = tables
    system = free_prompt_over(cats, L.specs_for(box, False, finish_spec=FREE_FINISH), tools)
    session = L.Session(box=box, handles=whole, check=check, stop_rule=check.stop_rule, system=system, compose=_composer(dict(backends), tables),
                        finish_spec=FREE_FINISH, prompt_hash=P.prompt_hash(system), offer_ask=False, wrap=False,
                        extra={"result_form": "views", "graphs": list(cats)})

    def close() -> None:
        for s in (whole, *own.values()):
            s.close()

    return session, tables, close


def _lookup_over(name: str, graphs: Graphs, tables: TableStore) -> Callable[..., dict[str, Any]]:
    """A look-up of a free way, in a run whose calls name their graph."""
    ask = graphs._call(name)

    def call(graph: Any = None, **kw: Any) -> dict[str, Any]:
        if graph not in graphs.tools:
            return ask(graph=graph, **kw)
        out = _lookup(lambda **k: ask(graph=graph, **k), tables, graphs.tools[graph])(**kw)
        return {**out, "graph": graphs.graph_of(out["handle"]) or graph} if out.get("ok") and out.get("handle") else out

    return call


def _join(graphs: Graphs) -> Callable[..., dict[str, Any]]:
    """Ariadne's ``join``. Its advice names ``expand``, and a set it makes comes with the words that find its entries in a query."""
    def join(set: Any = None, to_graph: Any = None) -> dict[str, Any]:  # noqa: A002 - the tool's own name
        out = graphs.join(set=set, to_graph=to_graph)
        if not out.get("ok"):
            return {**out, "fix": re.sub(r"^expand to (.+?) first, then join that set", r"query for \1 first, then join that result", str(out.get("fix") or ""))}
        ids = list(graphs.handles.get(out["handle"]).ids)
        return {**out, "in_a_query": list(in_a_query(graphs.tools[to_graph].backend, ids).values())} if len(ids) <= 3 else out

    return join


def _lookup(fn: Callable[..., dict[str, Any]], tables: TableStore, tools: Tools) -> Callable[..., dict[str, Any]]:
    """A look-up as a free way sees it: a query's result is described by its own view, no typed tool is named, and
    each entry comes with the words that find it in a query. The typed tools take any spelling of an identifier."""
    def call(**kw: Any) -> dict[str, Any]:
        target = kw["target"].strip() if isinstance(kw.get("target"), str) else ""
        t = tables.get(target)
        if t is not None:
            return {"ok": True, **view(target, t)}
        if len(tools.backend.id_props) > 1 and re.search(r"\d", target) and (own := entries_named(tools.backend, [target]).get(target)):
            kw["target"] = str(own["id"])                   # the other identifier of an entry, which only a query returns
        out = fn(**kw)
        out = _reword(out)
        if out.get("status") == "found" and len(out.get("ids") or []) <= 3:
            out["in_a_query"] = list(in_a_query(tools.backend, out["ids"]).values())
        elif shown := [c for k in ("candidates", "in_texts", "entries") for c in out.get(k) or [] if isinstance(c, dict) and "id" in c]:
            # one question to the store; only an identifier it writes otherwise is looked up (on a large graph that takes long)
            held = _held_as(tools.backend, list(dict.fromkeys(str(c["id"]) for c in shown)))
            for c in shown:
                c["in_a_query"] = held.get(str(c["id"])) or " or ".join(in_a_query(tools.backend, tools.store_ids_for(str(c["id"]))[:3]).values())
        elif out.get("kind") == "entity":
            out["in_a_query"] = list(in_a_query(tools.backend, tools.store_ids_for(str(out["id"]))[:3]).values())
        return out

    return call


__all__ = ["FREE", "QUERY_TOOL", "WAYS", "FreeValidator", "QueryTool", "TableValidator", "as_stored", "free_prompt", "mixed_prompt", "open_free_graphs",
           "open_way", "store_for"]
