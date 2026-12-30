#!/usr/bin/env python3
"""The analysis of a run of Era 2 Step 15 as one text: every table under both scoring rules, side by side.

The lenient rule decides the gates; the strict one stands beside it and decides nothing. It only prints what :mod:`utils.study.score` worked out and what the rows hold; it decides nothing. The proof and
the main run are written by the same code, and a proof says at the top that it is no result.
"""

from __future__ import annotations

from collections import Counter
from typing import Any

from utils.study.score import draw_group, fact_of

DECIDES = ("**The lenient rule decides the gates.** The strict rule stands beside it for comparison and decides nothing. This was settled on 2026-12-29, "
           "before any question of the study was run.")
RULES = (("main", "lenient"), ("strict", "strict"))
GATE = {"G1": "Ariadne on Neo4j is confidently wrong less often than free Cypher (interval below 0)",
        "G2": "Ariadne on Neo4j is exact at most 0.05 less often than free Cypher",
        "G3": "Ariadne on Gremlin is exact at least 0.10 more often than free Gremlin",
        "G4": "Ariadne scores the same on both databases in at least 0.99 of the pairs",
        "G5": "of what Ariadne answers, at least 0.90 is exact, on each database"}
OUTCOMES = ("exact", "right_refusal", "partly", "wrong", "wrong_refusal", "no_answer", "needs_reading", "lost")


def audit(meta: dict[str, Any], rows: list[dict[str, Any]], asked: dict[str, dict[str, Any]], tries: list[dict[str, Any]]) -> dict[str, list[str]]:
    """What must hold for every row, and the runs for which it does not."""
    want = {**meta["in_force"], **meta["budget"]}
    bad: dict[str, list[str]] = {
        "made by the commit of the run": [], "answered by the model of the run": [], "made with the settings of the run": [],
        "given the prompt on record": [], "sent the question as it is in the file": [], "without a lost model call": [],
        "without a fault of the harness": [], "with every result kept whole": []}
    checks = {
        "made by the commit of the run": lambda r: r["commit"] == meta["commit"],
        "answered by the model of the run": lambda r: r.get("served_model") == meta["model"]["served"],
        "made with the settings of the run": lambda r: r.get("settings") == want,
        "given the prompt on record": lambda r: r.get("prompt_sha256") == meta["prompts"][f"{r['dataset']}.{r['way']}"]["prompt_sha256"],
        "sent the question as it is in the file": lambda r: r.get("question_sent") == asked[r["id"]]["question"],
        "without a lost model call": lambda r: not r.get("lost_calls") and r["status"] != "error",
        "without a fault of the harness": lambda r: r["status"] != "harness_error",
        "with every result kept whole": lambda r: not any((x.get("table") or {}).get("capped") for x in (r.get("answer") or {}).get("results") or [])}
    for r in rows:
        for name, ok in checks.items():
            if not ok(r):
                bad[name].append(f"{r['way']}/{r['repeat']}/{r['id']}")
    made = {(r["way"], r["repeat"], r["id"]) for r in rows}
    bad["made at all"] = [f"{w}/{n}/{i}" for w in meta["ways"] for n in range(1, meta["repeats"] + 1) for i in asked if (w, n, i) not in made]
    bad["made in one try"] = sorted({f"{r['way']}/{r['repeat']}/{r['id']}" for r in tries if r["try"] > 1})
    return bad


def _n(v: Any, digits: int = 3) -> str:
    return "-" if v is None else f"{v:.{digits}f}" if isinstance(v, float) else str(v)


def _table(head: list[str], rows: list[list[Any]]) -> list[str]:
    return ["| " + " | ".join(head) + " |", "|" + "---|" * len(head), *("| " + " | ".join(map(str, r)) + " |" for r in rows), ""]


