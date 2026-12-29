# Study questions, ATT&CK (150) — SEALED

**This set is sealed until the main run of Era 2 Step 15. Nobody who builds or tunes a way of answering may read it:** not
the agent, not the model-writes-Cypher and model-writes-Gremlin arms, not their prompts, and not the scoring code beyond
the format below. That covers `bank.json` and the shapes in `scripts/era2_step15_questions.py`. The only reader before the
run is the agent that checks the wordings. Report counts, never a question or an answer.

- The facts were drawn at random (seed in `meta`) within eight groups. The wordings were written by hand.
- The known answers were computed in plain Python from `data/graphs/attack/canonical/`, the files the graph is loaded from.
  No agent, query builder or database was used. The entries and links were also compared with the raw source.
- `uv run python scripts/era2_step15_questions.py check` repeats every check and prints counts only.
- The answers count recorded links only. Where a description names a further entry that isn't linked, the wording asks for
  what is listed or attributed. An independent agent checked every wording; three questions were replaced and others reworded.

Format of a question: `id`, `dataset`, `group`, `question`, `means` (what the answer set is, in one sentence),
`named_entries`, `named_by` (id or name), `earlier_use` (whether an earlier set named one of the entries),
`expected_exit` (`answer`, `nothing_found`, `not_in_graph`), `answer_type` (`ids`, `number`, `value`), `answer`,
`answer_entries` (public id, graph id, label, name) and `fact` (what the script recomputes the answer from).
Entries without a public id are given by their graph id. A question about something outside the graph has the answer `null`.
