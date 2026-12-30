#!/usr/bin/env python3
"""Free queries only read (Era 2, Step 15).

**Cypher.** The database enforces it: every query runs in a session with READ access, and Neo4j refuses a
write there, also inside ``CALL { }`` and in procedures. The check here refuses what such a session still
allows and a question never needs: reading files or addresses (``LOAD CSV``), stopping other queries, the
server's settings, and the list of running queries, which would show what the other ways are asking.

**Gremlin.** TinkerPop has no read-only session. The traversal source is rebound with ``ReadOnlyStrategy``,
but a script can step around that (``graph.addVertex``, ``g.withoutStrategies``) and Groovy can run any
code. So before a script is sent, every name in it must be on a list of reading steps; closures, string
interpolation, ``new``, and property access on objects cannot be written at all. What is not known is refused.
"""

from __future__ import annotations

import re
from collections.abc import Iterable


class NotAllowed(ValueError):
    """The query was not sent. The message says why, for the model."""


# --------------------------------------------------------------------------- #
# Cypher
# --------------------------------------------------------------------------- #

_CYPHER_QUOTED = re.compile(r"(?P<text>'(?:\\.|[^'\\])*'|\"(?:\\.|[^\"\\])*\")|(?P<name>`[^`]*`)|//[^\n]*|/\*.*?\*/", re.S)
#: ``\\u0027`` is read as a quote before the query is parsed, so it could end a text unseen
_ESCAPED = re.compile(r"\\u+[0-9A-Fa-f]{4}")
_SPACE = re.compile(r"\s+")
_CALL = re.compile(r"\bCALL\s+(`?[A-Za-z_][\w.`]*)(?=\s*(?:\(|YIELD\b|RETURN\b|;|$))", re.I)
_SHOW = re.compile(r"^\s*(?:EXPLAIN\s+|PROFILE\s+)?SHOW\s+(\w+\s*\w*)", re.I)
#: procedures that describe the schema or search an index
PROCEDURES = re.compile(r"^(db\.labels|db\.relationshipTypes|db\.propertyKeys|db\.schema\.\w+|db\.index\.\w+\.query\w+)$", re.I)
SHOWABLE = re.compile(r"^(ALL|INDEX|INDEXES|CONSTRAINT|CONSTRAINTS|FUNCTION|FUNCTIONS|PROCEDURE|PROCEDURES)\b", re.I)


def check_cypher(query: str) -> None:
    """Refuse what a READ session would still run and no question needs."""
    if _ESCAPED.search(query):
        raise NotAllowed("write the character itself, not its \\u code")
    text = _SPACE.sub(" ", _CYPHER_QUOTED.sub(lambda m: "''" if m["text"] else m["name"] or " ", query))
    if not text.strip(" ;'"):
        raise NotAllowed("the query is empty")
    if re.search(r"\bLOAD\s+CSV\b", text, re.I):
        raise NotAllowed("LOAD CSV reads files, not the graph")
    if re.search(r"\bTERMINATE\s+TRANSACTION", text, re.I):
        raise NotAllowed("a query cannot stop other queries")
    for m in _CALL.finditer(text):
        name = m.group(1).replace("`", "")
        if name.upper() not in ("YIELD", "RETURN") and not PROCEDURES.match(name):
            raise NotAllowed(f"the procedure {name} is not available; write the query with MATCH")
    m = _SHOW.match(text)
    if m and not SHOWABLE.match(m.group(1)):
        raise NotAllowed(f"SHOW {m.group(1).strip()} is about the server, not the graph")


# --------------------------------------------------------------------------- #
# Gremlin
# --------------------------------------------------------------------------- #

STEPS = frozenset("""
V E out in both outE inE bothE outV inV bothV otherV has hasLabel hasId hasKey hasValue hasNot is not and or where filter
values valueMap elementMap propertyMap properties id label key value project select by as from to path simplePath
cyclicPath tree count sum min max mean fold unfold group groupCount dedup order limit range skip tail sample coin union
coalesce choose option optional repeat times until emit loops local identity constant inject math store aggregate cap
sideEffect barrier match index map flatMap timeLimit with fail
asString asNumber asBool asDate dateAdd dateDiff toUpper toLower trim lTrim rTrim length substring replace split concat format
conjoin intersect combine merge difference disjunct product reverse any all none
toList toSet next hasNext iterate size explain profile
eq neq lt lte gt gte inside outside between within without negate typeOf
containing notContaining startingWith notStartingWith endingWith notEndingWith regex notRegex
""".split())
WRITES = frozenset("""addV addE drop property mergeV mergeE io write read call addVertex addEdge tx commit rollback
createIndex dropIndex""".split())
ENUMS: dict[str, frozenset[str]] = {k: frozenset(v.split()) for k, v in {
    "Order": "asc desc shuffle", "T": "id label key value", "Column": "keys values", "Scope": "local global",
    "Pop": "first last all mixed", "Direction": "OUT IN BOTH from to", "Pick": "any none unproductive",
    "Operator": "sum minus mult div min max assign and or addAll sumLong",
    "DT": "second minute hour day", "GType": "STRING INT LONG DOUBLE FLOAT BIGINT BIGDECIMAL BOOLEAN DATETIME LIST MAP SET NUMBER",
    "WithOptions": "tokens none ids labels keys values all list map", "Barrier": "normSack"}.items()}
