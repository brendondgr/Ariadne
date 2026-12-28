#!/usr/bin/env python3
"""Readers: a graph in some source format -> :class:`utils.kg_builder.external.SourceGraph`.

* ``simplekg``: CypherBench's own file format (one JSON file per graph).
* ``neo4j-dump``: a Neo4j dump file. It is restored into a container of its own, read, and the container
  and its volume are removed again.
* ``canonical``: canonical files made elsewhere in Ariadne's contract (a Synapse graph; ATT&CK).
* ``canonical-objects``: the same, with every link that is a fact of its own in the source turned into a
  node, as STIX writes relationships.

A reader keeps what the source has. Every renaming and value rule is in ``external.normalise``.
"""

from __future__ import annotations

import fcntl
import json
import os
import subprocess
import tempfile
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

from neo4j.exceptions import ServiceUnavailable, SessionExpired

from utils.kg_builder.external import SourceError, SourceGraph, SourceLink, SourceNode
from utils.kg_builder.io import read_jsonl


def read_simplekg(location: str, **_: Any) -> SourceGraph:
    """CypherBench's file. Each node carries its name and the properties the graph's schema lists, as
    the benchmark's own Neo4j copy does; aliases and descriptions are not in that schema, so they are
    left out for every system alike."""
    d = json.loads(Path(location).read_text(encoding="utf-8"))
    nodes = [SourceNode(e["eid"], (e["label"],), {"name": e["name"], **{k: v for k, v in e["properties"].items()
                                                                          if v is not None}}) for e in d["entities"]]
    links = [SourceLink(r["label"], r["subj_id"], r["obj_id"],
                        {k: v for k, v in r["properties"].items() if v is not None}, str(r.get("rid", "")))
             for r in d["relations"]]
    return SourceGraph(nodes, links)


def stable_key(element_id: str) -> str:
    """``4:<database id>:80`` -> ``4:80``: every restore of the same dump gets a new random database id."""
    first, _, rest = element_id.partition(":")
    return f"{first}:{rest.rpartition(':')[2]}"


def read_neo4j(location: str, *, auth: tuple[str, str] | None = None) -> SourceGraph:
    """Everything a running Neo4j holds, read only. Labels are sorted: Neo4j gives them no order, and
    ``external.normalise`` picks each node's kind."""
    from neo4j import READ_ACCESS, GraphDatabase

    with GraphDatabase.driver(location, auth=auth, notifications_min_severity="OFF") as drv, \
            drv.session(default_access_mode=READ_ACCESS, fetch_size=10_000) as s:
        nodes = [SourceNode(stable_key(r["k"]), tuple(sorted(r["l"])), dict(r["p"]))
                 for r in s.run("MATCH (n) RETURN elementId(n) AS k, labels(n) AS l, properties(n) AS p")]
        links = [SourceLink(r["t"], stable_key(r["a"]), stable_key(r["b"]), dict(r["p"]), stable_key(r["k"]))
                 for r in s.run("MATCH (a)-[r]->(b) RETURN elementId(r) AS k, type(r) AS t, elementId(a) AS a, "
                                "elementId(b) AS b, properties(r) AS p")]
        held = (s.run("MATCH (n) RETURN count(n) AS c").single()["c"],
                s.run("MATCH ()-[r]->() RETURN count(r) AS c").single()["c"])
    if held != (len(nodes), len(links)):
        raise SourceError(f"read {len(nodes)} nodes and {len(links)} links of the {held} the database counts")
    return SourceGraph(nodes, links)


#: The restore container: reachable from this machine only, gone when the read ends. One runs at a time.
_IMPORT = f"unseen-tmp-{os.getpid()}"
_ONE_AT_A_TIME = Path(tempfile.gettempdir()) / f"ariadne-unseen-tmp-{os.getuid()}.lock"
_IMAGE = "neo4j:5.26"


def read_dump(location: str, *, wait_s: int = 120, **_: Any) -> SourceGraph:
    """A Neo4j dump file. The file is only read; it goes to the restore through standard input."""
    dump = Path(location)
    if not dump.is_file():
        raise SourceError(f"no dump at {location}")
    with _ONE_AT_A_TIME.open("w") as gate:
        fcntl.flock(gate, fcntl.LOCK_EX)
        return _restore_and_read(dump, wait_s)


