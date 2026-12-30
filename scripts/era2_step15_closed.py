#!/usr/bin/env python3
"""Make, check and seal the study's questions for the two closed graphs (Era 2 Step 15).

    uv run python scripts/era2_step15_closed.py <graph> <graph>            # the one command; run it again after the check
    uv run python scripts/era2_step15_closed.py <graph> --try --out DIR    # an opened graph, thrown away afterwards

The rules, fixed before either graph was opened: ``docs/era-2-expansion/step-15-closed-graphs.md``. The first run
brings each graph in with Step 14's protocol, makes its questions and writes a pack for the independent checker. Run
again with the checker's verdicts in place, it applies them and seals the bank in the format of the study's runner. If
questions were reworded it stops once more, for a second reading of those. Nothing is ever made twice or overwritten.

A closed graph is opened only with ``ARIADNE_STEP15_HELD_OUT=open``. Making questions calls the model:
    python3 ~/.cache/ariadne-locks/model_slots.py --chat coordinator --max 32 -- uv run python scripts/era2_step15_closed.py ...
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
from collections import Counter
from pathlib import Path
from types import SimpleNamespace
from typing import Any

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))

from scripts import new_graph as N  # noqa: E402
from utils.graph_loader.protocol import absent as A  # noqa: E402
from utils.graph_loader.protocol import harder as H  # noqa: E402
from utils.graph_loader.protocol import probes as P  # noqa: E402
from utils.specialists.evalset import card_generator as CG  # noqa: E402

RULES = "docs/era-2-expansion/step-15-closed-graphs.md"
CHECKER = "docs/era-2-expansion/step-15-closed-graphs-check.md"
BANKS = REPO / "docs" / "evaluation" / "banks"
#: The files that decide which questions are made. Another version of any of them is refused.
FROZEN = {
    "utils/graph_loader/protocol/probes.py": "bd7b713fe08dfcbeb1b3e57c78c7c9566dd41b35f665b250288393a20cfb9a4d",
    "utils/graph_loader/protocol/harder.py": "26645e233f0824d4171231a1fba0ec3ae411ec4d46844088053a226d36fe3e9c",
    "utils/graph_loader/protocol/identify.py": "aece6cf1c3b7cb7991a71426cd28ae08632b8586e59e421f75528e7ca4093c13",
    "utils/specialists/evalset/card_generator.py": "1a20832aca71f047f3a6d007691746a479d23da868e1eb038711dee074b83765",
    "utils/graph_loader/protocol/absent.py": "8d8cb656ab0ac543a908d474ee7b8dd5c0be2f745dd8f2b73e51690617bd6f0d",
}
PROMPTS = "c35c9aee72328e241ddb7c426ab580a0f7230bf29bbf9743c00504887b8975b4"
WRITER_TEMPERATURE = 0.7
WANTED = {"answerable": 40, "harder": 12, "empty": 8, "not_in_graph": 6}
FEW = 30
MOST_WRONG = 0.05
VERDICTS = ("ok", "reword", "drop")
REASONS = ("answer_wrong", "other_direction", "asks_other", "two_readings", "unnatural", "gives_it_away", "is_in_graph")


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def prompts() -> str:
    """One checksum over every fixed text the model is given."""
    from utils.agent.validator import KIND_SYSTEM, KIND_USER
    from utils.graph_loader.protocol import identify as I

    every = (CG.SYS_QUESTION, CG.SYS_QUESTION_GENERAL, CG.SYS_REWORD, CG.SYS_REWORD_GENERAL, CG.SYS_DESCRIBE, CG.SYS_DESCRIBE_GENERAL,
             H.SYSTEM_PLAN, I.SYSTEM, KIND_SYSTEM, KIND_USER)
    return hashlib.sha256("\n\n".join(every).encode()).hexdigest()


def frozen_problems() -> list[str]:
    return [f"{f} is not the frozen version" for f, h in FROZEN.items() if sha(REPO / f) != h] + \
        ([] if prompts() == PROMPTS else ["a prompt is not the frozen one"])


# --------------------------------------------------------------------------- #
# From the generator's facts to the runner's format
# --------------------------------------------------------------------------- #


def followed(backend: Any, start: str, kind: str, steps: list[Any]) -> list[str]:
    """A harder question's links followed in one store, one after another."""
    from utils.agent.exact import SetSpec, fetch

    here, label = [start], kind
    for rel, way, to in steps:
        if not here:
            return []
        here = sorted(fetch(backend, SetSpec(tuple(here), rel, way, to, label), mode="keyset", page_size=200).ids)
        label = to
    return here


