#!/usr/bin/env python3
"""``main.py --ask``, ``--answer``, ``--switch`` and ``--readings`` (Era 2, Step 12).

A person at a terminal can be asked which entry they meant. When the input is a pipe or a scheduled
job nobody can answer, so the run is started non-interactive and never waits.
"""

from __future__ import annotations

import collections
import sys
from collections.abc import Callable
from typing import Any

from utils.agent.catalog import words
from utils.agent.clarify import ResumeError
from utils.agent.contracts import AnswerEnvelope, Clarification, ClarifyQuestion, Interpretation, ReadingRef
from utils.agent.service import Runs
from utils.agent.switch import SwitchError

RUN = "uv run main.py"


def _say(text: str = "") -> None:
    print(text, flush=True)


def _results(n: int | None) -> str:
    return "" if n is None else f"({n} result{'' if n == 1 else 's'})"


def _also(refs: list[ReadingRef]) -> str:
    return "; ".join(f"{r.label}{f' - {r.detail}' if r.detail else ''}" for r in refs)


def interpretation_lines(run_id: str, i: Interpretation) -> list[str]:
    """How a shared name was read, and how to take another reading (A9, A10)."""
    if i.by == "every":                             # the answer itself opens by saying so
        return [f"For {r.id} only:  {RUN} --switch {run_id} {r.id}" for r in i.others if r.total]
    if i.chosen is None:
        return [f"You asked for every entry named \"{i.name}\"."]
    first = (f"You chose {i.chosen.label} for \"{i.name}\"." if i.by == "caller" else
             f"I took \"{i.name}\" to mean {i.chosen.label}, because {i.reason}.")
    if not i.others:
        return [first]
    return [f"{first} It is also the name of: {_also(i.others)}",
            *(f"  for {r.id} instead:  {RUN} --switch {run_id} {r.id}" for r in i.others if r.total)]


def show(env: AnswerEnvelope) -> int:
    """Print an answer. Returns the exit code."""
    if env.status == "error":
        _say(f"The run failed: {env.reason}")
        return 1
    if env.answer is not None:
        _say(env.answer.text)
        if env.status == "partial":
            _say("\nThis list is not complete: a limit cut it short.")
    else:
        _say(f"No answer: {env.reason}")
        for a in env.alternatives:
            _say(f"\n  {a.label}  {_results(a.set.total)}{'  (more likely)' if a.likelier else ''}")
            if a.detail:
                _say(f"     {a.detail}")
            if a.id:
                _say(f"     {RUN} --switch {env.run_id} {a.id}")
    for i in env.interpretations:
        if i.by == "every" and len(env.interpretations) > 1:
            continue                                # an answer on several shared names cannot be switched (A10)
        _say()
        for line in interpretation_lines(env.run_id, i):
            _say(line)
    _say(f"\nRun {env.run_id}")
    return 0


def show_question(q: ClarifyQuestion, why: str = "") -> None:
    _say(f"\n{q.question}" + (f"  ({why})" if why else "") + "\n")
    for n, o in enumerate(q.options, 1):
        _say("  ".join(x for x in (f"  {n}", o.label, words(o.kind) if o.kind else "", _results(o.total)) if x))
        if o.detail:
            _say(f"     {o.detail}")
    if q.allow_all:
        _say("  a  all of them, listed separately")
    if q.more:
        _say(f"  and {q.more} more: type a name or an identifier")


def to_answer(n: int, q: ClarifyQuestion, typed: str) -> dict[str, Any]:
    """What a person typed, as the answer to question ``n``: a number, ``a``, or an identifier or words."""
    t = typed.strip()
    if t.isdigit() and 1 <= int(t) <= len(q.options):
        return {"question": n, "choice": q.options[int(t) - 1].label}
    if q.allow_all and t.lower() in ("a", "all"):
        return {"question": n, "all": True}
    if t.isdigit():
        raise ValueError(f"there is no choice {t}")
    return {"question": n, "text": t}