def _restore_and_read(dump: Path, wait_s: int) -> SourceGraph:

    def docker(*args: str, **kw: Any) -> subprocess.CompletedProcess[bytes]:
        return subprocess.run(["docker", *args], capture_output=True, **kw)

    if left := docker("ps", "-aq", "--filter", "name=^unseen-tmp-").stdout.decode().split():
        raise SourceError(f"a restore was cut short and left its container behind: remove {left} first")
    try:
        docker("volume", "create", _IMPORT, check=True)
        with dump.open("rb") as fh:
            done = docker("run", "--rm", "-i", "-v", f"{_IMPORT}:/data", "--memory", "2560m", _IMAGE, "neo4j-admin",
                          "database", "load", "neo4j", "--from-stdin", "--overwrite-destination=true", stdin=fh)
        if done.returncode:
            raise SourceError(f"the dump does not restore: {done.stderr.decode(errors='replace')[-600:]}")
        docker("run", "-d", "--name", _IMPORT, "-v", f"{_IMPORT}:/data", "-p", "127.0.0.1::7687",
               "--memory", "2560m", "-e", "NEO4J_AUTH=none", "-e", "NEO4J_server_memory_heap_max__size=1G",
               "-e", "NEO4J_server_memory_pagecache_size=512M", _IMAGE, check=True)
        port = docker("port", _IMPORT, "7687", check=True).stdout.decode().strip().rsplit(":", 1)[1]
        uri, stop = f"bolt://127.0.0.1:{port}", time.monotonic() + wait_s
        while True:
            try:
                return read_neo4j(uri)
            except (OSError, ServiceUnavailable, SessionExpired):
                if time.monotonic() > stop:
                    logs = docker("logs", "--tail", "20", _IMPORT).stdout.decode(errors="replace")
                    raise SourceError(f"the restored database did not start in {wait_s} s: {logs[-600:]}") from None
                time.sleep(2)
    finally:
        docker("rm", "-f", "-v", _IMPORT)
        docker("volume", "rm", _IMPORT)


def read_canonical(location: str, **_: Any) -> SourceGraph:
    """Canonical files. An ``attack_id`` is the public id MITRE gives; other ids stay behind as keys."""
    root = Path(location)
    nodes = []
    for n in read_jsonl(root / "nodes.jsonl"):
        p = {k: v for k, v in n["properties"].items() if v is not None}
        if n.get("name") is not None:
            p["name"] = n["name"]
        nodes.append(SourceNode(n["id"], tuple(n.get("labels") or [n["label"]]), p, p.get("attack_id")))
    links = [SourceLink(e["type"], e["source_id"], e["target_id"],
                        {k: v for k, v in (e.get("properties") or {}).items() if v is not None}, e["id"])
             for e in read_jsonl(root / "relationships.jsonl")]
    return SourceGraph(nodes, links, kinds_stated=True)


#: What a link becomes in ``canonical-objects``.
OBJECT_LABEL, OBJECT_TYPE, FROM_LINK, TO_LINK = "Relationship", "relationship_type", "SOURCE_REF", "TARGET_REF"


def read_canonical_objects(location: str, **_: Any) -> SourceGraph:
    """Links whose ``stix_type`` is ``relationship`` become ``Relationship`` nodes; derived links stay."""
    g = read_canonical(location)
    if any(OBJECT_LABEL in n.labels for n in g.nodes):
        raise SourceError(f"the graph has a label {OBJECT_LABEL} already")
    nodes, links = list(g.nodes), []
    for e in g.links:
        if e.properties.get("stix_type") != "relationship":
            links.append(e)
            continue
        # STIX's own word for the link ("subtechnique-of") can run against the graph's direction, so it is
        # kept beside the graph's name for it, not in its place.
        p = {f"stix_{k}" if k == OBJECT_TYPE else k: v for k, v in e.properties.items()}
        nodes.append(SourceNode(e.key, (OBJECT_LABEL,), {**p, OBJECT_TYPE: e.type}))
        links += [SourceLink(FROM_LINK, e.key, e.source, {}, f"{e.key}|from"),
                  SourceLink(TO_LINK, e.key, e.target, {}, f"{e.key}|to")]
    return SourceGraph(nodes, links, kinds_stated=True)


READERS: dict[str, Callable[..., SourceGraph]] = {
    "simplekg": read_simplekg, "neo4j-dump": read_dump, "canonical": read_canonical,
    "canonical-objects": read_canonical_objects}


def read(fmt: str, location: str, **kw: Any) -> SourceGraph:
    if fmt not in READERS:
        raise SourceError(f"no reader for source format {fmt!r}; there are: {', '.join(sorted(READERS))}")
    return READERS[fmt](location, **kw)


__all__ = ["FROM_LINK", "OBJECT_LABEL", "OBJECT_TYPE", "READERS", "TO_LINK", "read", "read_canonical",
           "read_canonical_objects", "read_dump", "read_neo4j", "read_simplekg", "stable_key"]