def _facts(asked: dict[str, dict[str, Any]]) -> list[str]:
    """How many questions and how many different facts each graph has."""
    held: dict[str, list[tuple[str, ...]]] = {}
    for q in asked.values():
        held.setdefault(q["dataset"], []).append(draw_group({**q, "fact": fact_of(q)}))
    return _table(["graph", "questions", "different facts", "most questions on one fact"],
                  [[d, len(v), len(set(v)), max(Counter(v).values())] for d, v in sorted(held.items())])


def _shares(lenient: dict[str, Any], strict: dict[str, Any]) -> list[str]:
    def both(w: str, k: str) -> str:
        return f"{_n(lenient[w][k])} / {_n(strict[w][k])}"

    return _table(["way", "runs", "right in all", "exact", "confidently wrong", "of these with nothing right", "answered", "exact of answered", "right that there is none",
                   "wrongly none", "steps", "tokens", "seconds"],
                  [[w, s["runs"], both(w, "right"), both(w, "exact"), both(w, "confidently_wrong"), _n(s["confidently_wrong_no_overlap"]), _n(s["answered"]),
                    both(w, "exact_of_answered"), _n(s["right_not_in_graph"]), _n(s["wrong_not_in_graph"]), _n(s["steps"], 2), _n(s["tokens"], 0), _n(s["seconds"], 1)]
                   for w, s in lenient.items()])


def _outcomes(lenient: dict[str, Any], strict: dict[str, Any]) -> list[str]:
    def one(w: str, k: str) -> str:
        a, b = lenient[w]["outcomes"].get(k, 0), strict[w]["outcomes"].get(k, 0)
        return str(a) if a == b else f"{a} / {b}"

    return _table(["way", *(o.replace("_", " ") for o in OUTCOMES)], [[w, *(one(w, o) for o in OUTCOMES)] for w in lenient])


def _gate(g: dict[str, Any] | None) -> str:
    if g is None:
        return "-"
    if "shares" in g:
        said = ", ".join(_n(v) for v in g["shares"].values())
    elif "pairs" in g:
        said = f"{g['same']} of {g['pairs']} ({_n(g['share'])})"
    else:
        said = f"{g['difference']:+.3f} [{g['low']:+.3f}, {g['high']:+.3f}], {g['questions']} questions"
    return said + (": passed" if g["passed"] else ": NOT passed")


def _gates(lenient: dict[str, Any], strict: dict[str, Any]) -> list[str]:
    return _table(["gate", "asks", "lenient (decides)", "strict (for comparison)"], [[g, GATE[g], _gate(lenient[g]), _gate(strict[g])] for g in GATE])


def _differences(lenient: list[dict[str, Any]], strict: list[dict[str, Any]]) -> list[str]:
    return _table(["way", "minus", "share", "lenient", "strict"], [
        [a["a"], a["b"], a["measure"].replace("_", " "), *(f"{x['difference']:+.3f} [{x['low']:+.3f}, {x['high']:+.3f}]" for x in (a, b))]
        for a, b in zip(lenient, strict, strict=True)])


def _needed(scores: dict[str, Any]) -> list[str]:
    """The mark that was fixed before the runs: it has to hold before and after the second reading."""
    second = scores.get("after_second_reading")
    seen = [("by the rule", scores["main"]["needed"], scores["strict"]["needed"], scores["final"])]
    if second:
        seen.append(("after the second reading", second["needed"], second["strict"]["needed"], scores["final"] and not second["unread"]))
    holds = len(seen) == 2 and all(final and a["holds"] for _, a, _, final in seen)
    said = "It holds." if holds else "**It does not hold.**" if any(final and not a["holds"] for _, a, _, final in seen) else "It isn't settled yet: replies still have to be read."
    return ["## Is Ariadne needed for two databases?", "", "The mark, fixed before the runs: over two databases Ariadne is right in all in more runs than the model that writes "
            "its own queries, with the whole 95% interval above 0, under the lenient rule, before and after the second reading. " + said, "",
            *_table(["two-engines minus free-two-engines, right in all", "lenient (decides)", "strict (for comparison)", "all replies read"], [
                [name, *(f"{x['difference']:+.3f} [{x['low']:+.3f}, {x['high']:+.3f}], {x['questions']} questions" for x in (a, b)), "yes" if final else "no"]
                for name, a, b, final in seen])]