_CLASSES = frozenset(ENUMS) | {"P", "TextP", "__"}
_BARE = frozenset().union(*(v for k, v in ENUMS.items() if k not in ("GType", "WithOptions"))) | {"true", "false", "null", "def", "g"}
_TOKEN = re.compile(r"""
    (?P<space>\s+|//[^\n]*|/\*.*?\*/)
  | (?P<string>'''.*?'''|'(?:\\.|[^'\\\n])*'|"(?!"")(?:\\.|[^"\\\n])*")
  | (?P<number>\d+(?:\.\d+)?[LlDdFfMmGgIi]?(?![\w]))
  | (?P<name>[A-Za-z_]\w*)
  | (?P<mark>[.(),;=\[\]\-])
""", re.X | re.S)


def _tokens(script: str) -> list[tuple[str, str]]:
    out, at = [], 0
    while at < len(script):
        m = _TOKEN.match(script, at)
        if m is None:
            c = script[at]
            if c in "{}":
                raise NotAllowed("lambdas ({ ... }) are not available; use steps instead, for example "
                                 "filter(__.values('p').is('x')) or where(...)")
            near = script[max(0, at - 15): at + 15].replace("\n", " ")
            raise NotAllowed(f"the character {c!r} cannot be used here (near {near!r}): write plain Gremlin steps, with text "
                             "in single quotes")
        at = m.end()
        kind = str(m.lastgroup)
        if kind == "string" and m.group()[0] == '"' and re.search(r"(?<!\\)\$", m.group()):
            raise NotAllowed("a $ in double quotes runs code in Groovy; put the text in single quotes")
        if kind != "space":
            out.append((kind, m.group()))
    return out


def check_gremlin(script: str, bound: Iterable[str] = ()) -> None:
    """Refuse a script that holds anything but reading steps, their arguments and local variables. ``bound`` names the lists that are sent
    beside the script."""
    if _ESCAPED.search(script):
        raise NotAllowed("write the character itself, not its \\u code")
    toks = _tokens(script)
    if not toks:
        raise NotAllowed("the query is empty")
    end = ("mark", ";")
    mine: set[str] = set(bound)
    for i, (kind, text) in enumerate(toks):
        before, after = toks[i - 1] if i else end, toks[i + 1] if i + 1 < len(toks) else end
        if kind == "mark" and text == "=":
            if before[0] != "name" or (i > 1 and toks[i - 2][1] == ".") or after[1] == "=":
                raise NotAllowed("= is only for giving a result a name, as in x = g.V()...toList()")
            continue
        if kind != "name":
            continue
        dotted, called = before[1] == ".", after[1] == "("
        if text in WRITES and (called or dotted):
            raise NotAllowed(f"{text} is not available: queries only read this graph")
        if called:
            if text.endswith("_") and text[:-1] in STEPS:
                raise NotAllowed(f"{text}() is the Python spelling; here it is __.{text[:-1]}()")
            if text not in STEPS:
                raise NotAllowed(f"{text}() is not a step that can be used here")
            if dotted and i > 1 and toks[i - 2][1] == "g" and text not in ("V", "E", "inject", "union"):
                raise NotAllowed(f"g.{text}() is not available; start with g.V()")
            continue
        if dotted:
            owner = toks[i - 2][1] if i > 1 else ""
            if text not in ENUMS.get(owner, ()) and text in STEPS:
                raise NotAllowed(f"a step needs brackets: .{text}()")
            if text not in ENUMS.get(owner, ()):
                raise NotAllowed(f"{owner}.{text} cannot be used here")
            continue
        if after[1] == "=":
            if text in _BARE | _CLASSES or text in ("graph", "this"):
                raise NotAllowed(f"{text} cannot be given a new meaning")
            mine.add(text)
            continue
        if text not in _BARE and text not in _CLASSES and text not in mine:
            raise NotAllowed(f"the name {text} is not known here; text needs quotes")


READ_ONLY = "g = g.withStrategies(ReadOnlyStrategy.instance())\n"

__all__ = ["NotAllowed", "READ_ONLY", "STEPS", "WRITES", "check_cypher", "check_gremlin"]
