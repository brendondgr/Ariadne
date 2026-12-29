"""Shared by the scripts of EXP-2026-12-026: the two versions of the code, and one question run as the graph protocol runs it."""
import contextlib
import json
import os
import sys
import time
from pathlib import Path

sys.path[:0] = [".", str(Path(__file__).parent)]
from scripts.new_graph import DATA, MODEL, provenance, registration_file  # noqa: E402
from utils.agent import exact, tools  # noqa: E402
from utils.config import load_env  # noqa: E402
from utils.graph_loader.protocol.registration import load  # noqa: E402
from utils.graph_loader.protocol.steps import LiveStores, Run, name_lookup  # noqa: E402

BACKENDS = ("neo4j", "gremlin")
OUT = DATA / "large"
NEW = (tools.shorten, exact.WIDE, tools.ENTITY_CHARS)


@contextlib.contextmanager
def version(arm: str):
    """"old" is main's behaviour: nothing is shortened and all property names go in one query. Checks C1 and C2 show it is the same."""
    if arm == "old":
        tools.shorten, exact.WIDE, tools.ENTITY_CHARS = (lambda props, limit=0: (props, {})), 10**9, 10**12
    try:
        yield
    finally:
        tools.shorten, exact.WIDE, tools.ENTITY_CHARS = NEW


def ready():
    """Settings, clean committed code and the model, checked by its server's own data."""
    from utils.agent.runner import RegistryModel
    from utils.llm import registry

    load_env()
    code = provenance()
    if code["dirty"] or code["v11"] or any(os.environ.get(k) for k in ("ARIADNE_AGENT_CLARIFY", "ARIADNE_GROUND_LADDER", "ARIADNE_UNTRUSTED_WRAP")):
        raise SystemExit("commit the code first, and leave every switch of the loop at its default")
    spec = registry.load()[MODEL]
    return code, RegistryModel(spec, reasoning=spec.reasoning_default)


def ask(graph: str, pairs, folder: Path, code, model) -> None:
    """``pairs`` of (backend, item) through the protocol's own ``Run._one``. A run that lost the server is asked again, up to three times."""
    from concurrent.futures import ThreadPoolExecutor

    reg = load(registration_file(graph))
    stores = LiveStores(reg, DATA)
    run = Run(reg, DATA, stores, model=model, judge=model, provenance=code)
    again = []

    def one(b, cat, ex, item):
        (folder / f"loop-{b}").mkdir(parents=True, exist_ok=True)
        for n in range(4):
            row = run._one(item, cat, ex, folder / f"loop-{b}")
            if not lost(row) or n == 3:
                return {**row, "backend": b}
            again.append(item["id"])
            time.sleep(60)

    try:
        with name_lookup(DATA, graph):
            held = {b: (run.catalog(b), stores.exact(b, run.catalog(b))) for b in BACKENDS}
            with ThreadPoolExecutor(int(os.environ["ARIADNE_MODEL_SLOTS"])) as pool:
                rows = list(pool.map(lambda x: one(x[0], *held[x[0]], x[1]), pairs))
    finally:
        stores.close()
    (folder / "rows.json").write_text(json.dumps({"code": code, "model": model.served_model, "asked_again": len(again), "rows": rows}, default=str))


def lost(row) -> bool:
    """The server did not answer. A prompt that is too long for the model is an answer of the server, and is not asked again."""
    why = str(row.get("reason") or "")
    return "the model call failed" in why and not too_long(why)


def too_long(why: str) -> bool:
    return any(w in why.lower() for w in ("context length", "too long", "maximum context", "context_length", "input tokens", "exceeds the"))
