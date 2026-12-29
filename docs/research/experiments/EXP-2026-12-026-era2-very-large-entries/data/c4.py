"""C4: the invented graph read from both databases, without a model, by the old and the new code. Fails loudly for the new code only.

Usage, with the graph's containers up: python <this file>
"""
import json
from types import SimpleNamespace

from common import BACKENDS, DATA, OUT, LiveStores, Run, load, load_env, provenance, registration_file, version
import kitchen
from utils.agent import tools as T
from utils.agent.handles import HandleStore

load_env()
g = kitchen.build()
src = {e["eid"]: {"name": e["name"], **e["properties"]} for e in g["entities"]}
stew = next(i for i, p in src.items() if p["name"] == "Harvest Stew")
reg = load(registration_file("kitchen"))
stores = LiveStores(reg, DATA)
run = Run(reg, DATA, stores, provenance=provenance())
named = {(n := json.loads(line))["name"]: n["id"] for line in open(run.canonical / "nodes.jsonl")}       # no two entries share a name
ids = {i: named[p["name"]] for i, p in src.items()}
OUT.mkdir(parents=True, exist_ok=True)
(OUT / "c4.sqlite").unlink(missing_ok=True)


def look(t, i):
    """In a run the loop turns a store's error into a refusal (T6); here it is counted as a failed read."""
    try:
        return t.call("describe", {"target": i})
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "error": str(exc)[:60]}


def same(got, want):
    return {k: v for k, v in got.items() if k in want} == want


out = {}
for arm in ("old", "new"):
    with version(arm):
        for b in BACKENDS:
            r = out[f"{arm} {b}"] = {}
            hs = HandleStore(OUT / "c4.sqlite", f"{arm}-{b}")
            t = T.Tools(run.catalog(b), stores.exact(b, run.catalog(b)), hs, name_dataset="", for_loop=True)
            wide = {i: p for i, p in src.items() if len(p) >= 300}
            seen = [look(t, ids[i]) for i in wide]
            r["errors"] = sorted({x["error"] for x in seen if "error" in x})
            r["ovens read"] = sum(bool(x.get("ok")) for x in seen)
            r["ovens with every value equal to the source"] = sum(bool(x.get("ok")) and same(x["properties"], p) for x, p in zip(seen, wide.values()))
            r["values compared per oven"] = len(next(iter(wide.values())))
            x = t.call("describe", {"target": ids[stew]})
            p, cut = x["properties"], x.get("shortened") or {}
            r["recipe: characters shown"] = T._size(p)
            r["recipe: every property named"] = set(src[stew]) <= set(p)
            r["recipe: what is cut"] = cut
            r["recipe: lengths right, starts right, the rest whole"] = (
                all(cut[k]["of"] == len(src[stew][k]) and cut[k]["shown"] == len(p[k]) and src[stew][k].startswith(p[k]) for k in cut)
                and same({k: v for k, v in p.items() if k not in cut}, {k: v for k, v in src[stew].items() if k not in cut}))
            r["recipe: the long values read whole"] = all(t.whole_value(ids[stew], k) == src[stew][k] for k in ("notes", "history"))
            t.call("expand", {"from": [ids[stew]], "relation": "createdBy", "direction": "out"})
            t.call("expand", {"from": "set:1", "relation": "createdBy", "direction": "in"})
            f = t.call("filter", {"set": "set:2", "property": "notes", "op": "starts_with", "value": "zzz"})       # F11: it finds nothing
            r["empty filter: characters"], r["empty filter: says what it cut"] = T._size(f), f["fix"].endswith(getattr(T, "STARTS_ONLY", "?"))
            hs.close()
stores.close()
ok = {a: all(out[f"{a} {b}"]["ovens with every value equal to the source"] == 6 for b in BACKENDS) for a in ("old", "new")}
f9 = {a: all((r := out[f"{a} {b}"])["recipe: characters shown"] <= 20_000 and r["recipe: every property named"] and set(r["recipe: what is cut"]) == {"notes", "history"}
             and r["recipe: lengths right, starts right, the rest whole"] and r["recipe: the long values read whole"] for b in BACKENDS) for a in ("old", "new")}
f11 = all(out[f"new {b}"]["empty filter: characters"] <= 20_000 and out[f"new {b}"]["empty filter: says what it cut"] for b in BACKENDS)
alike = all(json.dumps(out[f"new {BACKENDS[0]}"][k]) == json.dumps(out[f"new {BACKENDS[1]}"][k]) for k in out["new neo4j"])
res = {"F10 holds": ok, "F9 holds": f9, "F11 holds with the new code": f11, "both databases alike with the new code": alike,
       "C4 passes": ok["new"] and f9["new"] and f11 and alike and not ok["old"] and not f9["old"], "detail": out, "code": provenance()}
(OUT / "c4.json").write_text(json.dumps(res, indent=1))
print(json.dumps(res, indent=1))
