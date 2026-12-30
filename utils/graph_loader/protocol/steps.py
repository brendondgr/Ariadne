#!/usr/bin/env python3
"""The protocol's steps. Each writes its part of one report; a failed check of the data stops the graph.

``card`` and ``lint`` come before ``load``: the loader finds a graph by its card, and a card that is
wrong should cost no load.

**Only the data checks P1 to P5 can keep a graph out** (the operator's decisions of 2026-12-26). A fault of
Ariadne's (P6 to P8: scripted calls, crashes, code changes) and a low score are kept and reported, and the
steps after them still run. Every try is written to ``attempts.jsonl`` and none is ever overwritten, so the
first try stays on record.
"""

from __future__ import annotations

import contextlib
import dataclasses
import json
import os
from collections import Counter
from collections.abc import Callable, Iterator
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Protocol

from utils.graph_loader import compare as C
from utils.graph_loader.protocol import beyond as B
from utils.graph_loader.protocol import harder as H
from utils.graph_loader.protocol import probes as P
from utils.graph_loader.protocol.registration import Registration
from utils.kg_builder.card import build_card
from utils.kg_builder.external import normalise, write_canonical
from utils.kg_builder.io import file_sha256, read_jsonl, write_json

REPO = Path(__file__).resolve().parents[3]
STEPS = ("register", "card", "lint", "load", "catalog", "questions", "scripted", "loop", "verdict")
#: Steps that test Ariadne and not the data: a failure here is a result, and the graph goes on.
ARIADNE_STEPS = ("scripted", "loop")
#: Model calls and seconds for one probe: what Step 11 measured the default loop with (EXP-2026-12-009).
#: A request that names no budget gets far less, 6 calls and 60 s, which no Step 11 figure was taken with.
PROBE_STEPS, PROBE_SECONDS = 16, 600.0
#: A probe that ended on its time budget while the machine's one-minute load was above this, at its start or
#: at its end, says nothing about Ariadne. It is listed, and asked again (``repeat``) once the load is at or
#: below it. The second answer then stands, whatever it is, and the first stays beside it. No other probe is
#: ever asked again. Written on 2026-12-26, before any run it applies to.
CALM_LOAD = 32.0
BACKENDS = ("neo4j", "gremlin")
LINES = (P.LINE, H.LINE)
MIN_ANSWERABLE = 30
MAX_LOST = 0.05


def overloaded(row: dict[str, Any]) -> bool:
    """Did this probe end on its time budget on a machine too busy to blame Ariadne for it?"""
    return "time budget" in str(row.get("reason") or "") and max(row.get("load") or [0]) > CALM_LOAD


class StepFailed(Exception):
    """A check of the protocol did not hold. The report says which."""


class Stores(Protocol):
    """The graph's two stores. The live ones are :class:`LiveStores`; tests give their own."""

    def load(self, backend: str) -> dict[str, Any]: ...
    def snapshot(self, backend: str, list_props: frozenset[tuple[str, str]]) -> C.Snapshot: ...
    def exact(self, backend: str, catalog: Any) -> Any: ...
    def close(self) -> None: ...


