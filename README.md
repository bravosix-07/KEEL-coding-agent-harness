# Keel

*A modular coding agent harness you run on your own machine.*

**A modular coding-agent runtime built from scratch in plain Python, with four small dependencies, that you run on your own computer with one API key.**

You point it at a repository and describe a task. The harness runs a bounded model → tool → observation → verification loop, asks you before anything risky, lets you stop or redirect it at any moment, records everything it does, and shows it all on a local dashboard. It can also connect to **any MCP server you choose** (Git, databases, filesystems, your own tools) through one JSON file.

It is a harness, not a fully autonomous software engineer. The model makes decisions. The harness supplies context, tools, permissions, human control, verification, persistence and evidence.

| | |
|---|---|
| **Built from scratch** | Agent loop, context engine, permission gateway, OS-sandbox wrapper, MCP client, dashboard server, telemetry, and benchmark scorer are all in this repository (`keel/`, about 3,500 lines). |
| **Minimal dependencies** | `openai` (HTTP client for any OpenAI-compatible endpoint), `rich` (terminal output), `prompt-toolkit` (input editing), `pyyaml` (skill files). No agent framework, no LangChain, no orchestration library. MCP, the dashboard and the preview server use only the Python standard library. |
| **Bring your own model** | Any OpenAI-compatible endpoint: set `BASE_URL`, `API_KEY`, `MODEL`. |
| **Local and private** | Runs on your machine. Logs stay in `~/.agents/`. The dashboard binds to loopback only. |
| **Customizable** | Skills, MCP servers, budgets, context window, provider options and benchmark fixtures are all configuration or small files. |

