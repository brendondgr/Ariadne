# External artifacts — EXP-2026-12-028

Not in git, on the maintainer's machine. They hold sealed questions, answers and replies. `logs/step15/` is in the repository's working folder, the readers' files are in `~/.local/share/ariadne-study/arms/`.

| Artifact | What | Size | Hash |
|---|---|---|---|
| `logs/step15/main/` | the main run: 7,636 rows (2,206 lost and repeated), logs, prompts, scores, report | 644 MB | `sha256:51bc834190ed9f742552f424b797eb21885df8f021740562121cda2b16f69d29` |
| `logs/step15/cross/` | the two-database test: rows, logs, prompts, scores, report | 42 MB | `sha256:6c32e95117cfccf788a2050175aabb310e1818b8a29096e3811daad64b220512` |
| `logs/step15/shortname-off/` | the nine runs without the shortened-name rule | 1 MB | `sha256:090e1be02aa325c8b46c716aa5a86dafd8b2274ffa41aeea7a732c4235ae2f6c` |
| `~/.local/share/ariadne-study/arms/main-*` | main run: what the blind readers got, their verdicts and keys, the audit, the printed scores | 24 MB | `sha256:adbdd86c380cab3df6679e36308151eeb7d3b7bf09a6f275dfb423549d0afad4` |
| `~/.local/share/ariadne-study/arms/cross-*` | the same for the two-database test | 0.4 MB | `sha256:e7e7be51d1c905d0b277cc4e07784693fd720ab360e08b0728a93b32a533c1ac` |
| `~/.local/share/ariadne-study/arms/shortname-*` | the same for the nine runs without the shortened-name rule | 28 KB | `sha256:d4df7d41cd122ddb0c203124ced304c7bbf06cb42f2ad7f99edf6de60cf557d4` |

Hashes: `utils.research_record.hashing.sha256_tree`; for the last three rows with the pattern `main-*`, `cross-*` or `shortname-*`.