class LiveStores:
    """Neo4j and Gremlin at the addresses in the registration, loaded by the shipped loader."""

    def __init__(self, reg: Registration, data_dir: Path) -> None:
        from utils.graph_loader.config import LoaderConfig

        self.reg = reg
        self.config = LoaderConfig.from_data_dir(data_dir)
        self._open: dict[str, Any] = {}

    def _client(self, backend: str) -> Any:
        if backend not in self._open:
            if backend == "neo4j":
                from neo4j import GraphDatabase

                self._open[backend] = GraphDatabase.driver(
                    self.reg.neo4j, auth=(self.config.neo4j_user, self.config.neo4j_password),
                    notifications_min_severity="OFF")
            else:
                from gremlin_python.driver import client
                from gremlin_python.driver.serializer import GraphSONSerializersV3d0

                self._open[backend] = client.Client(self.reg.gremlin, "g", pool_size=16, max_workers=16,
                                                    message_serializer=GraphSONSerializersV3d0())
        return self._open[backend]

    def count(self, backend: str) -> int:
        c = self._client(backend)
        if backend == "neo4j":
            with c.session() as s:
                return int(s.run("MATCH (n) RETURN count(n) AS c").single()["c"])
        return int(c.submit("g.V().count()").all().result(timeout=60)[0])

    def load(self, backend: str) -> dict[str, Any]:
        """Load an empty store. One that already holds something is left as it is: the comparison decides."""
        import time

        from utils.graph_loader import bulk
        from utils.graph_loader.preflight import run_preflight
        from utils.graph_loader.registry import resolve_dataset

        held = self.count(backend)
        if held:
            return {"loaded": False, "nodes_already_there": held}
        target = resolve_dataset(self.reg.name, backend, self.config)
        run_preflight(target, backends=[backend], check_reachability=False)
        t0 = time.monotonic()
        write = bulk.load_neo4j if backend == "neo4j" else bulk.load_gremlin
        write(self._client(backend), list(read_jsonl(target.nodes_path)), list(read_jsonl(target.relationships_path)))
        return {"loaded": True, "seconds": round(time.monotonic() - t0, 1)}

    def snapshot(self, backend: str, list_props: frozenset[tuple[str, str]]) -> C.Snapshot:
        c = self._client(backend)
        return C.neo4j_snapshot(c) if backend == "neo4j" else C.gremlin_snapshot(c, list_props=list_props)

    def exact(self, backend: str, catalog: Any) -> Any:
        from utils.agent.tools import backend_for

        return backend_for(catalog, self._client(backend), id_props=("id",))

    def close(self) -> None:
        for c in self._open.values():
            c.close()
        self._open.clear()


@contextlib.contextmanager
def name_lookup(data_dir: Path, dataset: str, *, root: Path = REPO) -> Iterator[None]:
    """Let the name look-up find the graph while the block runs.

    It reads ``data/graphs/<name>`` of the repository and no other folder. A link is put there and taken
    away again, so that no other command sees the graph.
    """
    link = root / "data" / "graphs" / dataset
    target = (data_dir / "graphs" / dataset).resolve()
    made = False
    if link.is_symlink() and link.resolve() == target:
        pass
    elif link.exists() or link.is_symlink():
        raise StepFailed(f"{link} is there already and is something else")
    else:
        link.parent.mkdir(parents=True, exist_ok=True)
        link.symlink_to(target, target_is_directory=True)
        made = True
    _forget_names()
    try:
        yield
    finally:
        if made:
            link.unlink()
        _forget_names()


def _forget_names() -> None:
    from utils.specialists.resolve import ladder
    from utils.specialists.schema import namesearch

    for f in (namesearch.index_for, namesearch.text_index_for, namesearch.descriptions_for, ladder.exact_index):
        f.cache_clear()


