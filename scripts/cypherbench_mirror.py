#!/usr/bin/env python3
"""CypherBench's graphs in Gremlin: convert, load, and compare every item with the source (Era 2, Step 14).

    uv run python scripts/cypherbench_mirror.py <graph> --file <graph>_simplekg.json \\
        --gremlin ws://localhost:8182/gremlin [--report <file.json>] [--ids <file.json>]

It reads CypherBench's own file (``graphs/simplekg/`` of the benchmark), writes the graph into an **empty**
Gremlin server, reads everything back, and compares each vertex, property and edge by identifier. The
report holds counts and checksums, no graph data. ``--ids`` writes which CypherBench ``eid`` each vertex id
stands for. The value rules are in ``utils/kg_builder/external.py``.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from collections import Counter
from pathlib import Path
from typing import Any

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))


def file_counts(file: Path) -> dict[str, Any]:
    """What CypherBench's file holds, counted without the reader that the copy is made with."""
    d = json.loads(file.read_text(encoding="utf-8"))
    return {"nodes": len(d["entities"]), "relationships": len(d["relations"]),
            "nodes_by_label": dict(sorted(Counter(e["label"] for e in d["entities"]).items())),
            "relationships_by_type": dict(sorted(Counter(r["label"] for r in d["relations"]).items()))}


def mirror(graph: str, file: Path, uri: str, ids: Path | None = None) -> dict[str, Any]:
    from gremlin_python.driver import client
    from gremlin_python.driver.serializer import GraphSONSerializersV3d0

    from utils.graph_loader import bulk
    from utils.graph_loader import compare as C
    from utils.graph_loader.stores.gremlin import gremlin_edge_label
    from utils.kg_builder.external import counts_of, normalise
    from utils.kg_builder.io import file_sha256
    from utils.kg_builder.source.property_graph import read

    g = normalise(read("simplekg", str(file)))
    c = client.Client(uri, "g", message_serializer=GraphSONSerializersV3d0())
    try:
        if held := c.submit("g.V().count()").all().result(timeout=60)[0]:
            raise SystemExit(f"{uri} holds {held} vertices: give it an empty server")
        bulk.load_gremlin(c, g.nodes, g.links)
        want = C.canonical_snapshot(g.nodes, g.links, link_name=gremlin_edge_label, one_label=True)
        got = C.gremlin_snapshot(c, list_props=C.list_properties(g.nodes))
    finally:
        c.close()

    def digest(s: C.Snapshot) -> str:
        h = hashlib.sha256()
        for i in sorted(s.nodes):
            h.update(json.dumps([i, sorted(s.nodes[i][0]), s.nodes[i][1]], sort_keys=True).encode())
        for k in sorted(s.links.items()):
            h.update(json.dumps(k).encode())
        return h.hexdigest()

    if ids:
        ids.write_text(json.dumps(g.source_ids, indent=0, sort_keys=True) + "\n", encoding="utf-8")
    counts = counts_of(g.nodes, g.links)
    return {"graph": graph, "source_file": file.name, "source_sha256": file_sha256(file), "counts": counts,
            "counts_equal_the_files": counts == file_counts(file), "changed_by_the_rules": g.notes,
            "compared": C.differences(want, got), "graph_sha256": digest(want), "read_back_sha256": digest(got)}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("graph")
    ap.add_argument("--file", type=Path, required=True)
    ap.add_argument("--gremlin", required=True)
    ap.add_argument("--report", type=Path)
    ap.add_argument("--ids", type=Path)
    a = ap.parse_args(argv)
    r = mirror(a.graph, a.file, a.gremlin, a.ids)
    text = json.dumps(r, indent=1, sort_keys=True) + "\n"
    if a.report:
        a.report.write_text(text)
    print(text)
    return 0 if r["compared"]["same"] and r["counts_equal_the_files"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
