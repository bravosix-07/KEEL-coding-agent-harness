# Keel

**A custom, from-scratch coding agent harness.** Minimal libraries, maximum modularity, runs on your own machine with an API key.

**Keel** turns any compatible model into a **supervised coding agent**. Give it a task inside a repository and it runs a bounded **model → tool → observation → verification** loop. You stay in control: it **asks before risky actions**, you can **stop or redirect it mid-task**, and every step is **logged and shown on a local dashboard**. Connect any **MCP server** (Git, databases, internal tools) by editing one JSON file.

> **Built from scratch.** The agent loop, context engine, permission gateway, sandbox wrapper, MCP client, dashboard and benchmark scorer all live in this repository (about 3,500 lines of Python). Only **four small dependencies**: `openai`, `rich`, `prompt-toolkit`, `pyyaml`. No agent framework, no LangChain. That is what makes Keel easy to read, modify and extend.

> **Model used for testing and demos:** all tests, benchmarks and both demo videos used **deepseek-flash-v4** as the base LLM. Keel works with any OpenAI-compatible endpoint, but results vary by model.

## Demo

![Keel dashboard](media/keel-dashboard.png)

*The Keel dashboard: task summary, verification, tool flow and metrics.*

![Keel context engineering metrics](media/keel-metrices.png)

*Context engineering metrics: composition and prefix stability for every LLM call.*

