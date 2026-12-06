# POINTERS — EXP-2026-11-024

Large artifacts live outside `docs/research/`, which must stay cloneable in
seconds. This file is the only link between this experiment and its raw run
output. **Every entry needs a hash** — the validator rejects a pointer without
one, because a path alone does not tell you whether the file still holds what
it held when the number was computed.

| Artifact | Path (repo-relative) | Bytes | SHA-256 | What it is |
|---|---|---|---|---|
| decider_d3_measured.json | docs/evaluation/experiments/fastpath-measured-2026-11-26/decider_d3_measured.json | 20830 | sha256:4d1972a61912e91fe746ae12d281ccedc57ad4ff00df13c65a64b64de971aab1 | Part 1 or Part 2 summary written by scripts/era2_step10.py |
| metrics_part1.json | docs/evaluation/experiments/fastpath-measured-2026-11-26/metrics_part1.json | 23795 | sha256:1a459b39e80dd30d140d28c25f1bcc5d3527c9bf6c7beacc0db87f6e3ba522be | Part 1 or Part 2 summary written by scripts/era2_step10.py |
| pair_fast0_vs_fast_all.json | docs/evaluation/experiments/fastpath-measured-2026-11-26/pair_fast0_vs_fast_all.json | 376457 | sha256:c5ce4d5d6fdbe9b00769b4088b31f72382eae8f5cb6d37a84eaff0dbc4c2a13c | Part 1 or Part 2 summary written by scripts/era2_step10.py |
| pair_fast0_vs_fast_strict.json | docs/evaluation/experiments/fastpath-measured-2026-11-26/pair_fast0_vs_fast_strict.json | 442520 | sha256:a530496758464c8d63333d5c4258e1ec7c0ff6536f07a3ba9edf5f577055bbc0 | Part 1 or Part 2 summary written by scripts/era2_step10.py |
| preview_measured.json | docs/evaluation/experiments/fastpath-measured-2026-11-26/preview_measured.json | 6538 | sha256:e4c4ab5d0542348b0ec2d65cbfa34e8d3b4d4d98aafda42d917823f52aef87b5 | Part 1 or Part 2 summary written by scripts/era2_step10.py |
| measured/scored_T-full_offA.json | docs/evaluation/experiments/fastpath-measured-2026-11-26/measured/scored_T-full_offA.json | 2197500 | sha256:4ff45762096c183a42bd95f63d3f25a7b276e150f288642050f1a2a2a05c59e8 | Part 3: T-full, run offA (today's look-up), measured half (390) |
| measured/scored_T-full_offB.json | docs/evaluation/experiments/fastpath-measured-2026-11-26/measured/scored_T-full_offB.json | 2163870 | sha256:f258186dd94ef86cca5702e41da67cd12a14d3b32f4d0a352afcfd5a7823646c | Part 3: T-full, run offB (today's look-up), measured half (390) |
| measured/scored_T-full_on.json | docs/evaluation/experiments/fastpath-measured-2026-11-26/measured/scored_T-full_on.json | 2190489 | sha256:39fd68d123fec1147afd7822a5280e70f383f333ef6debfe4e19706a03c2de9c | Part 3: T-full, run on (ladder look-up), measured half (390) |
| measured/scored_T-lazy-G_offA.json | docs/evaluation/experiments/fastpath-measured-2026-11-26/measured/scored_T-lazy-G_offA.json | 2054012 | sha256:533881100deef2cc3ac5829bed89855fe22620030fc6179ef4932a86096713ec | Part 3: T-lazy-G, run offA (today's look-up), measured half (390) |
| measured/scored_T-lazy-G_offB.json | docs/evaluation/experiments/fastpath-measured-2026-11-26/measured/scored_T-lazy-G_offB.json | 2002419 | sha256:acbcb201626586996478d25fb5301d68d0a823536f5adeac1485b1b9c89272af | Part 3: T-lazy-G, run offB (today's look-up), measured half (390) |
| measured/scored_T-lazy-G_on.json | docs/evaluation/experiments/fastpath-measured-2026-11-26/measured/scored_T-lazy-G_on.json | 1960256 | sha256:887768dc4a2c19a15bb0e0a726e8be09bf7b691baa8137025b4de410a8edffd4 | Part 3: T-lazy-G, run on (ladder look-up), measured half (390) |
| measured/scored_T-lazy_offA.json | docs/evaluation/experiments/fastpath-measured-2026-11-26/measured/scored_T-lazy_offA.json | 2254005 | sha256:1e8a99b8deece23b4b2c0c34c0432909feb3c744884f0c414fbdb492f83a90f4 | Part 3: T-lazy, run offA (today's look-up), measured half (390) |
| measured/scored_T-lazy_offB.json | docs/evaluation/experiments/fastpath-measured-2026-11-26/measured/scored_T-lazy_offB.json | 2238399 | sha256:4e4d45463251a6bd23544884225dde2a39df128bd90a63b7cec48c91b5534fe7 | Part 3: T-lazy, run offB (today's look-up), measured half (390) |
| measured/scored_T-lazy_on.json | docs/evaluation/experiments/fastpath-measured-2026-11-26/measured/scored_T-lazy_on.json | 2262098 | sha256:f51d7fbeca2e4ed8fea2bd64c78ac31f9960989fbd427e3eb8a72369a91a0f10 | Part 3: T-lazy, run on (ladder look-up), measured half (390) |
| measured/scored_fast0.json | docs/evaluation/experiments/fastpath-measured-2026-11-26/measured/scored_fast0.json | 1287269 | sha256:6c7e053deb1e132506ce3d4d8b2e6b228347e0d7ae5c58a5a595242b25fda536 | F0 (today's fast path), no model on the measured half (390) |
| measured/scored_fast_all.json | docs/evaluation/experiments/fastpath-measured-2026-11-26/measured/scored_fast_all.json | 1674556 | sha256:146a3cfc234c485ad6ad4bbe60e3ed56ad490f44dcb0a6cf7fc4b4082c519278 | Default routed fast path, no model on the measured half (390) |
| measured/scored_fast_all_check.json | docs/evaluation/experiments/fastpath-measured-2026-11-26/measured/scored_fast_all_check.json | 1674561 | sha256:98cc993ff0c3749764eeb43aa4cd7f9fa4ae24fe16ed55198f1cd990a645ecd5 | Default again; the repeat on the measured half (390) |
| measured/scored_fast_strict.json | docs/evaluation/experiments/fastpath-measured-2026-11-26/measured/scored_fast_strict.json | 1663699 | sha256:0f34d8055d568c78af736170270116034430528e6f879ff1aa0286c2ee319db8 | Strict routed fast path, no model on the measured half (390) |
| decider_pplx_measured.json | docs/evaluation/experiments/fastpath-measured-2026-11-26/decider_pplx_measured.json | 20819 | sha256:d5aa9c2d829dc7845a8454f82115704e97650d9df8c98847b776e62c3b259602 | Part 2 with pplx-decider, run 2026-12-06 |

If this experiment reads no raw output outside `docs/research/`, delete the
table and write one line: `No external artifacts: <why>` — the validator
rejects an empty table on a completed experiment.

Regenerate hashes with:

```bash
uv run python -m utils.research_record.hashing <path>
```
