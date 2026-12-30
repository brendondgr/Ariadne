# Changelog

The change history is [`changelog.jsonl`](changelog.jsonl): one JSON object per
line, oldest first, one entry per change, never rewritten. This page only
explains how to read and extend it.

## Two schemas

| Entries | Shape | Period |
|---|---|---|
| 1 – 451, and some later ones up to 16 September | `{"timestamp": ISO-8601, "summary": …, "why": …}` | 11 June – 16 September 2026 |
| 452 – present | `{"date": YYYY-MM-DD, "kind": …, "summary": …, "detail": …, "files": […], "tests": …}` | 20 August 2026 onward |

Both are valid, but new entries use the second: `date`, `kind` and `summary`, the rest only when useful. 32 entries write `ts` for
`date`. Common values of `kind` are `experiment`, `fix`, `feature`, `research`, `docs`, `plan`, `evaluation`, `merge`, `report`, `tooling`,
`code`, `protocol`, `decision` and `correction`; nothing checks the list. Era-2 entries name their step, as in "Era 2 (15 / 16)".

## Writing an entry

Append one line. `summary` is two to four sentences: what changed and why. Put
anything longer in `detail`. The pre-commit hook rejects a `summary` over 600
characters — history is in git, and a changelog entry that needs a page is a
plan or a results file, not a changelog entry.

```json
{"date": "2026-09-09", "kind": "docs", "summary": "What changed. Why.", "files": ["docs/x.md"], "tests": "make validate-research"}
```

Read the last twenty lines before starting work; it is the fastest way to learn
what moved recently:

```bash
tail -n 20 docs/changelog.jsonl | python3 -c 'import sys,json; [print((d := json.loads(l)).get("date") or d.get("ts", d.get("timestamp"))[:10], "-", json.loads(l)["summary"][:160]) for l in sys.stdin]'
```
