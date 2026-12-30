"""The versions of the code: "new" is the code as it is, "old" is main's behaviour, and letters ("AC") switch on only those repairs."""
import contextlib


def _spent_on_main(events, spent):
    from utils.agent.loop import _last_refused_finish

    refused = _last_refused_finish(events)
    return f"{spent} spent without an accepted exit" + (f"; the last finish was refused ({refused})" if refused else "")


@contextlib.contextmanager
def version(arm: str):
    """Only what the four repairs added is taken away. ``replay.py`` and main's own tests show that "old" is main's behaviour."""
    from unittest import mock

    from utils.agent import loop, tools

    on = {"new": "ABCD", "old": ""}.get(arm, arm)
    off = []
    if "A" not in on:
        off += [mock.patch.object(tools.Tools, "_entries_for", lambda self, text: []), mock.patch.object(tools, "NOT_THE_ENTRIES", ""),
                mock.patch.object(tools, "NO_ENTRIES_HINT", "or try other words")]
    if "B" not in on:
        off += [mock.patch.object(tools.Tools, "_in_texts", lambda self, text, label=None, skip=(): [])]
    if "C" not in on:
        off += [mock.patch.object(loop, "FINAL_CALLS", 0), mock.patch.object(loop, "_spent", _spent_on_main)]
    if "D" not in on:
        off += [mock.patch.object(loop, "part_read", lambda events, short, answer: [n.text for n in short])]
    with contextlib.ExitStack() as stack:
        for p in off:
            stack.enter_context(p)
        yield
