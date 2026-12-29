#!/usr/bin/env python3
"""Text that came out of a graph is data (Era 2, Step 13).

A name, a description or a property value may have been written by anyone. Two things can go
wrong when a model reads it:

* it can hold a **control token** (``<|im_start|>``, ``[INST]``, ``</think>`` ...). The server
  parses those in the rendered prompt, so planted ones could open a turn of their own.
  :func:`defuse` makes each one inert by swapping its first character for a look-alike;
* it can hold an **instruction**. :func:`wrap` puts it in ``<untrusted source="...">`` ...
  ``</untrusted>``, a block it cannot close itself, which the prompt can then say is never an
  instruction.

:func:`render_result` does both to one tool result: the few fields our own code writes stay
outside, everything else goes in one block. A field nobody listed is wrapped, so a new field is
safe until someone decides otherwise.

The run log keeps the original text. :class:`Originals` remembers what a run defused, so that a
name the model copies back into a call finds the entity it came from.

The agent loop calls this module when it builds the model's messages (docs/era-2-expansion/agent-loop.md
§ 5, U1-U7) and only while ``ARIADNE_UNTRUSTED_WRAP`` is on. The token pattern began as GAIFA's
(``services/agent/agent/llm.py``). Nothing here names a graph.
"""

from __future__ import annotations

import json
import os
import re
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Any

SWITCH = "ARIADNE_UNTRUSTED_WRAP"


def wrap_on() -> bool:
    """``ARIADNE_UNTRUSTED_WRAP``, read at call time. Off until its measurement has passed."""
    return os.environ.get(SWITCH, "").strip().lower() in {"1", "true", "yes", "on"}


#: Control tokens by family. Capitals make no difference.
FAMILIES: dict[str, str] = {
    # <|im_start|>, <|eot_id|>, <|channel|>; Gemma 4's one-sided <|turn> and <turn|>
    "bar": r"<\|[^<>|\n]{0,60}\|>|<\|[A-Za-z_][\w.-]{0,60}>|<[A-Za-z_][\w.-]{0,60}\|>",
    # DeepSeek's full-width bars
    "wide_bar": r"<｜[^<>｜\n]{0,60}｜>",
    # Gemma turns and the plain tags several families keep as single tokens
    "tag": (r"</?(?:start_of_turn|end_of_turn|start_of_image|end_of_image|image_soft_token|s|bos|eos|pad|unk|mask"
            r"|think|thinking|tool_call|tool_response|tool_calls|tool_results|tts_[a-z_]{1,40})>"),
    # Mistral and Llama 2
    "bracket": (r"\[/?(?:INST|SYSTEM_PROMPT|TOOL_CALLS|AVAILABLE_TOOLS|TOOL_RESULTS|TOOL_CONTENT|THINK|ARGS|CALL_ID"
                r"|IMG|IMG_BREAK|IMG_END|PREFIX|MIDDLE|SUFFIX)\]"),
    "sys": r"<<\s*/?SYS\s*>>",
}
CONTROL = re.compile("|".join(f"(?P<{name}>{pattern})" for name, pattern in FAMILIES.items()), re.IGNORECASE)

_LOOK_ALIKE = {"<": "‹", "[": "［"}
#: Characters a reader does not see, which could hide a tag from a plain search.
_HIDDEN = "[\\s\u00ad\u200b-\u200f\u2060-\u2064\ufeff]*"
#: An opening or closing tag of our own wrapper, however it is spaced or disguised. Without its closing
#: bracket only the tag's own word is taken, never the text after it.
_WRAPPER = re.compile("[<＜﹤]" + _HIDDEN + "(?:[/／⁄∕]" + _HIDDEN + ")?" + _HIDDEN.join("untrusted") + "(?:[^<>＜＞﹥]{0,200}[>＞﹥])?",
                      re.IGNORECASE)
WRAPPER_FAMILY = "wrapper"
WRAPPER_TEXT = "(untrusted tag removed)"


@dataclass(frozen=True)
class Finding:
    """One thing made inert: its family, the text as found, and what replaced it."""

    family: str
    text: str
    shown: str


def _control(match: Any) -> str:
    found = match.group(0)
    return _LOOK_ALIKE[found[0]] + found[1:]


def _pass(text: str, findings: list[Finding]) -> str:
    def tag(match: Any) -> str:
        findings.append(Finding(WRAPPER_FAMILY, match.group(0), WRAPPER_TEXT))
        return WRAPPER_TEXT

    def token(match: Any) -> str:
        shown = _control(match)
        findings.append(Finding(str(match.lastgroup), match.group(0), shown))
        return shown

    return CONTROL.sub(token, _WRAPPER.sub(tag, text))


def _defuse(text: str) -> tuple[str, list[Finding]]:
    """Repeat until nothing is left: removing one thing must not leave another behind."""
    findings: list[Finding] = []
    while True:
        out = _pass(text, findings)
        if out == text:
            return out, findings
        text = out