| Demo video | What it shows |
|---|---|
| [**Video 1: 10 star patterns**](https://youtu.be/9mqQ2mNc0rU) | Keel writes Python that prints 100 different star patterns |
| [**Video 2: Boids simulation**](https://youtu.be/fpiwfkGWeNY) | Keel builds a boids flocking simulation |

### What the dashboard shows

Run `keel-dashboard` and **select any task**. Everything is read from the task's JSONL event log, so it works for live and finished tasks, and it never writes anything.

| Panel | What you see |
|---|---|
| **Task summary** | Goal, state, outcome, duration, budgets used |
| **Verification and repair** | Each test run, pass/fail, repair attempts, stale-pass detection |
| **Workspace and file activity** | Files read, created or edited, plus the final diff |
| **Runtime metrics** | Model and tool calls, latency, input / output / cached tokens (unknown shows `-`, never a fake zero) |
| **Context engineering** | For **every LLM call**: estimated **context composition** (system prompt, tool schemas, history, injected context, observations) and **prefix stability** (a proxy for prompt-cache reuse) |
| **Compaction** | When history was summarized and how much it shrank |
| **Tool execution flow** | Ordered trace of every tool call: arguments, status, duration, result preview |
| **Permissions, interventions, MCP** | allow / ask / deny decisions, your approvals, interrupts, redirects, MCP calls |
| **Task lifecycle** | The state-machine path the task took |
| **Independent benchmarks** | Scored benchmark runs loaded from `--results` |

## Features

| Feature | Details |
|---|---|
| **Loop engineering** | States `PLANNING → EXPLORING → IMPLEMENTING → VERIFYING ↔ REPAIRING → COMPLETED/FAILED`; budgets for calls, tools, repairs, time; honest outcomes (`verified`, `unverified`, `blocked`, `failed`, `interrupted`, `budget_exhausted`) |
| **Human control** | Ctrl+C, `/stop`, or type a new instruction to redirect; explicit yes/no approvals |
| **Agentic behaviour** | Todo planning, read-only subagents, skills, self-repair after failed verification |
| **Context engineering** | Late injection (cache-friendly prefix), bounded tool output, token budgeting, compaction, overflow recovery |
| **Safe execution** | Project-scoped file tools; shell in a **Bubblewrap** (Linux/WSL2) or **Seatbelt** (macOS) sandbox with no network or secrets; `allow` / `ask` / `deny` rules |
| **Modular MCP client** | Stdio servers from one JSON file, namespaced tools, per-call approval, validator command |
| **Local web development** | Loopback preview server and approval-gated `localhost_get` tool |
| **Observability** | Append-only JSONL events and a live localhost dashboard |
| **Evaluation and benchmarking** | Eight independently scored fixtures, repeat runs, reports, offline context ablations |

## Architecture

Keel is four layers around one loop. The model proposes, the harness decides what is allowed, runs it, checks it, and records it.

```mermaid
flowchart LR
  YOU([You]) <-->|task, approvals, stop / redirect| LOOP
  subgraph CORE[Keel harness]
    LOOP[1. Loop<br/>states and budgets] --> CTX[2. Context<br/>build, trim, compact]
    CTX --> LLM[Any compatible model]
    LLM -->|tool calls| GATE[3. Safety gate<br/>validate, permission, sandbox]
    GATE --> TOOLS[Files, shell, subagent,<br/>localhost, MCP servers]
    TOOLS -->|bounded observation| LOOP
    TOOLS --> VER[Verify and repair<br/>run tests, check freshness]
    VER --> LOOP
  end
  LOOP --> LOG[4. Observe<br/>JSONL events]
  LOG --> DASH[Dashboard]
  BENCH[Independent benchmark scorer] --> DASH
```

**One turn in plain words:**
1. **Loop:** your task starts a state machine (`PLANNING → EXPLORING → IMPLEMENTING → VERIFYING ↔ REPAIRING → done`) with call, tool, repair and time budgets.
2. **Context:** Keel assembles the prompt (history, skills, todos), puts changing context **last** so the stable prefix stays cacheable, caps large tool output, and compacts history when it grows.
3. **Safety gate:** every tool call is validated, checked against `allow`/`ask`/`deny` rules, and shell commands run in an OS sandbox. Risky calls wait for your yes or no.
4. **Verify and repair:** Keel runs the tests itself. A pass only counts if no file changed afterwards. Failures go back to the model for a bounded repair.
5. **Observe:** every step is appended to a JSONL log that the dashboard renders. The benchmark scorer judges results separately from the agent.

You can interrupt at any point (Ctrl+C, `/stop`, or a new instruction), and history stays valid.

## AI concepts implemented and tested

All of these are implemented in the repository, not borrowed from a framework.

> **Test status: 110 tests, all passing** (4 skipped, Node.js needed(for testing the browser interface, not so important)), including **7 real-sandbox tests**. **Benchmark: 23/24 independent passes** on 8 fixtures. See [results](#measured-results-authors-run-model-deepseek-flash-v4-real-api-bubblewrap-sandbox-active).

**Stack:** Python 3.10+, standard-library HTTP and JSON-RPC (MCP, dashboard, preview), `openai` client for any OpenAI-compatible API, `rich` + `prompt-toolkit` (terminal), `pyyaml` (skills), Bubblewrap/Seatbelt (sandbox).

| Concept | What Keel does | Code |
|---|---|---|
| **Loop engineering / agentic AI** | Bounded state machine, budgets, honest outcomes, subagents, todo planning | `turn.py`, `agent.py`, `runtime.py` |
| **Human-in-the-loop** | Stop, redirect, explicit approvals | `control.py`, `ui.py`, `permissions.py` |
| **Prompt engineering** | Editable system, subagent and compaction prompts, skill files | `llm.py`, `subagent.py`, `compact.py`, `skills.py` |
| **Context engineering** | Late injection, output capping, token budgeting, compaction, overflow recovery | `context.py`, `history.py`, `context_budget.py`, `context_metrics.py` |
| **Inference reliability** | Error classes, bounded retries, usage tracking | `llm.py`, `inference.py` |
| **Tool orchestration and safety** | Schema validation, permissions, sandbox, loopback-only HTTP | `tools.py`, `observations.py`, `permissions.py`, `sandbox.py`, `localhost.py` |
| **Modular MCP** | Stdio client, discovery, namespacing, approval | `mcp.py` |
| **Verification and repair** | Self-run tests, stale-pass detection, failure taxonomy | `verification.py`, `failure.py`, `changes.py` |
| **Observability** | Event log, session replay, live dashboard | `runtime.py`, `dashboard.py`, `session.py` |
| **Evaluation and benchmarking** | Independent clean-copy scoring, repeat runs, ablations, cost reports | `evaluation.py`, `report.py`, `experiments.py`, `benchmarks/` |

## Project layout

```
keel/          the harness (loop, context, tools, permissions, MCP, dashboard, eval)
tests/         110 automated tests (all passing)
benchmarks/    8 scored task fixtures (bugfix, feature, debugging, multifile, repair, context, permission, understanding)
examples/      web-demo site, MCP example config and echo server, offline demo
docs/          architecture, security, evaluation, testing, demo guide, changelog
results/       benchmark and experiment evidence (labelled in docs/EVALUATION.md)
logs/          test and demo run logs
```

## Setup and run

> Requires Python 3.10+, Git, and **Linux, WSL2 or macOS**. The shell tool refuses to run without an OS sandbox, so native Windows is not supported.

```bash
cd Keel
sudo apt update && sudo apt install -y bubblewrap git python3-venv   # Linux/WSL2
python3 -m venv .venv && source .venv/bin/activate
python -m pip install -e .

export BASE_URL='https://your-provider/v1'   # any compatible endpoint
export API_KEY='your-key'
export MODEL='deepseek-flash-v4'              # or any model your provider serves

python -m keel.smoke                          # live API check
cd ~/your-project && keel                     # start the agent in your repo
```

You can store `BASE_URL`, `API_KEY` and `MODEL` as `KEY=value` lines in `~/.agents/env` instead. Never commit keys. Options: `keel --resume`, `keel --debug`, `keel --mcp-config FILE`. Slash commands: `/sessions`, `/rewind`, `/compact`.

**Control during a task:** Ctrl+C stops immediately; `/stop` cancels at the next checkpoint; typing a new instruction redirects. Completed file edits are not undone.

**Dashboard and localhost demo** (separate terminals):

```bash
keel-dashboard --port 8765 --results results          # http://127.0.0.1:8765
keel-preview examples/web-demo --port 8000            # http://127.0.0.1:8000
```

No API key? `python examples/offline_demo.py` records a scripted trace you can open in the dashboard (`--directory results/demo-runs`). It demonstrates tooling, not model quality. For a full recording script see [docs/DEMO_GUIDE.md](docs/DEMO_GUIDE.md).

## MCP: connect any tool you want

Nothing is connected by default. You choose servers in a JSON file; every tool call still asks for approval.

1. **Pick a server** that supports **stdio** and note its launch command from its docs.
2. **Write a config** such as `~/mcp.json`:
   ```json
   {
     "mcpServers": {
       "git":   {"command": "uvx", "args": ["mcp-server-git", "--repository", "/abs/path/to/repo"]},
       "files": {"command": "npx", "args": ["-y", "@modelcontextprotocol/server-filesystem", "/abs/path"]},
       "mydb":  {"command": "/path/to/db-server", "args": ["--stdio"], "cwd": "/workspace",
                 "env": {"DATABASE_URL": "postgresql://user:pass@localhost/db"}}
     }
   }
   ```
   Fields: `command` (required), `args`, `cwd`, `env`. Server names: letters, digits, `_`, `-`. The launch commands above are common patterns; confirm each server's exact arguments in its documentation.
3. **Put secrets in `env`.** Keel strips credential-looking variables (KEY, TOKEN, SECRET...) before launching a server, so shell-exported tokens are not passed through. Keep secret-bearing configs out of Git (`mcp.local.json` is git-ignored).
4. **Validate:** `keel-mcp ~/mcp.json` starts each server, lists its tools and exits without calling any.
5. **Run:** `keel --mcp-config ~/mcp.json`. Tools appear as `mcp__<server>__<tool>`; ask in plain language ("show git status").

Try it now with the bundled echo server: `keel-mcp examples/mcp.example.json`. Supported: stdio, paginated discovery, tool calls. Not implemented: HTTP/SSE transport, resources, prompts, sampling, auto-reconnect.

> MCP servers run as trusted programs with your privileges, **outside the shell sandbox**. Only use servers you trust.

## Tests, evaluation and benchmarking

These are three different questions, answered by three different tools:

| Layer | Question it answers | Command |
|---|---|---|
| **Tests** | Does the harness code behave correctly (loop, permissions, sandbox, MCP, dashboard)? | `python -m unittest discover -s tests -v` |
| **Evaluation** | Does a real model actually solve tasks through Keel? | `keel-eval benchmarks/<name>/task.json` |
| **Benchmarking** | How does it do across 8 task types, repeated, and at what cost? Does a design choice (e.g. context engineering) help? | loop over all fixtures, then `keel-report` |

```bash
python -m unittest discover -s tests -v 2>&1 | tee logs/test-run-real.txt
python -m keel.smoke
keel-experiments offline --output results/offline-experiments.json
mkdir -p results/current
for f in benchmarks/*/task.json; do n=$(basename "$(dirname "$f")")
  for i in 1 2 3; do keel-eval "$f" --label baseline --output "results/current/$n-$i.json"; done; done
keel-report results/current/*.json | tee logs/report-real.txt
keel-report results/current/*.json --input-price 0.5 --output-price 1.5   # optional: your provider's USD per 1M tokens
keel-dashboard --results results/current
```

### Measured results (author's run, model: deepseek-flash-v4, real API, Bubblewrap sandbox active)

**Tests:** 110 run, **all passed, 4 skipped**, 132.6 s (Python 3.14). That includes the 7 real-sandbox tests (no network, secrets hidden, writes confined, timeouts kill children). The 4 skips are dashboard rendering tests that need Node.js (`node not installed`); install Node to run them. The `ResourceWarning` lines in the log are unclosed test sockets in the HTTP tests and are harmless.

**Benchmark:** 8 fixtures x 3 runs = 24 runs, **0 blocked by infrastructure, 23 of 24 independently passed (95.8%)**.

| Metric | Value |
|---|---|
| Mean duration per run | 45.6 s (model latency 33.4 s of it) |
| Mean model / tool calls per run | 15.0 / 15.3 |
| Mean repair iterations | 0 |
| Mean tokens per run | 55,459, of which about 41,547 were cached |
| Cache hit ratio | 78.5% |
| Estimated cost, all 24 runs | $0.726 (about $0.03 per run) |
| Self-verified but independently failed | 0 |

### How to read the results

- **`success_rate` is the independent score.** A trusted scorer re-runs the tests (or checks the answer) in a **clean copy**, so the agent saying "done" earns nothing. This is the number to quote. Blocked runs are excluded from the denominator (`success_rate_denominator`); an all-blocked set has no success rate at all.
- **`outcomes` is the harness's own opinion of each run, and it is stricter.** `verified` means Keel itself ran fresh passing tests after the last edit. `unverified` means it could not prove success that way (for example an answer-only task, or no fresh passing test). `no_changes` means no files were edited. `blocked` means verification could not run. `budget_exhausted` means a call/time budget ran out. Here only 2 runs were `verified` while 23 passed independently, so most passes were not self-proven. This is why the two scores are kept separate. Check the per-run JSON in `results/current/` to see which fixtures fall in each bucket.
- **`self_verified_but_independent_failed`** is the dangerous case (the agent claims success but the scorer disagrees). It is 0 here. Anything above 0 means the agent is overconfident.
- **`failure_categories` counts causes of failed *tool calls and checks*, not failed tasks.** `USER_DENIED: 155` (about 6.5 per run, matching `mean_permission_denials`) is expected: benchmark runs auto-approve **only** the fixture's verification command (`approval_policy: approve_verification_only`) and deny everything else, with no human present. So it measures how often the agent asked for something beyond that, not model errors. `TOOL_ERROR` and `POLICY_DENIED` (a hard deny rule) are normal noise at low counts. `UNAVAILABLE_RUNNER: 3` means a verification command could not run; it lines up with the 2 `blocked` outcomes, so look at those runs' logs to see which runner was missing.
- **`cache_hit_ratio`** is cached tokens divided by input tokens as reported by the provider. High values show that stable prompt prefixes (see "late injection" in context engineering) are being reused, which cuts cost and latency. It depends on your provider's caching and is not guaranteed.
- **`estimated_cost_usd` and the `cost_note`:** cost = tokens x the per-million-token rates **you pass in** (`--input-price`, `--output-price`). The note means three things: the prices are your configuration, not looked up; **cache discounts are not modelled**, so providers that bill cached tokens cheaper will cost less than shown; and the field is `null` if usage or rates are missing, because Keel will not invent a number. Treat it as a rough ceiling for comparing arms, not a bill.
- **`mean_repair_iterations: 0`** means no run needed a fix-and-retest cycle in this set. It says nothing about the repair loop's quality; the `repair` fixture and unit tests exercise that.
- **Variance:** 3 runs per fixture is a small sample. One failure moves the rate by 4 points. Use more runs before claiming small differences.

### Offline experiments (no API)

`keel-experiments offline` is deterministic: suffix injection kept about 90% local prefix stability versus about 35% for prefix injection, and bounded tool observations cut estimated input by about 98% on a synthetic workload. These are mechanism-level estimates, not provider cache measurements. To test whether a design choice helps on real tasks, rerun the benchmark with an ablation flag (`--dynamic-prefix`, `--no-subagent`, `--cap 2000`) and a different `--label`, change one variable at a time, and compare with `keel-experiments compare baseline=...json dynamic=...json`.

### Evidence labels

`results/current/*.json` and the numbers above are from a real run. `*baseline*.json` and `inherited-benchmark-summary.json` are older historical results from an earlier version and were not rerun. `final-*-preflight.json` were blocked by a missing sandbox and claim no score. Details in [docs/EVALUATION.md](docs/EVALUATION.md). Always record the model, date, provider and whether the sandbox was active next to any number you publish.

## Current limits

- **Not a security boundary** against hostile repositories or untrusted MCP servers; MCP servers run with your privileges, outside the shell sandbox.
- **Platform:** the shell tool needs Linux, WSL2 or macOS (no native Windows sandbox).
- **Typed `/stop` and redirect** work on POSIX terminals only; Ctrl+C works everywhere.
- **API requests already sent** cannot be recalled; the stop takes effect when the call returns.
- **No rollback:** completed edits are not undone after an interrupt.
- **MCP:** stdio only; no HTTP/SSE, resources, prompts, sampling or auto-reconnect.
- **Privacy:** logs and transcripts may contain source code and tool output.
- **Evidence scope:** measured results come from one model (deepseek-flash-v4) with 3 runs per fixture, so they may differ with other models or more runs.

## Customization

- **Model/provider:** `BASE_URL`, `API_KEY`, `MODEL`; optional `CONTEXT_WINDOW`, `MAX_RETRIES`, `REQUEST_RESERVE`, `EXTRA_BODY` (see `keel/config.py`).
- **Skills:** `<project>/.agents/skills/<name>/SKILL.md` (or under `~/.agents/skills/`) with YAML front matter `name` and `description`, then instructions.
- **Prompts:** edit `llm.py`, `subagent.py`, `compact.py`.
- **Permissions:** `BASH_RULES` in `permissions.py`.
- **Budgets:** arguments of `run_turn` in `turn.py` (defaults: 40 model calls, 200 tool calls, 3 repairs, 1,800 s).
- **Tools:** register a function and schema in `tools.py`, or add an MCP server with no code.
- **Benchmarks:** add `benchmarks/<name>/task.json` plus a `repo/` folder.

## Documentation

[Architecture](docs/ARCHITECTURE.md) · [Security](docs/SECURITY.md) · [Evaluation](docs/EVALUATION.md) · [Testing](docs/TESTING.md)

