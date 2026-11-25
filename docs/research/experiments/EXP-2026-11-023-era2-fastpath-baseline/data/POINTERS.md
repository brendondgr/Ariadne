# POINTERS — EXP-2026-11-023

Large artifacts live outside `docs/research/`, which must stay cloneable in
seconds. **Every entry needs a hash.**

| Artifact | Path (repo-relative) | Bytes | SHA-256 | What it is |
|---|---|---|---|---|
| metrics.json | docs/evaluation/experiments/fastpath-baseline-2026-11-25/metrics.json | 21252 | sha256:a2c826620fa886e13472de1102a5907cab4dfe73f92dbf76f457560f5bdb73db | per-tier outcomes and loss labels, both configurations, plus the look-up measurements |
| components.json | docs/evaluation/experiments/fastpath-baseline-2026-11-25/components.json | 11455 | sha256:4609100365244ca6bae61b40ec2c0f694c2a55943fd083059ac5bf13a8c102ac | name index, accept rule, find_schema, resolve_entity statuses, alias census |
| labelled.jsonl | docs/evaluation/experiments/fastpath-baseline-2026-11-25/labelled.jsonl | 1276629 | sha256:6b142d2d7eae5b6da612f3a25c9c88244c663f7eb7aec69c634e640813f99e50 | one row per question and configuration: label, gold slots, what was returned |
| handread_sample.json | docs/evaluation/experiments/fastpath-baseline-2026-11-25/handread_sample.json | 22495 | sha256:d8c05005b73992e802459956cf9891b57eb9d4a66caa9b2076c37fb1ead4bae6 | the 40 questions read by hand (seed 20261125) |
| variants/reference.json | docs/evaluation/experiments/fastpath-baseline-2026-11-25/variants/reference.json | 350965 | sha256:6ba41d7b66fd3d37c0f101462ba3281ad4803e8aee978c3f8f1669cbe3d029da | reference capture of the 120 gold questions under R |
| variants/reference_check.json | docs/evaluation/experiments/fastpath-baseline-2026-11-25/variants/reference_check.json | 350965 | sha256:6ba41d7b66fd3d37c0f101462ba3281ad4803e8aee978c3f8f1669cbe3d029da | the same capture taken again; byte-identical |
| variants/scored_off.json | docs/evaluation/experiments/fastpath-baseline-2026-11-25/variants/scored_off.json | 4437492 | sha256:cf8d69d1e4f78691fd6582a4cc0c392c6456f990c4286765b6b8490aea911c0b | R on the reworded bank (699) |
| variants/scored_fast0.json | docs/evaluation/experiments/fastpath-baseline-2026-11-25/variants/scored_fast0.json | 2815956 | sha256:4d1fde82df9521503d366b2f7943e5d9ac4624d5f0618d81ed37c0c37a1d981e | F0 on the reworded bank (699) |
| variants/scored_fast0_check.json | docs/evaluation/experiments/fastpath-baseline-2026-11-25/variants/scored_fast0_check.json | 2815983 | sha256:c45579bb87c2ba6e2d99510dca977b84fa5e317024ab184fd9c554c1a00a5aac | F0 again; identical apart from timing |
| dev/scored_off.json | docs/evaluation/experiments/fastpath-baseline-2026-11-25/dev/scored_off.json | 1319587 | sha256:3eb0bb45f80d6672064b57bbfd205c8ff9bcc042e09ca9a8513c3a731339ef29 | R on dev (284) |
| dev/scored_fast0.json | docs/evaluation/experiments/fastpath-baseline-2026-11-25/dev/scored_fast0.json | 796321 | sha256:15124f8381318fdf5d3bbb706c73b4b0256fc31f1a8c0a550810066db63f5384 | F0 on dev (284) |
| card/scored_off.json | docs/evaluation/experiments/fastpath-baseline-2026-11-25/card/scored_off.json | 2258569 | sha256:4aa6b4a635cb8c0fb815097b734bc8c49d797855b2c323f881282123b1231960 | R on Step 6 tuning banks (433) |
| card/scored_fast0.json | docs/evaluation/experiments/fastpath-baseline-2026-11-25/card/scored_fast0.json | 1446645 | sha256:9f6e0231e68c5583ad841d1e5f6bc0518ab1ca16277b78c937eea93b7c465ed8 | F0 on Step 6 tuning banks (433) |