def defuse(text: str) -> str:
    """``text`` with every control token and wrapper tag made inert. Running it twice changes nothing more."""
    return _defuse(text)[0]


def find(text: str) -> list[Finding]:
    """What :func:`defuse` would make inert in ``text``."""
    return _defuse(text)[1]


def _source(source: str) -> str:
    return re.sub(r"[^\w .:,#/-]", "_", str(source))[:200]


def wrap(source: str, text: str) -> str:
    """``text`` as a block of data that nothing inside it can close."""
    return f'<untrusted source="{_source(source)}">\n{defuse(text)}\n</untrusted>'


class Originals:
    """What one run defused, so that the model's own arguments can be put back.

    Only strings and tokens this run really defused are restored; a look-alike the model or a
    person wrote is left as it is.
    """

    def __init__(self) -> None:
        self._whole: dict[str, set[str]] = {}
        self._tokens: dict[str, set[str]] = {}
        self.findings: list[Finding] = []

    def defuse(self, text: str) -> str:
        shown, findings = _defuse(text)
        if findings or shown in self._whole or any(c in shown for c in _LOOK_ALIKE.values()):
            # an untouched string that already looks defused is recorded too: it is its own original
            self._whole.setdefault(shown, set()).add(text)
        for f in findings:
            self._tokens.setdefault(f.shown, set()).add(f.text)
        self.findings += findings
        return shown

    def clean(self, value: Any) -> Any:
        """A JSON value with every string in it defused, keys too."""
        if isinstance(value, str):
            return self.defuse(value)
        if isinstance(value, list):
            return [self.clean(v) for v in value]
        if isinstance(value, dict):
            return {self.defuse(k): self.clean(v) for k, v in value.items()}
        return value

    def restore(self, value: Any) -> Any:
        """``value`` (a string, or a list or dict of them) with this run's defused text put back."""
        if isinstance(value, dict):
            return {k: self.restore(v) for k, v in value.items()}
        if isinstance(value, list):
            return [self.restore(v) for v in value]
        if not isinstance(value, str):
            return value
        whole = self._whole.get(value)
        if whole is not None:
            # two originals that look the same cannot be told apart: neither is guessed
            return next(iter(whole)) if len(whole) == 1 else value
        for shown, raw in self._tokens.items():
            if len(raw) == 1 and shown in value:
                value = value.replace(shown, next(iter(raw)))
        return value


# --------------------------------------------------------------------------- #
# Where an identifier came from (U7)
# --------------------------------------------------------------------------- #

#: A word that starts with a letter and holds a digit.
_IDENTIFIER = re.compile(r"[A-Za-z][A-Za-z_:-]*\d[\w.:-]*")
_HANDLE = re.compile(r"SET:\d+")
#: The fields in which a result carries an entry's own identifier.
_OWN_ID = frozenset({"id", "ids", "seeds", "handle"})


def identifiers(value: Any) -> set[str]:
    """The identifiers written anywhere in ``value``, in capitals. A set's handle is not one."""
    if isinstance(value, Mapping):
        return set().union(*(identifiers(v) for v in value.values()))
    if isinstance(value, (list, tuple)):
        return set().union(*(identifiers(v) for v in value))
    if not isinstance(value, str):
        return set()
    found = {t.strip(".,;:()").upper() for t in _IDENTIFIER.findall(value)}
    return {t for t in found if not _HANDLE.fullmatch(t)}


def _given(value: Any, key: str = "") -> set[str]:
    """The identifiers a result gives as an entry's own."""
    if isinstance(value, Mapping):
        return set().union(*(_given(v, str(k)) for k, v in value.items()))
    if isinstance(value, list):
        return set().union(*(_given(v, key) for v in value))
    if not isinstance(value, str):
        return set()
    if key in _OWN_ID:
        return identifiers(value)
    return identifiers(value.split(" ", 1)[0]) if key == "sample" else set()


def only_in_text(arguments: Any, question: str, results: list[Any]) -> list[str]:
    """The identifiers in a call's arguments that the run has met only inside a text of the graph."""
    used = identifiers(arguments)
    if not used:
        return []
    given = identifiers(question).union(*(_given(r) for r in results))
    seen = set().union(*(identifiers(r) for r in results))
    return sorted((used & seen) - given)


# --------------------------------------------------------------------------- #
# One tool result
# --------------------------------------------------------------------------- #


def _number(v: Any) -> bool:
    return v is None or isinstance(v, (bool, int, float))


def _matches(pattern: str) -> Callable[[Any], bool]:
    rx = re.compile(pattern)
    return lambda v: isinstance(v, str) and rx.fullmatch(v) is not None


def _code(v: Any) -> bool:
    from utils.agent.errors import CODES

    return v in CODES