def _prompt(clar: Clarification, read: Callable[[str], str]) -> list[dict[str, Any]] | None:
    """The person's answers, or ``None`` when they would rather decide later."""
    out = []
    for n, q in enumerate(clar.questions):
        show_question(q, clar.why if n == 0 else "")
        numbers = ", ".join(str(i) for i in range(1, len(q.options) + 1))
        while True:
            try:
                typed = read(f"\nYour choice [{numbers}{', a' if q.allow_all else ''}, or type a name; "
                             "Enter to decide later]: ")
            except (EOFError, KeyboardInterrupt):
                typed = ""
            if not typed.strip():
                return None
            try:
                out.append(to_answer(n, q, typed))
                break
            except ValueError as exc:
                _say(f"{exc}.")
    return out


def _later(run_id: str, clar: Clarification) -> None:
    _say(f"\nThe run is waiting. To go on:  {RUN} --answer {run_id} " + " ".join("1" for _ in clar.questions))


def run_ask(question: str, source: str | None, *, runs: Runs | None = None, interactive: bool | None = None,
            read: Callable[[str], str] = input) -> int:
    interactive = sys.stdin.isatty() if interactive is None else interactive
    with runs or Runs() as r:
        graphs = r.graphs()
        if source is None and len(graphs) == 1:
            source = graphs[0]
        if source not in graphs:
            _say(f"Say which graph to ask with --source: {', '.join(graphs)}")
            return 2
        run_id = r.start(question, source, interactive=interactive)
        env = r.drive(run_id)
        if env.clarification is None:
            return show(env)
        answers = _prompt(env.clarification, read)
        if answers is None:
            _later(run_id, env.clarification)
            return 0
        r.accept(run_id, answers)
        _say()
        return show(r.drive(run_id))


def run_answer(run_id: str, typed: list[str], *, runs: Runs | None = None) -> int:
    with runs or Runs() as r:
        try:
            clar = r.waiting(run_id)
            if clar is None:
                if r.unfinished_answer(run_id):
                    _say("This run already had its answer and stopped before the end. Finishing it.\n")
                    return show(r.drive(run_id))
                r.accept(run_id, [])                # says why nothing can be recorded
            elif not typed:
                for q in clar.questions:
                    show_question(q)
                _later(run_id, clar)
                return 0
            else:
                if len(clar.questions) == 1:
                    typed = [" ".join(typed)]
                if len(typed) != len(clar.questions):
                    _say(f"This run asks {len(clar.questions)} questions; give one answer for each.")
                    return 2
                r.accept(run_id, [to_answer(n, q, t) for n, (q, t) in enumerate(zip(clar.questions, typed))])
        except (ResumeError, ValueError) as exc:
            _say(f"Nothing was recorded: {getattr(exc, 'detail', exc)}.")
            return 1
        return show(r.drive(run_id))


def run_switch(run_id: str, reading: str, *, runs: Runs | None = None) -> int:
    with runs or Runs() as r:
        try:
            return show(r.switch(run_id, reading))
        except SwitchError as exc:
            _say(f"Nothing was changed: {exc.detail}.")
            return 1


def run_readings(*, runs: Runs | None = None) -> int:
    """The totals and the cases of every shared name met, so that anyone can check the choices."""
    with runs or Runs() as r:
        rows = r.readings()
    if not rows:
        _say("No run met a shared name.")
        return 0
    count = collections.Counter(f"decided by {row['by']}" if row["outcome"] == "decided" else row["outcome"].replace("_", " ")
                                for row in rows)
    for what, n in count.most_common():
        _say(f"{n:5d}  {what}")
    for row in rows:
        others = ", ".join(x["id"] for x in row.get("readings") or [] if x["id"] != row.get("chosen"))
        what = {"decided": f"took {row.get('chosen') or 'every entry'} ({row.get('by')}): {row.get('reason')}",
                "asked": "asked", "unanswered": "nobody could be asked; every entry was given",
                "not_relevant": f"did not matter: {row.get('why')}"}[row["outcome"]]
        _say(f"\n{row['run_id']}  {row['question']}\n  \"{row['name']}\": {what}" + (f"\n  other entries: {others}" if others else ""))
        for reply in row.get("replies") or []:
            _say(f"  the model said {reply.get('reading')}, quoting \"{reply.get('quote', '')}\": {reply.get('reason', '')}")
    return 0


__all__ = ["interpretation_lines", "run_answer", "run_ask", "run_readings", "run_switch", "show", "to_answer"]