def disagreements(q: dict[str, Any], facts: H.Facts, stores: dict[str, Any]) -> list[str]:
    """Where one question's known answer is not the same from the files and from each store."""
    cg = q["card_gen"]
    if "steps" in (s := cg["slot"]):
        steps, start = [tuple(x) for x in s["steps"]], cg["anchor"]
    else:
        steps, start = [(s["rel"], s["direction"], s["target"])], cg["anchor_storage"]
    sets = facts.answer(start, steps, cg.get("condition"))
    bad = [] if sorted(sets[-1]) == sorted(cg["gold_ids"]) else ["files"]
    before = sorted(sets[len(steps) - 1])            # the condition is a property, and every property was compared at loading
    return bad + [b for b, x in stores.items() if followed(x, start, s["label"], steps) != before]


def group_of(q: dict[str, Any]) -> str:
    kind, tier = q["card_gen"]["kind"], q["card_gen"]["tier"]
    return "empty" if kind == "insufficient" else tier


def meaning(card: dict[str, Any], q: dict[str, Any], name: str) -> str:
    if "plan" in q:
        return q["plan"]
    cg, s = q["card_gen"], q["card_gen"]["slot"]
    ref = f"{name} ({cg['anchor']})" if name and name != cg["anchor"] else cg["anchor"]
    text = H.in_words(card, {"kind": s["label"], "ref": ref, "steps": [(s["rel"], s["direction"], s["target"])], "condition": None, "count": False})
    return text + ("" if cg["gold_ids"] else " There are none.")


def convert(card: dict[str, Any], facts: H.Facts, made: dict[str, Any], none: dict[str, Any]) -> list[dict[str, Any]]:
    """The kept questions in the format of docs/era-2-expansion/step-15-ways.md."""
    ds = card["dataset"]
    degree: Counter[str] = Counter()
    for (i, _, _), others in facts._to.items():
        degree[i] += len(others)

    def entry(i: str) -> dict[str, Any]:
        n = facts.nodes[i]
        return {"id": i, "graph_id": i, "label": n["label"], "name": n.get("name") or None}

    def row(q: dict[str, Any], group: str, start: str, means: str) -> dict[str, Any]:
        return {"id": f"{ds}-{q['id']}", "dataset": ds, "group": group, "question": q["question"], "means": means,
                "named_entries": [{**entry(start), "in_graph": True}], "links": degree[start]}

    out = []
    for q in [*made["questions"], *made[H.LINE]]:
        cg = q["card_gen"]
        if cg["kind"] not in ("answerable", "insufficient"):
            continue
        gold, count = sorted(cg["gold_ids"]), bool(cg.get("count"))
        start = cg.get("anchor_storage") or cg["anchor"]
        s = cg["slot"]
        fact = [start, s.get("steps") or [[s["rel"], s["direction"], s["target"]]], cg.get("condition"), count]
        r = row(q, group_of(q), start, meaning(card, q, facts.nodes[start].get("name") or ""))
        r |= {"expected_exit": "answer" if gold else "nothing_found", "answer_type": "number" if count else "ids", "answer": len(gold) if count else gold}
        r |= {} if count else {"answer_entries": [entry(i) for i in gold]}
        out.append(r | {"counted_entries": gold if count else None, "fact": fact})
    for q in none["questions"]:
        p = q["plan"]
        out.append(row(q, "not_in_graph", p["start"], q["means"]) | {
            "expected_exit": "not_in_graph", "answer_type": "ids" if p["entities"] else "value", "answer": None, "counted_entries": None,
            "fact": [p["start"], p["asked"]]})
    return out