#: Every fixed sentence a refusal's ``fix`` can be (a test reads them out of the code). A ``fix`` that
#: is anything else may name something from the graph, and goes in the block.
OWN_FIXES = frozenset({
    "1-4 questions, each with a header, the question and 2-4 options",
    "call it once more; if it fails again, use another tool or finish with what you have",
    "call one exit, alone, when you are done",
    "choose the most likely reading and say so, or finish with what you have",
    "cite a set that has members, or finish citing no set once a tool has said the result is empty",
    "cite the handles of the sets the answer rests on, then finish again",
    "cite the handles of the sets the answer rests on; if the tools cannot express the question, call not_expressible",
    "cite the set that holds them, or leave them out: the caller is given every member of the cited sets",
    "cite the sets the answer rests on",
    "expand from one of them, one entity at a time, until a set holds the other or both reach the same entity, and cite "
    "the sets on the way; or finish citing no set and say that no link was found",
    "list the ids of the entities that are the answer, as the tools showed them",
    "make a set first with resolve_entity or expand, then pass its handle (set:N)",
    "make a set first, then pass its handle",
    "no join is declared between these graphs: answer within one graph, or call not_expressible",
    "re-read the question; build the set it asks for, or say what is missing with not_expressible",
    "read the entity with describe, and state the value it shows",
    "say which part of the question cannot be expressed, and what would be needed",
    "send the arguments as one JSON object matching the tool's schema",
    "the other way round does not answer the question: finish citing no set and say that the graph holds nothing the way "
    "it was asked, or look for the answer by another link",
    "the two graphs share no entity here: say so, and finish citing no set",
    "this run holds no set yet: make one with a tool first",
    "use find_schema or describe on labels and relations; they need no store",
    "use identifiers that the question or a result gives as an entry's own; go on with the question",
    "use the caller's answer; choose the most likely reading of anything else and say so",
    "use the earlier result; change an argument to ask something new",
})
_OWN_FIX = re.compile(r"use set:[0-9]+, which that call returned")

#: What stands outside the block, by code, when the ``fix`` itself has to stay inside it.
GUIDE = {
    "invalid_request": "correct the call and send it again: the block says what was wrong and what is valid here",
    "not_in_card": "use a name that exists: the block lists them",
    "empty": "nothing was found: the block says why, and what exists here",
    "ambiguous_anchor": "several entries match: the block lists them under `candidates`; use their ids",
    "repeated_call": "this call was already made: use its result, or change an argument to ask something new",
    "partial": "narrow the set, then try again",
}

#: The fields our own code writes, each with a check of its value. A listed field whose value
#: fails its check is wrapped like any other. ``kind`` is not here: a label is the graph's word.
TRUSTED: dict[str, Callable[[Any], bool]] = {
    "ok": lambda v: isinstance(v, bool),
    "broke": lambda v: isinstance(v, bool),
    "complete": lambda v: isinstance(v, bool),
    "code": _code,
    "fix": lambda v: isinstance(v, str) and (v in OWN_FIXES or _OWN_FIX.fullmatch(v) is not None),
    "rule": _matches(r"[A-Z][0-9]{1,2}"),
    "handle": _matches(r"set:[0-9]+"),
    "status": lambda v: v in ("found", "candidates"),
    "total": _number,
    "sample_of": _number,
    "kept": _number,
    "of": _number,
    "no_value": _number,
    "matched": _number,
}


def render_result(content: Mapping[str, Any], source: str, originals: Originals | None = None, *,
                  trusted: Mapping[str, Callable[[Any], bool]] | None = None) -> str:
    """One tool result as the model reads it: our fields, then one block with everything else.

    ``trusted`` adds fields to :data:`TRUSTED`, each with its check. The same content gives the
    same text, byte for byte. When a refusal's ``fix`` has to stay in the block, a fixed sentence for
    its code stands outside in its place (:data:`GUIDE`).
    """
    keep = originals if originals is not None else Originals()
    checks = {**TRUSTED, **(trusted or {})}
    plain = json.loads(json.dumps(content, ensure_ascii=False, default=str))

    ours = {k: v for k, v in plain.items() if k in checks and checks[k](v)}
    theirs = {k: v for k, v in plain.items() if k not in ours}
    if "fix" in theirs and ours.get("code") in GUIDE:
        ours["fix"] = GUIDE[ours["code"]]
    out = defuse(json.dumps(ours, ensure_ascii=False, sort_keys=True))
    if theirs:
        out += "\n" + wrap(source, json.dumps(keep.clean(theirs), ensure_ascii=False, sort_keys=True))
    return out


__all__ = ["CONTROL", "FAMILIES", "GUIDE", "OWN_FIXES", "SWITCH", "TRUSTED", "WRAPPER_FAMILY", "WRAPPER_TEXT", "Finding",
           "Originals", "defuse", "find", "identifiers", "only_in_text", "render_result", "wrap", "wrap_on"]