def write(meta: dict[str, Any], scores: dict[str, Any], rows: list[dict[str, Any]], held: dict[str, list[str]], sittings: list[dict[str, Any]],
          *, purpose: str, asked: dict[str, dict[str, Any]]) -> str:
    proof, ways = purpose == "proof", {k: scores[k]["ways"] for k, _ in RULES}
    layouts = "by_links" in scores
    out = [f"# Era 2 Step 15: {'one question over two graphs' if layouts else 'the five ways of answering'}{', a small try' if proof else ''}", ""]
    if proof:
        out += ["**This is no result.** It proves that the runner, the scorer and this report work on real data. The questions come from "
                "graphs and tuning banks that were seen while the ways were built, there are few of them, and no claim may rest on a number below.", ""]
    if not scores["final"]:
        out += [f"**Not final:** {len(scores['needs_reading'])} runs need a person's reading. They are in no share.", ""]
    kinds = Counter(q["dataset"] for q in asked.values())
    m = meta["model"]
    out += ["## What was run", "",
            f"- Commit `{meta['commit']}`, seed {meta['seed']}, {meta['repeats']} repeats, ways: {', '.join(meta['ways'])}.",
            f"- {len(asked)} questions: {', '.join(f'{n} on {d}' for d, n in sorted(kinds.items()))}.",
            f"- Model {m['name']} (served as {m['served']}), thinking {m['thinking']}, at most {m['max_tokens']:,} tokens a call.",
            f"- Each run: at most {meta['budget']['steps']} model calls and {meta['budget']['seconds']:g} s. Answer check V11: {'on' if meta['in_force']['v11'] else 'off'}.",
            f"- {len(rows)} runs in {sum(s['seconds'] for s in sittings) / 60:.1f} minutes, with {'/'.join(str(s['workers']) for s in sittings)} at once.", "",
            "## Questions and facts", "", "One fact can stand in several wordings, and those questions aren't independent. So every 95% interval below draws facts, not "
            "questions, and a drawn fact brings all its questions. A question whose file names no fact counts as a fact of its own. The differences themselves "
            "are plain means over questions.", "", *_facts(asked),
            "## Is every row sound?", "", *_table(["every run was", "runs for which this is not so"], [
                [k, "none" if not v else f"{len(v)}: {', '.join(v[:5])}{' ...' if len(v) > 5 else ''}"] for k, v in held.items()]),
            "## Outcomes", "", "Where two numbers stand, the first is the lenient rule and the second the strict one "
            "(`docs/era-2-expansion/step-15-ways.md`, section 5).", "", DECIDES, "",
            "Where the graph holds nothing that was asked for, a reply that says so clearly counts as right, also when it adds what is nearby. A person who does "
            "not see the way decides this.", "",
            *_outcomes(ways["main"], ways["strict"]), *_shares(ways["main"], ways["strict"])]
    if layouts:
        def both(x: dict[str, float] | None) -> str:
            return "-" if x is None else f"{x['mean']:.2f} / {x['median']:.2f}"

        out += ["## Seconds, by the number of links of the starting entry", "", "Mean / median. \"Stores\" is the time the tools took, most of it in the databases.", "",
                *_table(["links", "way", "questions", "runs", "exact", "seconds", "model", "stores"], [
                    [x["links"], x["way"], x["questions"], x["runs"], f"{_n(x['exact'])} / {_n(x['exact_strict'])}", *(both(x[k]) for k in ("seconds", "model_seconds", "tool_seconds"))]
                    for x in scores["by_links"]]),
                *_table(["way", "minus", "of", "difference"], [
                    [x["a"], x["b"], {"seconds": "seconds, the whole run", "tool_seconds": "seconds, the stores"}.get(x["measure"], x["measure"]),
                     f"{x['difference']:+.2f} [{x['low']:+.2f}, {x['high']:+.2f}], {x['questions']} questions"] for x in scores["seconds_between"]])]
    else:
        out += ["## Gates", "", DECIDES + " Differences are paired by question; the 95% interval draws facts.", "",
                *_gates(scores["main"]["gates"], scores["strict"]["gates"])]
    if "gates_if_open_runs_are" in scores and not layouts:
        g = scores["gates_if_open_runs_are"]
        out += ["The same gates if every run that needs reading were settled at its worst, and at its best:", "",
                *_table(["gate", "lenient, worst", "lenient, best", "strict, worst", "strict, best"],
                        [[k, *(_gate(g[r][e][k]) for r in ("lenient", "strict") for e in ("at_least", "at_most"))] for k in GATE])]
    if scores["main"].get("needed"):
        out += _needed(scores)
    out += ["## Paired differences", "\"Right in all\" is exact, or a right \"it isn't there\".", "", *_differences(scores["main"]["differences"], scores["strict"]["differences"])]
    out += ["## The same question in two layouts" if layouts else "## The same question on two databases", "", *_table(["ways", "lenient", "strict"], [
        [f"{a['a']}, {a['b']}", *(f"{x['same']} of {x['pairs']}" for x in (a, b))]
        for a, b in zip(scores["main"]["agreement"], scores["strict"]["agreement"], strict=True)])]
    if agree := scores.get("only_if_all_agree"):
        out += [f"## Answer only if all {agree['repeats']} repeats agree", "", *_outcomes(agree["ways"], agree["strict"]["ways"]),
                *_shares(agree["ways"], agree["strict"]["ways"])]
    if "with_v11" in scores:
        out += ["## With answer check V11", "", f"It changed {len(scores['v11_changed'])} runs.", "",
                *_shares(scores["with_v11"]["ways"], scores["with_v11_strict"]["ways"]),
                *_gates(scores["with_v11"]["gates"], scores["with_v11_strict"]["gates"])]
    if second := scores.get("after_second_reading"):
        out += ["## After the second reading", "", "A person who doesn't see the way read the replies the rule had called wrong or partly right, of all ways alike. Here "
                "their verdict stands in place of the rule's, under both rules. The tables above don't change.", "",
                *([f"**{len(second['unread'])} of these replies have no verdict yet** and count as before.", ""] if second["unread"] else []),
                *_table(["way", "the rule's word -> the reader's"], [[w, ", ".join(f"{k}: {n}" for k, n in sorted(v.items())) or "-"] for w, v in second["verdicts"].items()]),
                "Exact replies went to the reader among the others, not marked. They change no table:", "",
                *_table(["way", "exact replies read", "doubted by the reader"], [[w, c["read"], c["doubted"]] for w, c in second["controls"].items()]),
                *_outcomes(second["ways"], second["strict"]["ways"]), *_shares(second["ways"], second["strict"]["ways"]),
                *_differences(second["differences"], second["strict"]["differences"])]
    for kind, of in (scores.get("asked_by") or {}).items():
        out += [f"## Asked by {kind}: {of['questions']} questions", "", "The wording holds a code of an entry, or its identifier." if kind == "code" else
                "The wording holds no code of an entry and no identifier.", ""]
        for name, said in (("by_the_rule", "By the rule:"), ("after_second_reading", "After the second reading:")):
            if name in of:
                a, b = of[name]["lenient"], of[name]["strict"]
                out += [said, "", *_outcomes(a["ways"], b["ways"]), *_shares(a["ways"], b["ways"]), *_differences(a["differences"], b["differences"])]
    for part in ("dataset", "group", "answer_type"):
        out += [f"## By {part}", "", *_table([part, "way", "runs", "exact", "confidently wrong", "needs reading"], [
            [v, w, s["runs"], *(f"{_n(s[k])} / {_n(scores[f'by_{part}_strict'][v][w][k])}" for k in ("exact", "confidently_wrong")), s["needs_reading"]]
            for v, of in scores[f"by_{part}"].items() for w, s in of.items()])]
    return "\n".join(out)


__all__ = ["audit", "write"]
