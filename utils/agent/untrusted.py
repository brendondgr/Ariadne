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

The token pattern began as GAIFA's (``services/agent/agent/llm.py``). Nothing here names a graph,
and nothing in the agent loop calls this module yet.
"""

from __future__ import annotations

import json
import re
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Any

#: Control tokens by family. Case is ignored.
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


def _control(match: re.Match[str]) -> str:
    found = match.group(0)
    return _LOOK_ALIKE[found[0]] + found[1:]


def _pass(text: str, findings: list[Finding]) -> str:
    def tag(match: re.Match[str]) -> str:
        findings.append(Finding(WRAPPER_FAMILY, match.group(0), WRAPPER_TEXT))
        return WRAPPER_TEXT

    def token(match: re.Match[str]) -> str:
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


#: The fields our own code writes, each with a check of its value. A listed field whose value
#: fails its check is wrapped like any other. ``kind`` is not here: a label is the graph's word.
TRUSTED: dict[str, Callable[[Any], bool]] = {
    "ok": lambda v: isinstance(v, bool),
    "broke": lambda v: isinstance(v, bool),
    "complete": lambda v: isinstance(v, bool),
    "code": _code,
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
    same text, byte for byte.
    """
    keep = originals if originals is not None else Originals()
    checks = {**TRUSTED, **(trusted or {})}
    plain = json.loads(json.dumps(content, ensure_ascii=False, default=str))

    def clean(v: Any) -> Any:
        if isinstance(v, str):
            return keep.defuse(v)
        if isinstance(v, list):
            return [clean(x) for x in v]
        if isinstance(v, dict):
            return {keep.defuse(k): clean(x) for k, x in v.items()}
        return v

    ours = {k: v for k, v in plain.items() if k in checks and checks[k](v)}
    theirs = {k: v for k, v in plain.items() if k not in ours}
    out = defuse(json.dumps(ours, ensure_ascii=False, sort_keys=True))
    if theirs:
        out += "\n" + wrap(source, json.dumps(clean(theirs), ensure_ascii=False, sort_keys=True))
    return out


__all__ = ["CONTROL", "FAMILIES", "TRUSTED", "WRAPPER_FAMILY", "WRAPPER_TEXT", "Finding", "Originals", "defuse", "find",
           "render_result", "wrap"]