def line_of(group: str) -> str:
    return group if group in ("empty", "not_in_graph") else "harder" if group in H.FORMS else "answerable"


def by_line(rows: list[dict[str, Any]]) -> dict[str, int]:
    got = Counter(line_of(r["group"]) for r in rows)
    return {k: got[k] for k in WANTED}


def format_problems(rows: list[dict[str, Any]]) -> list[str]:
    """What the runner would refuse or misread (utils/study/score.py ``question`` and scripts/era2_step15.py)."""
    bad = [f"{i}: the same id twice" for i, n in Counter(r["id"] for r in rows).items() if n > 1]
    for r in rows:
        want, kind, a = r["expected_exit"], r["answer_type"], r["answer"]
        ok = {"answer": (kind == "ids" and isinstance(a, list) and a) or (kind == "number" and isinstance(a, int) and a > 0),
              "nothing_found": a == [], "not_in_graph": a is None}.get(want)
        if not ok or not r["question"].strip() or not r["named_entries"]:
            bad.append(f"{r['id']}: not in the runner's format")
        if want == "answer" and kind == "ids" and [e["graph_id"] for e in r["answer_entries"]] != a:
            bad.append(f"{r['id']}: answer and answer_entries differ")
    return bad


# --------------------------------------------------------------------------- #
# Making
# --------------------------------------------------------------------------- #


def assemble(run: Any, writer: Any, code: dict[str, Any], settings: dict[str, Any]) -> dict[str, Any]:
    """Bring the graph in, make its questions, and check every known answer on both stores."""
    report = run.run("register", "questions")
    steps = report["steps"]
    failed = [s for s, e in steps.items() if not e["ok"]]
    q = steps.get("questions") or {}
    small = failed == ["questions"] and "answerable probes" in q["failed"] and not any(q["known_answers_that_disagree"].values())
    if failed and not small:                        # a small graph keeps what it has; any other failure stops here
        raise SystemExit(f"{run.reg.name}: {failed[0]} failed: {steps[failed[0]]['failed'][:600]}\nThe graph is not repaired: ask the owner.")
    card = json.loads(run.card_path.read_text())
    nodes, links = run._records()
    made = json.loads((run.work / "questions-made.json").read_text())
    used = frozenset(x["card_gen"]["anchor"] for x in [*made["questions"], *made[H.LINE]] if x["card_gen"].get("anchor"))
    none = A.make(card, nodes, links, writer, split_as=run.reg.split_as, used=used)
    facts = H.Facts(nodes, links)
    stores = {b: run.stores.exact(b, run.catalog(b)) for b in ("neo4j", "gremlin")}
    wrong = {f"{card['dataset']}-{x['id']}": bad for x in [*made["questions"], *made[H.LINE]]
             if x["card_gen"]["kind"] in ("answerable", "insufficient") and (bad := disagreements(x, facts, stores))}
    rows = convert(card, facts, made, none)
    if len(wrong) > MOST_WRONG * len(rows):
        raise SystemExit(f"{run.reg.name}: {len(wrong)} of {len(rows)} known answers differ between files and stores: ask the owner")
    rows = [r for r in rows if r["id"] not in wrong]
    if bad := format_problems(rows):
        raise SystemExit("\n".join(bad[:10]))
    return {"graph": run.reg.name, "code": code, "settings": settings, "questions": rows, "made": by_line(rows),
            "left_out_kinds": {k: v for k, v in made["made"].items() if k in ("out_of_coverage", "ambiguous")} | {"described": len(made[P.LINE])},
            "refused_by_generator": dict(Counter(f"{r['part']}: {r['reason'].split(':')[0]}" for r in [*made["refused"], *none["refused"]]
                                                 if r["part"] not in ("out_of_coverage", "ambiguous", P.LINE))),
            "not_worded": made["dropped"], "topics_passed_over": none["topics_passed_over"], "answers_that_differ": wrong,
            "graph_files": steps["register"]["hashes"], "card_sha256": steps["card"]["sha256"], "made_from": made["made_from"]}


