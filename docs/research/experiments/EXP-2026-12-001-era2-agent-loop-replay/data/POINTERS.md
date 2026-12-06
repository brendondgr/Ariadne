# POINTERS — EXP-2026-12-001

Large artifacts live outside `docs/research/`. **Every entry needs a hash.**

| Artifact | Path (repo-relative) | Bytes | SHA-256 | What it is |
|---|---|---|---|---|
| replay/replay_resolve_ladder.json | docs/evaluation/experiments/agent-loop-2026-12-06/replay/replay_resolve_ladder.json | 410891 | sha256:30136ec3ce7c896fbd1eda25d525d920254587cea2c5d1f74e88ea4fbe5547eb | replay, anchor by resolve_entity, ladder look-up |
| replay/replay_id_ladder.json | docs/evaluation/experiments/agent-loop-2026-12-06/replay/replay_id_ladder.json | 365461 | sha256:43fc924f85edd1dae639b0f3819f7cbbc08da90bdbbb49ef75ab85ef858e6154 | replay, anchor id handed over |
| replay/replay_resolve_today.json | docs/evaluation/experiments/agent-loop-2026-12-06/replay/replay_resolve_today.json | 284775 | sha256:1658fae95b0c51eaaf7d82e6a21b4442340f108b0acf38b7d32edcfff5d2662b | replay, today's look-up |
| replay/replay_resolve_ladder.scored.json | docs/evaluation/experiments/agent-loop-2026-12-06/replay/replay_resolve_ladder.scored.json | 136556 | sha256:a208bcd8079d22b9c821a4eaafd0b3c51ebc64662cbefd874a5f993a8d624f22 | per-question scores, first arm |
| replay/replay_summary.json | docs/evaluation/experiments/agent-loop-2026-12-06/replay/replay_summary.json | 2860 | sha256:fbfd90a4f7edfb1b482d0c7c9c62eec64ae12c9b6a638c6bff20bc6265955b46 | the three arms' summaries |
| replay_check/replay_resolve_ladder.json | docs/evaluation/experiments/agent-loop-2026-12-06/replay_check/replay_resolve_ladder.json | 410891 | sha256:30136ec3ce7c896fbd1eda25d525d920254587cea2c5d1f74e88ea4fbe5547eb | the first arm again; byte-identical |
| replay_check/replay_id_ladder.json | docs/evaluation/experiments/agent-loop-2026-12-06/replay_check/replay_id_ladder.json | 365461 | sha256:43fc924f85edd1dae639b0f3819f7cbbc08da90bdbbb49ef75ab85ef858e6154 | the second arm again; byte-identical |
| replay_check/replay_resolve_today.json | docs/evaluation/experiments/agent-loop-2026-12-06/replay_check/replay_resolve_today.json | 284775 | sha256:1658fae95b0c51eaaf7d82e6a21b4442340f108b0acf38b7d32edcfff5d2662b | the third arm again; byte-identical |
| metrics.json | docs/evaluation/experiments/agent-loop-2026-12-06/metrics.json | 15167 | sha256:50508a3c8acbc4335f86edfed2332305d87d1b330f699ef01f4111775c8ecc31 | baseline outcomes and loss labels, R and F0 |
| labelled.jsonl | docs/evaluation/experiments/agent-loop-2026-12-06/labelled.jsonl | 1276629 | sha256:6b142d2d7eae5b6da612f3a25c9c88244c663f7eb7aec69c634e640813f99e50 | baseline rows; same hash as EXP-2026-11-023 |
| variants/reference.json | docs/evaluation/experiments/agent-loop-2026-12-06/variants/reference.json | 350965 | sha256:6ba41d7b66fd3d37c0f101462ba3281ad4803e8aee978c3f8f1669cbe3d029da | reference capture; same hash as EXP-2026-11-023 |
| variants/scored_off.json | docs/evaluation/experiments/agent-loop-2026-12-06/variants/scored_off.json | 4437489 | sha256:3d08ec0666ef7bec7307b766191de23ba0b746e48b7b61a0439619b4acf3e5a0 | R on the reworded bank |
| variants/scored_fast0.json | docs/evaluation/experiments/agent-loop-2026-12-06/variants/scored_fast0.json | 2815965 | sha256:509b1e92f60c40d8c699b6094feb5676efd4058f7a504801ce224649242af3d2 | F0 on the reworded bank |
| dev/scored_off.json | docs/evaluation/experiments/agent-loop-2026-12-06/dev/scored_off.json | 1319582 | sha256:3ed03fb08f32751f168ef407f753426879adc5e0e4a33a1bde494d58123df25e | R on dev |
| dev/scored_fast0.json | docs/evaluation/experiments/agent-loop-2026-12-06/dev/scored_fast0.json | 796311 | sha256:0602280f5c7f5e7d6e6babfdd2dc413f4ebe69b80526908cc80f200c12539c72 | F0 on dev |
| card/scored_off.json | docs/evaluation/experiments/agent-loop-2026-12-06/card/scored_off.json | 2258568 | sha256:80949aedfeef7faf9d719bc94fe5ba290655757d2f3571ae64c9fe615f410b1d | R on the Step 6 tuning banks |
| card/scored_fast0.json | docs/evaluation/experiments/agent-loop-2026-12-06/card/scored_fast0.json | 1446650 | sha256:d00851ef998efb593a5596693372b47f9dfff06225f2ebba372038d4a5c9edda | F0 on the Step 6 tuning banks |
| model_connections.log | docs/evaluation/experiments/agent-loop-2026-12-06/model_connections.log | 0 | sha256:e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855 | connections at the model listener; empty |
| tree.txt | docs/evaluation/experiments/agent-loop-2026-12-06/tree.txt | 270 | sha256:a6a666471b796cff06c8a9ce81a6b0a16a04519d18635f7b79a8ab55b88ba607 | commit and uncommitted files at run time |