@dataclasses.dataclass
class Run:
    """One graph going through the protocol."""

    reg: Registration
    data_dir: Path
    stores: Stores
    writer: Callable[[str, str], str] | None = None
    model: Any = None
    #: ``judge(messages, tools) -> reply``: reads which kind a question wants, for rule V5 and for the probes
    judge: Any = None
    provenance: dict[str, Any] = dataclasses.field(default_factory=dict)
    source_kw: dict[str, Any] = dataclasses.field(default_factory=dict)
    lookup_root: Path = REPO
    workers: int = 16
    limit: int | None = None
    slots: str | None = None

    @property
    def canonical(self) -> Path:
        return self.data_dir / "graphs" / self.reg.name / "canonical"

    @property
    def card_path(self) -> Path:
        return self.data_dir / "source_cards" / f"{self.reg.name}.json"

    @property
    def work(self) -> Path:
        return self.data_dir / "reports" / self.reg.name

    @property
    def report_path(self) -> Path:
        return self.work / "report.json"

    # -- running -----------------------------------------------------------

    def run(self, first: str = STEPS[0], last: str = STEPS[-1]) -> dict[str, Any]:
        report = json.loads(self.report_path.read_text()) if first != STEPS[0] and self.report_path.exists() else {}
        todo = STEPS[STEPS.index(first): STEPS.index(last) + 1]
        report = {**report, "graph": self.reg.name, "registration": dataclasses.asdict(self.reg),
                  "steps": {k: v for k, v in (report.get("steps") or {}).items() if STEPS.index(k) < STEPS.index(first)}}
        missing = [s for s in STEPS[: STEPS.index(first)] if not (e := report["steps"].get(s) or {}).get("ok")
                   and not (e and s in ARIADNE_STEPS)]
        if missing:
            raise StepFailed(f"run {missing[0]} first: it has not passed for {self.reg.name}")
        for name in todo:
            entry: dict[str, Any] = {"code": self.provenance}
            report["steps"][name] = entry
            try:
                entry.update(getattr(self, f"_{name}")(report))
                entry["ok"] = True
            except Exception as exc:  # noqa: BLE001 - every failure is a result of the protocol
                entry.update({"ok": False, "failed": f"{type(exc).__name__}: {exc}"[:2000],
                              **(getattr(exc, "detail", None) or {})})
            write_json(self.report_path, report)
            if not entry["ok"] and name not in ARIADNE_STEPS:
                break
        done = report["steps"].get("verdict") or {}
        report["promoted"] = bool(done.get("ok"))
        report["passed"] = report["promoted"] and not done["ariadne_failed"]
        write_json(self.report_path, report)
        failed = [s for s in todo if not (report["steps"].get(s) or {"ok": True})["ok"]]
        with (self.work / "attempts.jsonl").open("a") as fh:
            fh.write(json.dumps({
                "at": datetime.now(UTC).isoformat(timespec="seconds"), "code": self.provenance, "slots": self.slots,
                "from": first, "to": last, "promoted": report["promoted"], "passed": report["passed"],
                "failed": {s: report["steps"][s]["failed"] for s in failed},
                "ariadne_failed": (report["steps"].get("verdict") or {}).get("ariadne_failed"),
                "loop": {b: ((report["steps"].get("loop") or {}).get(b) or {}).get("outcomes") for b in BACKENDS}
                if "loop" in todo else None}, sort_keys=True) + "\n")
        return report

    def _records(self) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
        return list(read_jsonl(self.canonical / "nodes.jsonl")), list(read_jsonl(self.canonical / "relationships.jsonl"))

    def catalog(self, backend: str) -> Any:
        from utils.agent.catalog import catalog_for
        from utils.planner.cards import SourceCardView

        card = json.loads(self.card_path.read_text())
        return catalog_for(SourceCardView.from_card_dict({**card, "runtime_backend": backend}))

    @staticmethod
    def _fail(message: str, **detail: Any) -> StepFailed:
        exc = StepFailed(message)
        exc.detail = detail  # type: ignore[attr-defined]
        return exc

    # -- the steps ---------------------------------------------------------

    def _register(self, report: dict[str, Any]) -> dict[str, Any]:
        from utils.kg_builder.source.property_graph import read

        src = read(self.reg.source_format, self.reg.source_location, **self.source_kw)
        graph = normalise(src)
        write_canonical(graph, self.data_dir, self.reg.name)
        m = json.loads((self.canonical / "manifest.json").read_text())
        path = Path(self.reg.source_location)
        return {"counts": m["counts"], "keys": m["keys"], "notes": m["notes"], "hashes": m["hashes"],
                "source_nodes": len(src.nodes), "source_links": len(src.links),
                "source_sha256": file_sha256(path) if path.is_file() else None}

    def _card(self, report: dict[str, Any]) -> dict[str, Any]:
        card = build_card(self.canonical)
        card["endpoints"] = {"neo4j": self.reg.neo4j, "gremlin": self.reg.gremlin}
        write_json(self.card_path, card)
        return {"sha256": file_sha256(self.card_path), "labels": len(card["node_labels"]),
                "link_types": len(card["relationship_types"]),
                "link_kinds": sum(len(v) for v in card["safety"]["allowed_edge_patterns"].values()),
                "properties": sum(len(v) for v in card["node_properties"].values())}

    def _lint(self, report: dict[str, Any]) -> dict[str, Any]:
        from utils.specialists.schema.build import lint_card

        self._same_card(report)
        found = lint_card(json.loads(self.card_path.read_text()), *self._records())
        if found["errors"]:
            raise self._fail(f"{len(found['errors'])} errors on the card", **found)
        return found

    def _same_card(self, report: dict[str, Any]) -> None:
        if file_sha256(self.card_path) != report["steps"]["card"]["sha256"]:
            raise StepFailed("the card was edited after it was generated: that is a card fix, and is recorded as one")

    def _load(self, report: dict[str, Any]) -> dict[str, Any]:
        from utils.graph_loader.stores.gremlin import gremlin_edge_label

        self._same_card(report)
        nodes, links = self._records()
        want = {"neo4j": C.canonical_snapshot(nodes, links),
                "gremlin": C.canonical_snapshot(nodes, links, link_name=gremlin_edge_label, one_label=True)}
        out: dict[str, Any] = {}
        for b in BACKENDS:
            out[b] = {"load": self.stores.load(b),
                      "compared": C.differences(want[b], self.stores.snapshot(b, C.list_properties(nodes)))}
        bad = [b for b in BACKENDS if not out[b]["compared"]["same"]]
        if bad:
            raise self._fail(f"not the same graph as the canonical files: {', '.join(bad)}", **out)
        return out

    def _catalog(self, report: dict[str, Any]) -> dict[str, Any]:
        card = json.loads(self.card_path.read_text())
        out = {}
        for b in BACKENDS:
            cat = self.catalog(b)
            specs = cat.specs("full")
            problems = [f"label {x}" for x in set(cat.labels()) ^ set(card["node_labels"])]
            problems += [f"link type {x}" for x in set(cat.relations()) ^ set(card["relationship_types"])]
            problems += [f"property {x}" for x in
                         set(cat.properties()) ^ {p for v in card["node_properties"].values() for p in v}]
            for s in specs:
                problems += _schema_problems(s["function"]["parameters"])
            if problems:
                raise self._fail(f"{b}: the tools and the card disagree", problems=sorted(problems))
            out[b] = {"tools": len(specs), "link_options": sum(len(cat.options(lab)) for lab in cat.labels())}
        return out

    def _questions(self, report: dict[str, Any]) -> dict[str, Any]:
        from utils.agent.validator import Validator
        from utils.specialists.schema.build import build_dataset_schema
        from utils.specialists.schema.registry import SchemaRegistry

        self._same_card(report)
        nodes, links = self._records()
        ds = self.reg.name
        if self.reg.probes_from:
            return self._questions_of_another(nodes)
        exact = {b: self.stores.exact(b, self.catalog(b)) for b in BACKENDS}
        # questions once made are kept: every later run of this graph is asked the same ones
        made_from = {"rules": P.RULES, "seed": P.SEED, "graph": report["steps"]["register"]["hashes"],
                     "card": report["steps"]["card"]["sha256"], "split_as": self.reg.split_as}
        keep = self.work / "questions-made.json"
        held = json.loads(keep.read_text()) if keep.exists() else {}
        kept = held.get("made_from") == made_from
        if not kept:
            if self.writer is None or self.judge is None:
                raise StepFailed("no writer model was given")
            registry = SchemaRegistry(datasets={ds: build_dataset_schema(
                ds, self.canonical / "nodes.jsonl", self.canonical / "relationships.jsonl")})
            kind_of = Validator(self.catalog("neo4j"), judge=self.judge).kind_asked
            held = {"made_from": made_from, **P.make(
                json.loads(self.card_path.read_text()), registry, exact["neo4j"], self.writer, nodes,
                links, kind_of=kind_of, reader=self.judge, split_as=self.reg.split_as, workers=self.workers)}
            more = H.make(json.loads(self.card_path.read_text()), nodes, links, self.writer, kind_of=kind_of,
                          reader=self.judge, split_as=self.reg.split_as, workers=self.workers)
            held |= {H.LINE: more["questions"], "harder_forms": more["forms"], "refused": held["refused"] + more["refused"]}
            held["refused_by_reason"] = dict(Counter(r["reason"].split(":")[0] for r in held["refused"]))
            write_json(keep, held)
        got = {k: v for k, v in held.items() if k not in ("made_from", "questions", *LINES, "refused")} | {"kept_from_before": kept}
        qs, line = held["questions"], held[P.LINE]
        write_json(self.work / "probes.json", qs)
        for x in LINES:
            write_json(self.work / f"probes.{x}.json", held[x])
        again = {b: P.known_answers_again(qs + line, exact[b]) for b in BACKENDS}
        out = {**got, "sha256": file_sha256(self.work / "probes.json"), "known_answers_that_disagree": again}
        if got["answerable"] < MIN_ANSWERABLE:
            raise self._fail(f"only {got['answerable']} answerable probes; {MIN_ANSWERABLE} are needed", **out)
        if any(again.values()):
            raise self._fail("a known answer fetched a second way is not the same", **out)
        return out

    def _questions_of_another(self, nodes: list[dict[str, Any]]) -> dict[str, Any]:
        """The same facts in another shape are asked the same questions: every id in them must be here."""
        source = self.data_dir / "reports" / str(self.reg.probes_from)
        qs = json.loads((source / "probes.json").read_text())
        lines = {x: json.loads((source / f"probes.{x}.json").read_text()) for x in LINES}
        here = {n["id"] for n in nodes}
        used = {i for q in [*qs, *lines[P.LINE], *lines[H.LINE]]
                for i in [*q["card_gen"]["gold_ids"], q["card_gen"].get("anchor")] if i}
        if used - here:
            raise self._fail(f"{len(used - here)} ids of {self.reg.probes_from}'s questions are not in this graph")
        write_json(self.work / "probes.json", qs)
        for x in LINES:
            write_json(self.work / f"probes.{x}.json", lines[x])
        return {"described_questions": len(lines[P.LINE]), "harder_questions": len(lines[H.LINE]), "questions_of": self.reg.probes_from, "sha256": file_sha256(self.work / "probes.json"),
                "answerable": sum(q["card_gen"]["kind"] == "answerable" for q in qs), "known_answers_that_disagree": {}}

    def _as_objects(self) -> frozenset[str]:
        from utils.kg_builder.source.property_graph import OBJECT_LABEL, OBJECT_TYPE

        if not self.reg.probes_from:
            return frozenset()
        return frozenset(n["properties"][OBJECT_TYPE] for n in self._records()[0] if n["label"] == OBJECT_LABEL)

    def _probes(self) -> list[dict[str, Any]]:
        qs = json.loads((self.work / "probes.json").read_text())
        return qs if self.limit is None else qs[:: max(1, len(qs) // self.limit)][: self.limit]

    def _line(self, name: str) -> list[dict[str, Any]]:
        """The questions of a line beside the main ones; a short try leaves them out."""
        return [] if self.limit is not None else json.loads((self.work / f"probes.{name}.json").read_text())

    def _scripted(self, report: dict[str, Any]) -> dict[str, Any]:
        qs = json.loads((self.work / "probes.json").read_text())
        gold = {q["id"]: sorted(q["card_gen"]["gold_ids"]) for q in qs if q["card_gen"]["kind"] == "answerable"}
        out: dict[str, Any] = {"questions": len(gold)}
        answers = {}
        with name_lookup(self.data_dir, self.reg.name, root=self.lookup_root):
            for b in BACKENDS:
                cat = self.catalog(b)
                log = _fresh(self.work / f"scripted-{b}.sqlite")
                answers[b] = P.scripted(qs, cat, self.stores.exact(b, cat), log,
                                        as_objects=self._as_objects())
                out[b] = {"exact": sum(answers[b][i] == g for i, g in gold.items()),
                          "wrong": {i: answers[b][i][:5] for i, g in gold.items() if answers[b][i] != g}}
        out["stores_agree"] = sum(answers["neo4j"][i] == answers["gremlin"][i] for i in gold)
        if any(out[b]["wrong"] for b in BACKENDS):
            raise self._fail("the tools do not return a known answer", **out)
        return out

    def _loop(self, report: dict[str, Any]) -> dict[str, Any]:
        from concurrent.futures import ThreadPoolExecutor

        from scripts.era2_step11 import score_run

        if self.model is None:
            raise StepFailed("no model was given")
        items, *lines = (P.items_of(q, self.reg.name) for q in (self._probes(), *map(self._line, LINES)))
        out: dict[str, Any] = {"served_model": getattr(self.model, "served_model", None), "limit": self.limit,
                               "budget": {"steps": PROBE_STEPS, "seconds": PROBE_SECONDS}}
        rows_by: dict[str, dict[str, Any]] = {}
        with name_lookup(self.data_dir, self.reg.name, root=self.lookup_root):
            for b in BACKENDS:
                cat = self.catalog(b)
                exact = self.stores.exact(b, cat)
                logs = self.work / f"loop-{b}"
                logs.mkdir(parents=True, exist_ok=True)
                with ThreadPoolExecutor(self.workers) as ex:
                    rows = list(ex.map(lambda it, c=cat, e=exact, d=logs: self._one(it, c, e, d), sum(lines, items)))
                both, rows = rows, rows[: len(items)]
                end = len(items) + len(lines[0])
                own, harder = both[len(items): end], both[end:]
                path = self.work / f"loop-{b}.json"
                write_json(path, {"meta": {"graph": self.reg.name, "backend": b, **self.provenance}, "rows": rows})
                scored = score_run(path, {i["id"]: i for i in items})
                write_json(self.work / f"loop-{b}.scored.json", scored)
                rows_by[b] = {r["case_id"]: r for r in rows}
                s = scored["summary"]
                loads = [x for r in both for x in r.get("load") or []]
                out[b] = {k: s[k] for k in ("n", "outcomes", "by_part", "status", "model_less", "budget_exits",
                                            "mean_wall_s")}
                out[b]["harness_errors"] = sum(r["status"] == "harness_error" for r in both)
                calls = sum(r.get("model_calls") or 0 for r in both)
                out[b] |= {"seconds_per_call": round(sum(r.get("model_s") or 0 for r in both) / max(1, calls), 2),
                           "kind_calls": sum(r.get("kind_calls") or 0 for r in both),
                           "load": [min(loads, default=0), max(loads, default=0)],
                           "to_repeat": [r["case_id"] for r in both if overloaded(r)],
                           "beyond": self._beyond(b, rows), P.LINE: self._score_line(b, own, lines[0]),
                           H.LINE: self._score_harder(b, harder)}
        out["same_status_and_ids"] = sum(
            rows_by["neo4j"][i["id"]].get("ids") == rows_by["gremlin"][i["id"]].get("ids")
            and rows_by["neo4j"][i["id"]]["status"] == rows_by["gremlin"][i["id"]]["status"] for i in items)
        if any(out[b]["harness_errors"] for b in BACKENDS):
            raise self._fail("a run crashed", **out)
        if any(out[b]["model_less"] > MAX_LOST * len(items) for b in BACKENDS):
            raise self._fail("more than 5% of the runs lost the model", **out)
        return out

    def repeat(self) -> dict[str, list[str]]:
        """Ask the overloaded probes again, now that the machine is calm. The first answers stay on record."""
        from scripts.era2_step11 import score_run

        if (load := os.getloadavg()[0]) > CALM_LOAD:
            raise StepFailed(f"the load is {load:.0f}; probes are asked again at {CALM_LOAD:.0f} or below")
        main, *lines = (P.items_of(q, self.reg.name) for q in (self._probes(), *map(self._line, LINES)))
        items = {i["id"]: i for i in sum(lines, main)}
        done: dict[str, list[str]] = {}
        with name_lookup(self.data_dir, self.reg.name, root=self.lookup_root):
            for b in BACKENDS:
                path = self.work / f"loop-{b}.json"
                held = json.loads(path.read_text())
                own, harder = (json.loads((self.work / f"loop-{b}.{x}.json").read_text())["rows"] for x in LINES)
                cat = self.catalog(b)
                exact = self.stores.exact(b, cat)
                (self.work / f"loop-{b}-repeat").mkdir(exist_ok=True)
                for rows in (held["rows"], own, harder):
                    for n, old in enumerate(rows):
                        if overloaded(old) and "first_try" not in old:
                            new = self._one(items[old["case_id"]], cat, exact, self.work / f"loop-{b}-repeat")
                            rows[n] = {**new, "first_try": old}
                            done.setdefault(b, []).append(old["case_id"])
                write_json(path, held)
                write_json(self.work / f"loop-{b}.scored.json", score_run(path, {i["id"]: i for i in main}))
                self._score_line(b, own, lines[0])
                self._score_harder(b, harder)
                self._beyond(b, held["rows"])
        return done

    def _score_line(self, b: str, rows: list[dict[str, Any]], items: list[dict[str, Any]]) -> dict[str, Any]:
        """The described questions, scored by the same rule as the 40 and reported apart from them."""
        from scripts.era2_step11 import score_run

        path = self.work / f"loop-{b}.{P.LINE}.json"
        write_json(path, {"meta": {"graph": self.reg.name, "backend": b, **self.provenance}, "rows": rows})
        if not rows:
            return {"n": 0}
        scored = score_run(path, {i["id"]: i for i in items})
        write_json(path.with_suffix(".scored.json"), scored)
        return {k: scored["summary"][k] for k in ("n", "outcomes", "status", "model_less", "budget_exits")}

    def _score_harder(self, b: str, rows: list[dict[str, Any]]) -> dict[str, dict[str, int]]:
        """The harder questions, by the rule of :mod:`~utils.graph_loader.protocol.harder`."""
        from concurrent.futures import ThreadPoolExecutor

        qs = {q["id"]: q for q in self._line(H.LINE)}
        write_json(self.work / f"loop-{b}.{H.LINE}.json",
                   {"meta": {"graph": self.reg.name, "backend": b, **self.provenance}, "rows": rows})
        with ThreadPoolExecutor(self.workers) as ex:
            scored = list(ex.map(lambda r: H.score(qs[r["case_id"]], r, self.judge), rows))
        write_json(self.work / f"loop-{b}.{H.LINE}.scored.json", scored)
        return H.counts(scored)

    def _beyond(self, b: str, rows: list[dict[str, Any]]) -> dict[str, dict[str, int]]:
        """The questions beyond the tools, by the rule of :mod:`~utils.graph_loader.protocol.beyond`. ``by_part``
        still shows them as Step 11's scorer sees them; these counts are the ones that are reported."""
        from concurrent.futures import ThreadPoolExecutor

        qs = {q["id"]: q for q in self._probes() if q["card_gen"]["kind"] == "out_of_coverage"}
        if not qs or self.judge is None:
            return {}
        g = B.Graph(*self._records())
        general = json.loads(self.card_path.read_text()).get("audience") == "general"
        with ThreadPoolExecutor(self.workers) as ex:
            scored = list(ex.map(lambda r: B.score(qs[r["case_id"]], r, g, self.judge, general=general),
                                 [r for r in rows if r["case_id"] in qs]))
        write_json(self.work / f"loop-{b}.beyond.json", scored)
        return B.counts(scored)

    def _one(self, item: dict[str, Any], catalog: Any, exact: Any, logs: Path) -> dict[str, Any]:
        """One probe through the default loop. A fault is a row, never an exception."""
        import time

        from scripts.era2_step11 import _fill_row
        from utils.agent import loop as L
        from utils.agent.agent import open_session
        from utils.agent.contracts import AgentRequest, Budget
        from utils.agent.handles import HandleStore
        from utils.agent.log import RunLog
        from utils.agent.validator import judged, way_judged

        row: dict[str, Any] = {"case_id": item["id"], "part": item["part"], "exit_kind": item["exit_kind"]}
        t0, load = time.monotonic(), os.getloadavg()[0]
        try:
            path = _fresh(logs / f"{item['id']}.sqlite")
            with RunLog(path) as log:
                rid = L.start(log, AgentRequest(question=item["question"], graph=self.reg.name,
                                                budget=Budget(steps=PROBE_STEPS, seconds=PROBE_SECONDS)))
                handles = HandleStore(path, rid)
                try:
                    session, _ = open_session(catalog, exact, handles, judge=self.judge, question=item["question"])
                    env = L.drive(log, rid, self.model, session)
                    touched = {i for h in handles.handles() for i in handles.get(h).ids}
                    row["path"] = env.path
                    row = _fill_row(row, env, log.events(rid), touched, {}, round(time.monotonic() - t0, 2))
                    row["load"] = [round(load, 1), round(os.getloadavg()[0], 1)]
                    # what V5 asked the model counts as model calls too
                    asked = [j for v in row.get("verdicts") or [] if (j := judged(v.get("detail") or ""))]
                    row["kind_calls"] = sum(j["calls"] for j in asked)
                    ways = [j for v in row.get("verdicts") or [] if (j := way_judged(v.get("detail") or ""))]
                    if ways:                                # V11, when it is on: what it cost and what it changed
                        row["way_calls"] = sum(j["calls"] for j in ways)
                        row["way_s"] = round(sum(j["seconds"] for j in ways), 2)
                        row["way_lost"] = sum(x in ("lost", "late") for j in ways if j["calls"] for x in j["replies"])
                        row["without_v11"] = without_v11(log.events(rid), handles)
                    row["model_calls"] += row["kind_calls"] + row.get("way_calls", 0)
                    row["model_s"] = round(row["model_s"] + sum(j["seconds"] for j in asked) + row.get("way_s", 0), 2)
                    return row
                finally:
                    handles.close()
        except Exception as exc:  # noqa: BLE001 - counted, not hidden
            row.update({"status": "harness_error", "reason": f"{type(exc).__name__}: {exc}"[:600],
                        "wall_s": round(time.monotonic() - t0, 2)})
            return row

    def _verdict(self, report: dict[str, Any]) -> dict[str, Any]:
        st = report["steps"]
        codes = {json.dumps(v["code"], sort_keys=True) for v in st.values()}
        checks = {
            "P1 both copies equal the canonical files": all(st["load"][b]["compared"]["same"] for b in BACKENDS),
            "P2 no card errors": not st["lint"]["errors"],
            "P3 the tools match the card": st["catalog"]["ok"],
            f"P4 at least {MIN_ANSWERABLE} answerable probes": st["questions"]["answerable"] >= MIN_ANSWERABLE,
            "P5 known answers the same a second way": not any(st["questions"]["known_answers_that_disagree"].values()),
            "P6 scripted calls all exact on both stores": st["scripted"]["ok"],
            "P7 no crash, at most 5% of runs lost": st["loop"]["ok"] and st["loop"]["limit"] is None,
            "P8 one version of the code, nothing uncommitted": len(codes) == 1 and not self.provenance.get("dirty", True),
        }
        bad = [k for k, v in checks.items() if not v]
        out = {"checks": checks, "ariadne_failed": [k for k in bad if k[:2] in ("P6", "P7", "P8")],
               "scores": "reported, never a reason to leave a graph out"}
        if data := [k for k in bad if k not in out["ariadne_failed"]]:
            raise self._fail("; ".join(data), **out)
        return out


def without_v11(events: list[Any], handles: Any) -> dict[str, Any] | None:
    """The answer the run would have given without V11: the first finish it refused, which every other rule had
    accepted. ``None`` when it refused none. The fields replace the row's own when the rule-off score is read."""
    from scripts.era2_step11 import norm
    from utils.agent.loop import cited

    first = next((e.payload["call_id"] for e in events
                  if e.type == "validator" and e.payload["rule"] == "V11" and not e.payload["ok"]), None)
    if first is None:
        return None
    args = next(c["arguments"] for e in events if e.type == "model_call"
                for c in e.payload.get("tool_calls") or [] if c["id"] == first)
    records = [handles.get(h) for h in cited(args)]
    sets = [[norm(i) for i in r.ids] for r in records]
    return {"status": "answered" if all(r.complete for r in records) else "partial", "reason": None,
            "answer_text": str(args.get("answer") or "").strip(), "sets": sets, "ids": sorted({i for s in sets for i in s}),
            "related": [], "values": [v.get("value") for v in args.get("values") or [] if isinstance(v, dict)]}


def _fresh(path: Path) -> Path:
    """A log path with no earlier run in it. Only this protocol's own logs are removed."""
    path.parent.mkdir(parents=True, exist_ok=True)
    for p in (path, path.with_name(path.name + "-wal"), path.with_name(path.name + "-shm")):
        p.unlink(missing_ok=True)
    return path


def _schema_problems(schema: Any, at: str = "") -> list[str]:
    """What makes a tool's parameters unusable: an empty choice, or a required field that is not there."""
    out = []
    if isinstance(schema, dict):
        if "enum" in schema and not schema["enum"]:
            out.append(f"no choices at {at or 'the top'}")
        props = schema.get("properties")
        if isinstance(props, dict) and isinstance(schema.get("required"), list):
            out += [f"required but not described: {at}/{r}" for r in schema["required"] if r not in props]
        for k, v in schema.items():
            out += _schema_problems(v, f"{at}/{k}")
    elif isinstance(schema, list):
        for i, v in enumerate(schema):
            out += _schema_problems(v, f"{at}/{i}")
    return out


__all__ = ["BACKENDS", "LiveStores", "Run", "STEPS", "StepFailed", "Stores", "name_lookup"]