def pack(rows: list[dict[str, Any]], run_dir: Path, canonical: Path, card: Path) -> dict[str, Any]:
    keep = ("id", "group", "question", "means", "named_entries", "expected_exit", "answer_type", "answer", "answer_entries", "counted_entries", "fact")
    return {"instructions": CHECKER, "card": str(card.resolve()), "nodes": str((canonical / "nodes.jsonl").resolve()),
            "links": str((canonical / "relationships.jsonl").resolve()), "write_to": str((run_dir / "verdicts.jsonl").resolve()),
            "questions": [{k: r[k] for k in keep if r.get(k) is not None or k == "answer"} for r in rows]}


# --------------------------------------------------------------------------- #
# The check's verdicts, and the seal
# --------------------------------------------------------------------------- #


def read_verdicts(path: Path, ids: set[str]) -> dict[str, dict[str, Any]]:
    got: dict[str, dict[str, Any]] = {}
    for n, line in enumerate(path.read_text().splitlines(), 1):
        if not line.strip():
            continue
        v = json.loads(line)
        if v.get("id") not in ids or v["id"] in got or v.get("verdict") not in VERDICTS:
            raise SystemExit(f"{path.name} line {n}: an unknown or repeated id, or a verdict that is not one of {VERDICTS}")
        if v["verdict"] != "ok" and v.get("reason") not in REASONS:
            raise SystemExit(f"{path.name} line {n}: the reason must be one of {REASONS}")
        got[v["id"]] = v
    if missing := ids - set(got):
        raise SystemExit(f"{path.name}: {len(missing)} questions have no verdict")
    return got


def new_wording(r: dict[str, Any], text: str) -> str | None:
    """Why a proposed wording can't be taken: the entity must still be named the way it was, and the wording be new."""
    text = " ".join((text or "").split())
    if not text or text == r["question"]:
        return "no new wording"
    n = r["named_entries"][0]
    for ref in (n["id"], n["name"]):
        if ref and ref.lower() in r["question"].lower() and ref.lower() not in text.lower():
            return "the entity is no longer named as it was"
    return None


def apply(rows: list[dict[str, Any]], verdicts: dict[str, dict[str, Any]]) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, str]]]:
    """(questions that stand, questions reworded, questions dropped). Only a wording is ever repaired, never an answer."""
    stand, again, dropped = [], [], []
    for r in rows:
        v = verdicts[r["id"]]
        if v["verdict"] == "ok":
            stand.append(r)
        elif v["verdict"] == "reword" and v["reason"] not in ("answer_wrong", "is_in_graph") and not (why := new_wording(r, v.get("wording", ""))):
            again.append({**r, "question": " ".join(v["wording"].split()), "worded_by": "checker", "first_wording": r["question"]})
        else:
            reason = v["reason"] if v["verdict"] == "drop" or v["reason"] in ("answer_wrong", "is_in_graph") else f"{v['reason']}, {why}"
            dropped.append({"id": r["id"], "line": line_of(r["group"]), "reason": reason})
    return stand, again, dropped


def twice(rows: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], list[dict[str, str]]]:
    """No wording stands twice; the first one by id stays."""
    seen: set[str] = set()
    out, dropped = [], []
    for r in sorted(rows, key=lambda r: r["id"]):
        text = re.sub(r"\W+", " ", r["question"].lower()).strip()
        if text in seen:
            dropped.append({"id": r["id"], "line": line_of(r["group"]), "reason": "the same wording twice"})
        else:
            seen.add(text)
            out.append(r)
    return out, dropped


