# Architecture and component map

The model/tool loop is the single control plane. The terminal checkpoint, the loopback HTTP adapter and the MCP adapter plug into it; none creates a parallel reasoning engine. A single task has a bounded model/tool iteration, one active permission path and task-specific telemetry. The localhost dashboard is a separate read-only process.

| Module | Responsibility and AI engineering concept |
|---|---|
| `agent.py` | CLI lifecycle, session selection, starting turns, interruption handoff, optional MCP registration. |
| `turn.py` | Main loop: context → model → tools → observations; verification reminder and bounded repair, freshness checks, terminal outcomes. |
| `control.py` | Nonblocking POSIX terminal line checkpoints, stop/redirect exception, no competing background terminal reader. |
| `runtime.py` | Task IDs, lifecycle transitions, budgets, correlated JSONL events, monotonic elapsed time and wall timestamps. |
| `llm.py` | Coding system prompt, provider adapter, request measurements, retries and inference call IDs. |
| `inference.py` | Error classification, retry policy and provider usage normalization. |
| `prompt.py`, `ui.py` | Prompt-toolkit input editing and Rich output; exact approval, deny and redirect handling. |
| `tools.py` | Unified schema registry and dispatcher; built-in file/shell tools, extension registration, permission checks and argument handling. |
| `permissions.py`, `sandbox.py` | Application permission rules and OS-enforced shell isolation; secret scrubbing, Linux Bubblewrap/macOS sandbox profile. |
| `localhost.py` | User-launched static preview and approval-gated direct loopback HTTP GET inspector. |
| `mcp.py` | Explicit trusted stdio server lifecycle, JSON-RPC handshake, discovery, namespacing and invocation through the dispatcher. `keel-mcp CONFIG` validates a config and lists tools without calling any. |
| `subagent.py` | Isolated exploration context with read-only allowlist and shared parent budget/control. Only its final report returns. |
| `skills.py` | Skill discovery and retrieval from project/user `.agents/skills`. |
| `todos.py` | Task-scoped plan/checklist, injected as dynamic context; cleared for a new task or interrupted task. |
| `context.py` | Dynamic Git and task context appended late to avoid needlessly changing the earlier prompt. |
| `history.py` | Cap/spill large tool outputs, strip completed-turn observations, drop old outputs without removing call/result messages. |
| `context_budget.py` | Estimated request composition including schemas, local prefix stability, best-effort shrinking and overflow recovery. |
| `compact.py`, `context_metrics.py` | LLM handoff summary, retention proxy and compaction statistics; compaction may invalidate the previous prefix. |
| `session.py`, `commands.py` | Append-only transcripts, replay, rewind, manual compaction and switching sessions. |
| `observations.py` | Argument type checks, result category mapping, tool-call/result pairing and cleanup. |
| `verification.py`, `failure.py` | Actual sandboxed verification command, taxonomy, repair feedback, structured results. |
| `changes.py` | Bounded text workspace snapshots, diffs and fingerprints for verification freshness. |
| `dashboard.py` | Loopback HTTP + single JS renderer for recorded event/benchmark data. |
| `evaluation.py`, `report.py`, `experiments.py` | Benchmark execution and independent scoring, aggregation with unknown data and ablation experiments. |
| `fakeserver.py`, `smoke.py` | Scripted compatible API for integration tests; separate live-provider capability smoke check. |

## Task control and outcomes

The runtime tracks `CREATED → PLANNING → EXPLORING / IMPLEMENTING → VERIFYING ↔ REPAIRING → COMPLETED / FAILED`. A terminal state is distinct from an outcome (`verified`, `no_changes`, `unverified`, `blocked`, `failed`, `budget_exhausted`, `interrupted`, `model_error`, `error`). The default task budgets are 40 model calls, 200 tool calls, 3 repair iterations and 1,800 seconds. These are cooperative limits checked between operations, not absolute deadlines for external calls. A user interrupt exits the current loop without asking the model whether to stop. If redirected, the CLI begins a new task; the previous task's changes are not automatically undone.

## Context and inference

The system prompt and stable transcript precede the late-injected environment/todos/task block. Tool observations are bounded; large outputs may be spilled for the active turn. A compaction summary and recent tail replace old context, changing the prefix. Estimated tokens use chars/4, and local prefix-stability fractions are not provider cache hit rates. The provider's reported usage is separately recorded; missing values remain unknown. Compaction retention is a text/path proxy rather than semantic proof. The context fitter can only shrink available observations; oversized fixed context can still overflow.

## Evidence model

Task logs: `~/.agents/runs/<task-id>.jsonl`. Session logs: `~/.agents/sessions/<project>/<session-id>.jsonl`. Compaction outside a task: `~/.agents/runs/session-events.jsonl`. The dashboard serves these local files, and the report CLI aggregates result JSON. Independent benchmark scores use separate trusted fixture copies and cannot be replaced by the model's claim of success. Workspace fingerprints cover only bounded UTF-8 files (see security limitations). A successful test run is evidence for the exercised behavior, not formal proof of all correctness.
