# Command Reference

Every command Ariadne exposes, verified against `setup.py`, `app.py`, and
`main.py`'s argument parser. For what the artifacts contain and where they land,
see [`structure.md`](structure.md).

All settings come from a single git-ignored `.env` (`cp .env.example .env`);
every value defaults to current behavior.

## Setup

| Command | What it does |
|---|---|
| `python3 setup.py` | Interactive five-step wizard: prerequisites → `.env` → inference endpoint → data pipeline → web deps, then launches the workbench |
| `python3 setup.py --yes` | Same, non-interactive, accepting every default |
| `python3 setup.py --no-launch` | Set everything up, print the commands, don't launch |
| `python3 setup.py --fresh` | Re-run steps already marked done |
| `python3 setup.py --skip-sync\|--skip-env\|--skip-inference\|--skip-data\|--skip-web` | Skip an individual step |
| `python3 setup.py --no-browser` | Launch without opening a browser tab |
| `python3 setup.py --prod` | Launch the workbench in production mode (`app.py --prod`) |

Manual equivalent:

```bash
uv sync
cp .env.example .env
cd web && npm install
```

## Data pipeline

| Command | What it does |
|---|---|
| `uv run main.py --download` | Download MITRE ATT&CK Enterprise STIX and CAPEC XML |
| `uv run main.py --download --force` | Re-download even if the files are present |
| `uv run main.py --pin` | Record sha256 checksums of the raw files already on disk (no re-download) |
| `uv run main.py --build attack\|capec\|all` | Build canonical artifacts + backend exports; no database writes |
| `uv run main.py --build all --dry-run` | Preview the build without writing files |

## Graph databases

| Command | What it does |
|---|---|
| `uv run main.py --docker start` | Start the pinned local Neo4j + Gremlin stack |
| `uv run main.py --docker stop\|status` | Stop the stack / show what is running |
| `uv run main.py --docker start --neo4j-version X --gremlin-version Y` | Override the pinned image versions |
| `uv run main.py --graph health` | Ping both backends; no `--dataset` needed |
| `uv run main.py --dataset attack --graph neo4j\|gremlin\|all` | Load ATT&CK into a backend |
| `uv run main.py --dataset capec --graph gremlin` | Load CAPEC into Gremlin (its primary runtime backend) |
| `uv run main.py --dataset attack --graph verify` | Validate already-loaded data |
| `uv run main.py --dataset attack --graph fixture-qa` | Reconcile raw == manifest == live, plus referential integrity |
| `uv run main.py --graph-stop neo4j\|gremlin\|all` | Stop a backend container without removing it |
| `docker compose -f docker/docker-compose.yml --profile external up -d neo4j-external` | Start the store for an imported graph (bolt 5461) |
| `NEO4J_URI=bolt://localhost:5461 uv run main.py --dataset <dataset> --graph neo4j` | Load any dataset that has a source card under `data/source_cards/` — e.g. a Synapse `export-ariadne` directory copied into `data/` (see `docs/source_cards.md`) |
| `uv run main.py --neo4j-login` | Write Neo4j credentials into `.env` (`--neo4j-uri/-user/-password` skip the prompts) |

## Everything at once

```bash
uv run main.py --yolo-all
```

Download → build → credential check → Docker → load ATT&CK into Neo4j and CAPEC
into Gremlin → verify. Steps already done are skipped; failures are classified as
stale-state (backup + rebuild), transient (retry with backoff), or needs-human
(surfaced in the summary table rather than crashed on).

## Other graphs