README = """# Study questions, {graph} — SEALED

**Sealed before any way of answering was asked one of these questions. Nobody who builds or tunes a way of answering may
read `bank.json`.** Nothing here is changed after a reply has been seen.

- Made by `scripts/era2_step15_closed.py` under the rules in `{rules}`, which were fixed before the graph was opened.
- **One dependence:** Qwen 4.0 35B words these questions, and the same model later answers them, in all five ways alike. Facts and
  known answers come from code. An independent checker read every wording and known answer against the graph.
- Made, dropped and short per kind, the checksums and the model settings are in `meta`.
"""


def seal(folder: Path, made: dict[str, Any], rows: list[dict[str, Any]], dropped: list[dict[str, str]], reworded: int, trial: bool) -> dict[str, Any]:
    if folder.exists():
        raise SystemExit(f"{folder} exists: a sealed bank is never written again")
    if bad := format_problems(rows):
        raise SystemExit("\n".join(bad[:10]))
    kept = by_line(rows)
    facts = Counter(json.dumps(r["fact"], sort_keys=True) for r in rows)
    meta = {"study": "Era 2 Step 15, closed graph" if not trial else "a try: no result", "dataset": made["graph"], "sealed": not trial, "n": len(rows),
            "generator": {"rules": P.RULES, "seed": P.SEED, "not_in_graph_rules": A.RULES, "files": FROZEN, "prompts": PROMPTS},
            "rules": {f: sha(REPO / f) for f in (RULES, CHECKER)}, "worded_and_answered_by_the_same_model": True,
            **{k: made[k] for k in ("code", "settings", "made", "left_out_kinds", "refused_by_generator", "not_worded", "topics_passed_over",
                                    "answers_that_differ", "graph_files", "card_sha256")},
            "kept": kept, "short": {k: n - kept[k] for k, n in WANTED.items() if kept[k] < n}, "few": kept["answerable"] < FEW,
            "exits": dict(Counter(r["expected_exit"] for r in rows)), "reworded_by_checker": reworded, "dropped_by_check": dropped,
            "distinct_facts": len(facts)}
    folder.mkdir(parents=True)
    out = [{k: v for k, v in r.items() if k != "counted_entries"} for r in rows]
    (folder / "bank.json").write_text(json.dumps({"meta": meta, "questions": out}, indent=1, ensure_ascii=False) + "\n")
    (folder / "README.md").write_text(README.format(graph=made["graph"], rules=RULES))
    return meta


def go_on(work: Path, folder: Path, canonical: Path, card: Path, trial: bool) -> str:
    """What the verdicts allow: ask for them, ask for a second reading, or seal."""
    made = json.loads((work / "made.json").read_text())
    if folder.exists():
        return f"{made['graph']}: sealed already"
    rows = made["questions"]
    first = work / "verdicts.jsonl"
    if not first.exists():
        return f"{made['graph']}: made {made['made']}. The checker reads {work / 'pack.json'} by {CHECKER} and writes {first}"
    stand, again, dropped = apply(rows, read_verdicts(first, {r["id"] for r in rows}))
    if again:
        second = work / "again" / "verdicts.jsonl"
        if not second.exists():
            second.parent.mkdir(exist_ok=True)
            (second.parent / "pack.json").write_text(json.dumps(pack(again, second.parent, canonical, card), indent=1, ensure_ascii=False))
            return f"{made['graph']}: {len(again)} reworded. Another checker reads {second.parent / 'pack.json'} and writes {second}"
        fine = read_verdicts(second, {r["id"] for r in again})
        dropped += [{"id": r["id"], "line": line_of(r["group"]), "reason": f"reworded, then {fine[r['id']]['reason']}"} for r in again if fine[r["id"]]["verdict"] != "ok"]
        again = [r for r in again if fine[r["id"]]["verdict"] == "ok"]
    if (wrong := sum("answer_wrong" in d["reason"] or "is_in_graph" in d["reason"] for d in dropped)) > MOST_WRONG * len(rows):
        raise SystemExit(f"{made['graph']}: the check calls {wrong} of {len(rows)} known answers wrong: nothing is sealed, ask the owner")
    kept, same = twice([*stand, *again])
    meta = seal(folder, made, kept, dropped + same, sum(r.get("worded_by") == "checker" for r in kept), trial)
    return f"{made['graph']}: sealed {meta['n']} questions {meta['kept']}, dropped {dict(Counter(d['reason'] for d in meta['dropped_by_check']))}"


