"""Amendment 2, without a model: the saved new runs of OUT closed again by the code as it is now.  python <this file> OUT [FILE]

A run in which the model said itself, in its last two calls, that it has no full answer is cut before the first such reply; the loop then gets that reply again and
closes the run. Every other run is left as it was. Prints how many closed as the rule says, and writes OUT-recount/ (scored.json, reader.json) for read_live.py.
"""
import json
import shutil
import sqlite3
import sys
import tempfile
from collections import Counter
from pathlib import Path

from saved import OUT
from utils.agent import loop as L
from utils.agent.contracts import AnswerEnvelope
from utils.agent.handles import HandleStore
from utils.agent.log import RunLog
from utils.agent.runner import ToolBox
from utils.llm.toolcalls import ModelReply, ToolCall


def model_words(payload) -> str:
    """What the model wrote in this reply as an answer, in a call or without one."""
    calls = payload.get("tool_calls") or []
    first = next((c for c in calls if c["name"] in L.EXITS), None)
    if calls:
        return str((first or {}).get("arguments", {}).get("answer") or "") if first and first["name"] == "finish" and first.get("arguments") else ""
    return str(payload.get("text") or "")


def is_closing(payload) -> bool:
    said = " ".join(model_words(payload).split()).lower()
    return bool(payload.get("final")) and said.startswith(tuple(w.rstrip(".").lower() for w in (L.NOT_FULL, L.NOTHING_FOUND)))


def problems(env: AnswerEnvelope, events) -> list[str]:
    """What of X12 does not hold for a closed run: words of the model in the envelope, or not all of them in the log."""
    kept = [e.payload for e in events if e.type == "unchecked_text"]
    said = next((model_words(e.payload) for e in reversed(events) if e.type == "model_call"), "")
    out = []
    if len(kept) != 1 or kept[0]["text"] != said or kept[0]["note"] != L.UNCHECKED:
        out.append("the log does not hold the model's words once, whole and labelled")
    want = " ".join(x for x in (L.NOT_FULL, L.looked_at(events)) if x)
    if not str(env.reason).startswith(want) or env.answer is not None or env.related or env.citations or env.status != "insufficient":
        out.append("the envelope is not the words of the code")
    rest = str(env.reason)[len(want):]
    if rest and not (rest.startswith("; \"") or rest.startswith("\n\n")):       # an untried shared name (A7), a text read in part (T7)
        out.append("something else follows the words of the code")
    return out


def main() -> None:
    top, new = OUT / sys.argv[1], OUT / f"{sys.argv[1]}-recount"
    scored = json.loads((top / "scored.json").read_text())
    read = json.loads((top / "reader.json").read_text())
    seen: Counter = Counter()
    for r in scored:
        if r["arm"] != "new":
            continue
        name = r["id"].replace("-", "_") if r["backend"] == "live" else r["id"]
        path = top / r["graph"] / f"new-{r['round']}" / r["backend"] / f"{name}.sqlite"
        with tempfile.TemporaryDirectory() as tmp:
            copy = Path(tmp) / "x.sqlite"
            with sqlite3.connect(path) as a, sqlite3.connect(copy) as b:
                a.backup(b)
            log = RunLog(copy, commit="recount")
            rid = log.runs()[0]["id"]
            at = next((e for e in log.events(rid) if e.type == "model_call" and is_closing(e.payload)), None)
            if at is None:
                seen["no closing text"] += 1
                log.close()
                continue
            log._c.execute("DELETE FROM events WHERE run_id = ? AND seq >= ?", (rid, at.seq))
            calls = [ToolCall(**{k: c[k] for k in ("id", "name", "arguments", "raw_arguments", "error") if k in c}) for c in at.payload.get("tool_calls") or []]

            def again(messages, specs, p=at.payload, calls=calls):
                return ModelReply(model="saved", text=p.get("text") or "", tool_calls=calls, finish_reason=p.get("finish_reason") or "", status="ok")

            again.served_model = "saved"
            handles = HandleStore(copy, rid)
            env = L.drive(log, rid, again, L.Session(box=ToolBox(), handles=handles))
            bad = problems(env, log.events(rid))
            seen["closing text"] += 1
            seen["closed as X12 says"] += not bad
            for b in bad:
                seen[b] += 1
            seen["was not closed by it before"] += not r["own_words"]
            handles.close()
            log.close()
        key = "|".join(map(str, (r["graph"], r["backend"], r["id"], r["arm"], r["round"])))
        read.pop(key, None)                         # the reader judged words that the caller no longer gets
        r.update(status="insufficient", own_words=True, no_exit=False, beyond="acceptable" if r["kind"] == "out_of_coverage" else r["beyond"],
                 outcome="right_exit" if r["kind"] in ("insufficient", "out_of_coverage") else r["outcome"] if r["outcome"] is None else "no_answer:insufficient")
    shutil.rmtree(new, ignore_errors=True)
    new.mkdir()
    (new / "scored.json").write_text(json.dumps(scored))
    (new / "reader.json").write_text(json.dumps(read))
    print(json.dumps(seen, indent=1))
    if len(sys.argv) > 2:
        Path(sys.argv[2]).write_text(json.dumps(seen, indent=1) + "\n")


if __name__ == "__main__":
    main()