There are two ways. A graph that already has Ariadne's canonical files and a source card is
copied into `data/` and can then be asked: see
[Importing an external canonical graph](source_cards.md#importing-an-external-canonical-graph).

`scripts/new_graph.py` takes a graph in another format and does everything itself: it makes the canonical files and the card,
loads Neo4j and Gremlin, compares both stores with the files, makes test questions and asks them. The only thing to write is a
registration, `docs/evaluation/new-graphs/<graph>.yaml`: name, group, source format and location, the two store addresses, licence, and whether it may be
published. The files there are examples. Formats: `simplekg`, `neo4j-dump`, `canonical` and `canonical-objects`.

| Command | What it does |
|---|---|
| `uv run python scripts/new_graph.py up <graph>` / `down <graph>` | Start / stop the graph's own Neo4j and Gremlin |
| `uv run python scripts/new_graph.py run <graph>` | Every step: `register`, `card`, `lint`, `load`, `catalog`, `questions`, `scripted`, `loop`, `verdict`. A failed check of the data stops it |
| `uv run python scripts/new_graph.py run <graph> --to catalog` | Only the steps that need no model |
| `uv run python scripts/new_graph.py report` | One line per registered graph |
| `uv run python scripts/new_graph.py repeat\|sheet\|agree <graph>` | Ask again what a busy machine cut off / 20 answers for a person to check / how often the person and the computer agree |

- `questions` and `loop` ask the model `qwen40-35b` of the registry. `ARIADNE_MODEL_SLOTS` must be set to the number of requests that may run at once.
- Uncommitted code is refused; `--draft` allows it for a try.
- Everything goes to `data-new-graphs/`, which is not in git. `--ask`, the workbench and the MCP server read `data/`, so a graph tested this
  way is not offered there by itself.

## Asking questions

| Command | What it does |
|---|---|
| `uv run main.py --plan "…"` | Probe the live sources and emit the routing plan only |
| `uv run main.py --plan "…" --plan-llm` | Same, using the opt-in LLM drafter instead of the deterministic one |
| `uv run main.py --query "…"` | Plan, then run the specialists over the live graphs and print normalized evidence |
| `uv run main.py --query "…" --query-llm` | Same, with the LLM drafter for the planning stage |
| `uv run main.py --ask "…" --source attack` | Put the question to the agent loop on one graph, with a model (16 model calls and 600 seconds at most). `--source` may be left out when only one graph has a card |
| `uv run main.py --answer <run_id> <choice>` | Answer a run that is waiting: a number, `a` for all, or a name or identifier. Without a choice, show its question again |
| `uv run main.py --switch <run_id> <id>` | Show the answer for another entry of the same name, as a new run. No model is called |
| `uv run main.py --readings` | Every shared name the runs met, and how each was read, with the reasons |

`--ask` shows its choice when a name in the question belongs to several entries. When the question does not say
which is meant, it shows each entry's list under the entry's name, up to four lists; above that it asks. This is on by
default; `ARIADNE_AGENT_CLARIFY=off` gives the answer as the model cited it. When the input is not a terminal (a pipe, a scheduled job) it never
waits. Runs are kept in `data/agent_runs.sqlite3` (`ARIADNE_AGENT_RUNS` names another file).

`--ask` uses the default model of `utils/llm/models.yaml`, not `ARIADNE_LLM_*`, and refuses a server that answers with
another model. To use your own, add an entry there. How the agent works: [`ARCHITECTURE.md`](ARCHITECTURE.md) §9.

`--plan` and `--query` call no model for planning or prose unless you pass `--plan-llm` / `--query-llm` or set `ARIADNE_LLM_ENABLED`. One
exception: `.env.example` sets `ARIADNE_REWRITE_MODEL=1`, so a question that writes no identifier may be sent to the model to fill what the rules
left open. Set it to `0` for a path without any model. The specialists compile card-validated templates
and schema-derived primitives; the only way a model writes a query is the
`SPECIALIST_LLM_QUERY_BUILDER` baseline switch, off by default (see
[`ARCHITECTURE.md`](ARCHITECTURE.md) §5).

## Workbench

| Command | What it does |
|---|---|
| `uv run app.py` | Preflight → FastAPI on `:16501` + Next.js on `:16500` → status board → startup smoke query |
| `uv run app.py --prod` | Production build instead of dev with hot reload |
| `uv run app.py --smoke full` / `--no-smoke` | Run a whole federated query at startup / skip the smoke query |
| `uv run app.py --port N --api-port N --host 0.0.0.0` | Override ports and bind address |
| `uv run app.py --verbose` / `--open` | Show raw child logs / open a browser when ready |
| `uv run app.py --install` / `--skip-install` | Force `npm install` even if `web/node_modules` exists / never run it |
| Composer → **Agent** | Off by default. On, the agent loop answers the turn on the graph you pick, and shows each entry's list when a name belongs to several entries, or asks when there are more than four (`ARIADNE_AGENT_CLARIFY=off` turns this off). A question waits in the thread through a reload or a restart |
| `cd web && npm run dev` | The web app alone (expects the API on `:16501`) |

## Evaluation

| Command | What it does |
|---|---|
| `uv run main.py --component-eval` | Planner ×4 and specialist ×4 scorers → `docs/evaluation/component-evaluation.{md,json}` |
| `uv run main.py --e2e-eval` | The four end-to-end metrics over the 120-question catalogue → `docs/evaluation/e2e-evaluation.{md,json}` |
| `uv run main.py --e2e-eval --judge` | Same, with the opt-in LLM judge instead of the deterministic proxy |
| `uv run main.py --e2e-eval --no-live` | Skip the scorers that need a live stack |
| `uv run main.py --e2e-generate --e2e-workers 4` | Generate and save answers only; judging is a separate step |
| `uv run main.py --golden-eval --agentic --llm` | The decoupled run → judge → report harness, 16-way concurrent |
| `uv run main.py --golden-eval --stage run --set attack --limit 3` | One stage at a time; artifacts persist between stages |
| `uv run main.py --golden-eval --stage judge --llm --concurrency 16` | Re-grade persisted answers without re-running the pipeline |

The controlled arm experiment behind the standing evaluation record:

```bash
uv run python -m utils.evaluation.experiment_untruncated \
  --arm deterministic --root docs/evaluation/experiments/<name> --workers 4
uv run python -m utils.evaluation.failure_terminus --root <root> --arms <arm>
uv run python -m utils.evaluation.summarize_untruncated --root <root>
```

See [`evaluation/README.md`](evaluation/README.md) for which report is current.

## MCP server

| Command | What it does |
|---|---|
| `uv sync --extra mcp` | Install the optional package the server needs |
| `uv run python -m utils.mcp_server` | Ariadne as an MCP server over standard input and output ([how to use it](era-2-expansion/sub-agent-interface.md)) |
| `uv run python -m utils.mcp_server --http` | The same at `http://127.0.0.1:16502/mcp`, reachable from this computer only; `--port N` for another port |
| `… --graph attack` / `… --model NAME` | Open only this graph (may be repeated) / use this entry of `utils/llm/models.yaml` |

## Research record (Makefile)

The Makefile exists for the research record only; application commands stay on
`main.py` / `app.py`.

| Command | What it does |
|---|---|
| `make new-experiment SLUG=<slug>` | Scaffold an experiment folder with the next ID and the current commit |
| `make validate-research` | Validate every experiment: schema, linkage, figures, pointers |
| `make index` | Regenerate `docs/research/INDEX.md` and `CURRENT.md` from the manifests |
| `make figures` | Regenerate every promoted figure and table |
| `make test-research` | The research-record test suite |
| `make verify-paper-numbers` | Review list: every number in the paper, traced / untraced / stale |
| `make check-docs` | Gate: no prose document quotes a withdrawn or superseded figure |
| `make check-record` | The full gate: validator, index freshness, stale-quote scan, docs contracts |
| `make killtests-start\|killtests-status\|killtests-stop\|killtests-test` | The November kill tests: run them in the background, ask how they stand, stop them, test their code ([`utils/killtests/README.md`](../utils/killtests/README.md)) |

## Tests and builds

```bash
uv run python -m pytest utils/kg_builder/tests/
uv run python -m pytest utils/graph_loader/tests/
uv run python -m pytest utils/specialists/tests/
uv run python -m pytest utils/agent/tests/       # the agent loop
uv run python -m pytest utils/mcp_server/tests/  # needs: uv sync --extra mcp
uv run python -m pytest api/tests/          # FastAPI contract tests
cd web && npm test                          # Vitest adapter/fixture contracts
cd web && npm run build                     # required after any webfront change
cd web && npm run lint
```

Live suites are marked `live`/`integration` and skip themselves when the Docker
stack is unreachable.