def make_graph(graph: str, data: Path, work: Path) -> None:
    from scripts.era2_card_bank import writer_for
    from utils.agent.runner import RegistryModel
    from utils.config import load_env
    from utils.graph_loader.protocol.registration import load
    from utils.graph_loader.protocol.steps import LiveStores, Run
    from utils.llm import registry

    load_env()
    reg = load(N.registration_file(graph))                    # refuses a closed graph unless it may be opened now
    if not (slots := os.environ.get("ARIADNE_MODEL_SLOTS")):
        raise SystemExit("making questions calls the model: run this under model_slots.py")
    spec = registry.load()[N.MODEL]
    judge = RegistryModel(spec, reasoning=spec.reasoning_default)       # checks who is serving, first
    writer = writer_for(spec, WRITER_TEMPERATURE)
    settings = {"model": spec.name, "alias": spec.alias, "served": judge.served_model, "reasoning": spec.reasoning_default, "max_tokens": spec.max_tokens,
                "temperature": {"writer": WRITER_TEMPERATURE, "reader": 0.0}, "slots": int(slots)}
    N.DATA = data
    N.cmd_up(SimpleNamespace(graph=graph))
    stores = LiveStores(reg, data)
    try:
        run = Run(reg, data, stores, writer=writer, model=judge, judge=judge, provenance=N.provenance(), workers=int(slots), slots=slots)
        made = assemble(run, writer, N.provenance(), settings)
    finally:
        stores.close()
        N.cmd_down(SimpleNamespace(graph=graph))
    work.mkdir(parents=True)
    (work / "pack.json").write_text(json.dumps(pack(made["questions"], work, run.canonical, run.card_path), indent=1, ensure_ascii=False))
    (work / "made.json").write_text(json.dumps(made, indent=1, ensure_ascii=False))


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("graphs", nargs="+")
    ap.add_argument("--try", dest="trial", action="store_true", help="an opened graph; needs --out, and nothing is sealed")
    ap.add_argument("--out", type=Path, help="with --try: a folder outside the question banks")
    a = ap.parse_args(argv)
    if a.trial != bool(a.out) or (a.out and BANKS in [a.out.resolve(), *a.out.resolve().parents]):
        raise SystemExit("--try and --out go together, and a try is never written to the question banks")
    if bad := frozen_problems():
        raise SystemExit("\n".join(bad))
    if N.provenance()["dirty"] or N._git("status", "--porcelain", "--", RULES, CHECKER):
        raise SystemExit("commit the code and the rules first: a bank has to name what made it")
    if a.out:
        a.out = a.out.resolve()
    os.chdir(REPO)                                   # a registration names its source from here
    data = a.out / "data" if a.trial else (REPO / N.DATA)
    for graph in a.graphs:
        work = data / "closed" / graph
        if not (work / "made.json").exists():
            make_graph(graph, data, work)
        folder = (a.out if a.trial else BANKS) / f"study-closed-{graph}"
        print(go_on(work, folder, data / "graphs" / graph / "canonical", data / "source_cards" / f"{graph}.json", a.trial))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
