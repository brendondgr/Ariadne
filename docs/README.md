# Ariadne documentation

The project has two eras, split at the October 2026 pitch. Every document belongs to one of
them or to the reference set that both rely on. The full repository map:
[`structure.md`](structure.md).

| | Era 1 — what we started with | Era 2 — the agent |
|---|---|---|
| **Dates** | June 8 to October 19, 2026. **Finished.** | From 2026-10-20 (the ReliaQuest year-two award onward). **Current.** |
| **What it is** | The ReliaQuest Innovation Challenge: a federated, provenance-checked query prototype over ATT&CK and CAPEC, and the research programme that measured it for the pitch | Ariadne as an agent that other systems call, on any graph with a source card. Built and measured, steps 1 to 15 of 16; the study's main claims were missed |
| **Start here** | [`era-1-challenge/README.md`](era-1-challenge/README.md) | [`era-2-expansion/README.md`](era-2-expansion/README.md) |
| **In its folder** | An index of everything from era 1 kept in this repository | What was built and found, the known gaps, the rules of the agent loop, and how to call it |
| **Elsewhere, at paths other records cite** | [`goals.md`](goals.md), [`RESULTS.md`](RESULTS.md), [`plans/`](plans/README.md), [`evaluation/`](evaluation/README.md), experiments `EXP-2026-07-001` to `EXP-2026-09-029`, the reports to 2026-09-14 | Experiments `EXP-2026-11-001` to `EXP-2026-12-029` in [`research/`](research/INDEX.md), the new graphs in `docs/evaluation/new-graphs/`, the latency probe in [`research/reports/`](research/reports/INDEX.md) |

## Reference for both eras

These describe the system as it is built and how to run, extend and trust it. The pipeline is
era 1's; the agent beside it is era 2's.

| Document | What it covers |
|---|---|
| [`ARCHITECTURE.md`](ARCHITECTURE.md) | The pipeline stage by stage, and the agent loop, with the settings each reads |
| [`commands.md`](commands.md) | Every command on `setup.py`, `app.py`, `main.py` and the Makefile |
| [`source_cards.md`](source_cards.md) | The source-card format |
| [`agent-interfaces.md`](agent-interfaces.md) | The pipeline's four frozen seams as public contracts, and the agent's answer envelope |
| [`era-2-expansion/sub-agent-interface.md`](era-2-expansion/sub-agent-interface.md) | Calling Ariadne from another program: Python and MCP (era 2) |
| [`era-2-expansion/agent-loop.md`](era-2-expansion/agent-loop.md), [`grounding-and-routing.md`](era-2-expansion/grounding-and-routing.md), [`operator-algebra.md`](era-2-expansion/operator-algebra.md) | The rules the agent, its look-up of names and its operators are tested against (era 2) |
| [`query-safety.md`](query-safety.md) | The safety model and the adversarial audit |
| [`migration-guide.md`](migration-guide.md) | Adding a new query-language specialist |
| [`CHANGELOG.md`](CHANGELOG.md), [`changelog.jsonl`](changelog.jsonl) | How to read the change log; the log itself, both eras |
| [`skills/`](skills/global-project-rules/SKILL.md) | Canonical agent instructions |

## Kept outside this repository

Paper drafts, venue research, publication and research plans, research prompts, novelty
audits, proposals and the pitch decks are kept privately. [`../AGENTS.md`](../AGENTS.md)
says where.

## The research record

[`research/`](research/README.md) is the single record for both eras: experiments, claims,
decisions, open questions and reports. Quote any figure from
[`research/CURRENT.md`](research/CURRENT.md) and nowhere else. Its README says which parts
belong to which era.
