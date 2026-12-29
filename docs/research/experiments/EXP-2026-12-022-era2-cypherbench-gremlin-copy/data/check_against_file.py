#!/usr/bin/env python3
"""A second check that shares no code with the converter: every entity and relation of CypherBench's file, looked
up in the Gremlin copy by the ``--ids`` table.  usage: check_against_file.py <file> <ids.json> <gremlin uri>"""

import json
import sys
from collections import Counter

from gremlin_python.driver import client
from gremlin_python.driver.serializer import GraphSONSerializersV3d0


def plain(v):
    if isinstance(v, (list, tuple, set)):
        return sorted((plain(x) for x in v), key=str)
    return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else v


def flat(v):
    """One value and a list of one look alike in Gremlin's reply."""
    v = plain(v)
    return v[0] if isinstance(v, list) and len(v) == 1 else v


def text(props):
    return json.dumps({k: flat(v) for k, v in props.items()}, sort_keys=True)


file, ids, uri = sys.argv[1:]
d, eid = json.load(open(file)), json.load(open(ids))
c = client.Client(uri, "g", message_serializer=GraphSONSerializersV3d0())


def ask(q):
    return c.submit(q, request_options={"evaluationTimeout": 900_000}).all().result(timeout=900)


want = {e["eid"]: (e["label"], text({"name": e["name"], **{k: v for k, v in e["properties"].items() if v is not None}}))
        for e in d["entities"]}
got = {}
for r in ask("g.V().project('l','p').by(label()).by(valueMap())"):
    p = {k: [x for y in v for x in (y if isinstance(y, list) else [y])] for k, v in r["p"].items()}
    i = eid[p.pop("id")[0]]
    got[i] = (r["l"], text(p))
links = Counter((r["label"].upper(), r["subj_id"], r["obj_id"], text({k: v for k, v in r["properties"].items() if v is not None}))
                for r in d["relations"])
have = Counter()
for r in ask("g.E().project('t','a','b','p').by(label()).by(outV().values('id')).by(inV().values('id')).by(valueMap())"):
    p = {k: v for k, v in r["p"].items() if k != "id"}
    have[(r["t"].replace("_", ""), eid[r["a"]], eid[r["b"]], text(p))] += 1
links = Counter({(t.replace("_", ""), a, b, p): n for (t, a, b, p), n in links.items()})
c.close()
out = {"entities": len(want), "relations": sum(links.values()), "entities_missing_or_extra": len(want.keys() ^ got.keys()),
       "entities_that_differ": sum(want[k] != got[k] for k in want.keys() & got.keys()),
       "relations_missing": sum((links - have).values()), "relations_extra": sum((have - links).values()),
       "link_names_that_became_equal": len({r["label"] for r in d["relations"]}) - len({t for t, *_ in links})}
print(json.dumps(out))
sys.exit(any(v for k, v in out.items() if k not in ("entities", "relations")))