Credit: the original loop, file tools, skills, read-only subagents, todos, sessions, late injection and compaction follow the [Neural Breakdown coding-agent walkthrough](https://youtu.be/Lu1UWqVTbQg). The control, MCP, localhost, dashboard, verification, evaluation and benchmarking layers were added on top of it.

## Contents
1. [Features](#features) · 2. [Install in five steps](#install-in-five-steps) · 3. [Using it](#using-it) · 4. [Connect any MCP server](#connect-any-mcp-server) · 5. [Local web demo and dashboard](#local-web-development-demo-and-dashboard) · 6. [AI engineering concepts](#ai-engineering-concepts-and-where-they-live) · 7. [Customization](#customization) · 8. [Tests, evaluation, benchmarks](#tests-evaluation-and-benchmarks) · 9. [Limits](#honest-limits) · 10. [Docs](#documentation)

## Features

- **Loop engineering:** explicit task states (`PLANNING → EXPLORING → IMPLEMENTING → VERIFYING ↔ REPAIRING → COMPLETED/FAILED`), budgets for model calls, tool calls, repairs and time, and distinct outcomes (`verified`, `unverified`, `blocked`, `no_changes`, `failed`, `budget_exhausted`, `interrupted`).
- **Human control during execution:** Ctrl+C, `/stop`, or typing a new instruction while a task runs. Permission prompts need an exact `y`/`yes` or `n`/`no`.
- **Agentic behaviour:** the model decides which tools to call, plans with a todo list, delegates read-only exploration to a subagent, and repairs after failed verification.
- **Context engineering:** late injection of dynamic context (keeps the prefix cache-friendly), capped and spilled tool output, request-level token budgeting, automatic compaction, and overflow recovery.
- **Prompt engineering:** the system prompt, subagent prompt, compaction handoff prompt and skill files are plain text you can edit.
- **Safe tools:** file tools restricted to the project, shell commands inside a Bubblewrap (Linux/WSL2) or Seatbelt (macOS) sandbox with no network and no secrets, rule-based permissions with `allow` / `ask` / `deny`.
- **Modular MCP client:** stdio transport, tool discovery and namespacing, per-call approval, validation command (`keel-mcp`).
- **Verification:** the harness runs the project's tests itself, treats a pass as stale if files changed afterwards, and feeds failures back for bounded repair.
- **Observability:** append-only JSONL event log for every task, plus a live localhost dashboard.
- **Evaluation and benchmarking:** eight independently scored fixtures, repeatable runs, report aggregation, and offline context-engineering ablations.

## Install in five steps

Requirements: Python 3.10+, Git, and **Linux, WSL2 or macOS**. The shell tool refuses to run without an OS sandbox, so on Windows use WSL2.

```bash
# 1. Get the code and enter it
cd Keel            # the unzipped project folder

# 2. (Linux/WSL2 only) install the sandbox and venv support
sudo apt update && sudo apt install -y bubblewrap git python3-venv

# 3. Create an environment and install
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e .

# 4. Give it a model endpoint and key (any OpenAI-compatible provider)
export BASE_URL='https://api.openai.com/v1'      # or OpenRouter, a local server, etc.
export API_KEY='sk-...your-key...'
export MODEL='your-model-name'

# 5. Check everything works
bwrap --ro-bind / / --unshare-pid --unshare-net --proc /proc --dev /dev true   # Linux/WSL2 sandbox check; prints nothing on success
python -m keel.smoke                                           # live API check (may use a few tokens)
```

To avoid exporting variables every time, put them in `~/.agents/env` as `KEY=value` lines (`BASE_URL=...`, `API_KEY=...`, `MODEL=...`). Real environment variables take priority. Never commit a key.

No key yet? `python -m keel.fakeserver --port 8999` starts a scripted local API for trying the plumbing; it is not a real model.

## Using it

Run it from the **repository you want to work on**:

```bash
cd ~/my-project
keel                   # also available as: keel-agent
keel --resume           # continue the last session
keel --debug            # show raw model responses
keel --mcp-config ~/mcp.json   # also load MCP tools (see below)
```

Type a task, for example `Add input validation to signup() and make the tests pass`. Slash commands: `/sessions`, `/rewind`, `/compact`.

| While a task is running | What happens |
|---|---|
| Ctrl+C | Stops local execution right away and returns to the prompt. |
| Type `/stop` (or `stop`, `cancel`, `leave it for now`) + Enter | Cancelled at the next model/tool boundary. |
| Type a new instruction + Enter | Old task is cancelled at a safe boundary; the new instruction starts a new task. |
| At a permission prompt | `y`/`yes` approves, `n`/`no` denies, `/stop` cancels, other text redirects. |

Typed input is read at checkpoints (POSIX terminals); Ctrl+C is the immediate stop. Completed file changes are not undone, so check the recorded diff after an interruption.

## Connect any MCP server

MCP (Model Context Protocol) servers give the agent extra tools: Git, databases, browsers, internal APIs and so on. Nothing is connected by default. You choose servers in a JSON file, and each tool call still asks for your approval.

**Step 1. Find a server.** Pick any MCP server that supports **stdio** transport and note its launch command from its documentation.

**Step 2. Write a config file** (for example `~/mcp.json`). Format:

```json
{
  "mcpServers": {
    "git": {
      "command": "uvx",
      "args": ["mcp-server-git", "--repository", "/absolute/path/to/repo"]
    },
    "files": {
      "command": "npx",
      "args": ["-y", "@modelcontextprotocol/server-filesystem", "/absolute/path/to/folder"]
    },
    "my_db": {
      "command": "/path/to/db-mcp-server",
      "args": ["--stdio"],
      "cwd": "/path/to/workspace",
      "env": {"DATABASE_URL": "postgresql://user:pass@localhost/db"}
    }
  }
}
```

Fields: `command` (required), `args`, `cwd`, `env`. The server name may use letters, digits, `_` and `-`. The examples above are common launch patterns; check each server's own documentation for its exact arguments, and make sure `uvx` or `npx` is installed if you use them.

**Step 3. Put secrets in `env`, not in your shell.** The harness removes variables that look like credentials (names containing KEY, TOKEN, SECRET and similar) before starting a server, so a token that works in your shell will *not* reach the server unless it is listed under that server's `env`. Keep config files with secrets out of Git (`mcp.local.json` is already in `.gitignore`).

**Step 4. Validate before using.**

```bash
keel-mcp ~/mcp.json
# OK: 3 server(s), 14 tool(s)
#   mcp__git__git_status  -  Shows the working tree status
```

This starts each server, runs the handshake, lists tools, and exits without calling any tool. A failure prints the reason.

**Step 5. Run the agent with it.**

```bash
keel --mcp-config ~/mcp.json
```

Tools appear to the model as `mcp__<server>__<tool>`. Ask naturally ("show me the git status using the git MCP tool"). Each call shows a permission prompt, and results are logged and visible on the dashboard.

Quick self-test with the bundled harmless echo server (no accounts needed): `keel-mcp examples/mcp.example.json`, then `keel --mcp-config examples/mcp.example.json`.

Supported: stdio servers, paginated tool discovery, tool calls. Not implemented: HTTP/SSE transport, resources, prompts, sampling, auto-reconnect. MCP servers run as trusted programs with your privileges, outside the shell sandbox, so only use servers you have reviewed. Details: [security](docs/SECURITY.md).

## Local web development demo and dashboard

Run these in **separate terminals**.

```bash
# A. Serve a generated static site on localhost
keel-preview examples/web-demo --port 8000        # open http://127.0.0.1:8000

# B. Live observability dashboard
keel-dashboard --port 8765 --results results      # open http://127.0.0.1:8765

# C. The agent (from the folder containing the site)
cd examples/web-demo && keel
```

Ask the agent to change the page (for example "add a dark-mode toggle button"), then refresh the browser. For dynamic apps, start your dev server yourself on `127.0.0.1`; the agent can inspect it with the approval-gated `localhost_get` tool (a bounded GET to loopback only; it does not render JavaScript). The agent's shell stays network-isolated.

The dashboard shows task state and outcome, context composition per model call, token usage, latency, tool and permission activity, interruptions, MCP calls, verification and repair history, workspace diffs, and benchmark results. It is read-only and refreshes every 2 seconds.

No API key? `python examples/offline_demo.py`, then `keel-dashboard --directory results/demo-runs --results results`. That trace uses a scripted model, so it demonstrates the tooling, not model quality.

## AI engineering concepts and where they live

```mermaid
flowchart TD
  U[Human input and control] --> T[Task state and bounded loop]
  T --> C[Context assembly: history, skills, todos, late injection]
  C --> L[OpenAI-compatible inference]
  L --> D{Tool calls?}
  D -->|yes| P[Validation and permission gateway]
  P --> X[File / sandbox shell / subagent / localhost / MCP]
  X --> O[Bounded observations and session log]
  O --> T
  X --> V[Verification and repair feedback]
  V --> T
  D -->|no| F[Freshness check and outcome]
  U -->|interrupt or redirect| F
  T --> E[Append-only telemetry]
  L --> E
  P --> E
  V --> E
  E --> B[Localhost dashboard]
  I[Independent benchmark scorer] --> B
```

| Concept | Implementation |
|---|---|
| Loop engineering, agentic control | `agent.py`, `turn.py`, `control.py`, `runtime.py` |
| Human-in-the-loop | `control.py`, `ui.py`, `permissions.py` |
| Prompt engineering | `llm.py`, `subagent.py`, `compact.py`, `skills.py` |
| Context engineering | `context.py`, `history.py`, `context_budget.py`, `context_metrics.py` |
| Inference reliability | `llm.py`, `inference.py` (error classes, bounded retries, usage) |
| Tool orchestration and safety | `tools.py`, `observations.py`, `permissions.py`, `sandbox.py`, `localhost.py` |
| Modular MCP | `mcp.py` |
| Verification and repair | `verification.py`, `failure.py`, `changes.py` |
| Observability | `runtime.py`, `dashboard.py`, `session.py` |
| Evaluation and benchmarking | `evaluation.py`, `report.py`, `experiments.py`, `benchmarks/` |

## Customization

- **Model/provider:** `BASE_URL`, `API_KEY`, `MODEL`; optional `CONTEXT_WINDOW`, `MAX_RETRIES`, `REQUEST_RESERVE`, and `EXTRA_BODY` (JSON passed to the provider, e.g. a prompt-cache key). See `keel/config.py`.
- **Skills:** create `<project>/.agents/skills/<name>/SKILL.md` (or the same under `~/.agents/skills/`) with YAML front matter containing `name` and `description`, followed by the instructions.
- **Prompts:** edit `llm.py` (system), `subagent.py`, `compact.py`.
- **Permission rules:** `BASH_RULES` in `permissions.py` (`allow`, `ask`, `deny`).
- **Task budgets:** arguments of `run_turn` in `turn.py` (defaults: 40 model calls, 200 tool calls, 3 repairs, 1,800 s).
- **Tools:** register a function and schema in `tools.py`, or add an MCP server with no code.
- **Benchmarks:** add `benchmarks/<name>/task.json` plus a `repo/` folder.

## Tests, evaluation and benchmarks

```bash
python -m unittest discover -s tests -v        # or: python -m pytest
keel-experiments offline --output results/offline-experiments.json
keel-eval benchmarks/bugfix/task.json --output results/my-bugfix.json   # needs sandbox + API key
keel-report results/my-bugfix.json
```

Last verified run: **110 tests, 103 passed, 7 skipped** (the skips need a working Bubblewrap sandbox; see `logs/test-run-final-audit.txt`). The suite covers loop transitions, permissions, interruption, context fitting, compaction, MCP over real stdio, loopback HTTP, the dashboard renderer and scorer integrity.

The eight benchmark fixtures (bugfix, feature, debugging, multifile, repair, context, permission, understanding) are scored independently in a clean copy, so the agent's own claim of success does not count. Evidence in `results/` is labelled by kind:

- `*baseline*.json`, `inherited-benchmark-summary.json`: historical results from an earlier version (they mention the old project name), **not rerun**.
- `final-*-preflight.json`: attempts blocked by a missing sandbox in the authoring environment; **no score is claimed**.
- `offline-experiments.json`: deterministic estimates for context engineering (suffix injection kept about 90% local prefix stability vs about 35% for prefix injection; bounded observations cut estimated input by about 98% in a synthetic workload). Mechanism-level only, not provider cache measurements.

To produce real numbers for your demo or report, run each fixture at least three times on your model and report them with the model name.

## Honest limits

Not a security boundary for hostile repositories or untrusted MCP servers. Typed-input control works on POSIX terminals. Remote API requests already issued are not recalled. No rollback of completed edits. Native Windows lacks the shell sandbox. Logs and transcripts may contain source code and tool output; treat them as private.

## Documentation

[Demo video guide](docs/DEMO_GUIDE.md) · [Architecture](docs/ARCHITECTURE.md) · [Security](docs/SECURITY.md) · [Evaluation](docs/EVALUATION.md) · [Testing](docs/TESTING.md) · [Change log](docs/CHANGELOG.md)
