# Finalization change scope

## Requested changes

1. **Human intervention:** `control.py`, `ui.py`, `agent.py`, `turn.py`, `subagent.py`, `llm.py`, `runtime.py` — exact yes/no; Ctrl+C propagates; queued text/stop checkpoints; interrupted task state; valid persisted tool pairing and stop instruction; explicit model/tool interruption events; new instruction starts a new task. Replan task-local todos instead of reusing a cancelled plan. Synchronous operations can only be redirected at checkpoints.
2. **Remove automation subsystem:** deleted `keel/browser.py`, its registry, visual controls, permission branch, screenshot attachments, optional dependency and browser-specific benchmark and tests. Removed obsolete setup instructions and old smoke artifact about the removed feature. The original upload remains the historical source. No browser driver is needed.
3. **Local development and dashboard:** `localhost.py` adds user-started preview and approved direct loopback HTTP inspection. `dashboard.py` consolidates the duplicate renderer, retains context, verification, diff, permission, benchmark and timeline panels, removes screenshot routes, restricts serving to localhost, safely renders untrusted text, handles malformed log lines and distinguishes historical benchmark rows.
4. **MCP:** `mcp.py`, `tools.py`, `permissions.py`, `agent.py`, `examples/mcp*` add opt-in stdio protocol and tool registration. No Git/database service configured. HTTP transport and broader MCP capabilities are deliberately outside this minimal scope.
5. **Evidence and polishing:** new regression tests in `tests/test_finalization.py`; original nonremoved tests retained, except targeted expectation/import adjustments; offline experiments rerun; inherited baseline files retained unchanged; new preflight artifacts and actual test log. Unified README and focused documentation replace overlapping obsolete guides.

## Targeted correctness fixes

- Model instructions no longer demand coding regardless of the user's latest intent. Interrupted tasks are persisted with a stop marker and no pending executable calls.
- The context fitter now receives the actual late-injected request and can drop previously capped observations if necessary; previously the dynamic reminder was excluded from its budget check.
- Unknown provider token usage no longer crashes automatic compaction; shell nonzero exits are returned as tool errors rather than apparently successful output.
- Direct inference-module demo now uses the permission dispatcher rather than bypassing it. Subagents observe parent cancellation and budgets.
- Benchmark summaries preserve missing token data instead of presenting missing usage as zero; fresh benchmark metadata records the source revision and creates the requested result directory.
- Removed bundled machine-specific `.venv`, caches and empty temporary directory from the distributable; existing SDK requirements and remaining lock resolution are preserved. HTML source is no longer accidentally ignored by Git.

## Preserved core

The model-driven loop, underlying SDK abstraction, system/skill prompts and their roles, file edit mechanics, shell sandbox design, permission architecture, read-only exploration, todo data structure, saved sessions, compaction, late injection, context measurement, verification and repair policy, independent scoring approach, benchmark fixtures unrelated to removed functionality, and experiment methodology remain in place. This is an incremental finalization, not an autonomous SWE redesign.

## Final audit pass

Verified items 1-5 against the code and tests. Fixes: removed dead imports/variables; MCP tools lacking `inputSchema` now register with an empty object schema instead of crashing startup; dashboard routes ignore query strings; `pytest` collection restricted to `tests/` via `pyproject.toml`; added `tests/test_polish.py`; refreshed test evidence. Core loop, tools, permissions and fixtures unchanged.

## Rebrand to Keel (v1.0.0)

Project renamed from NeuralCode to Keel (distribution `keel-agent`, import package `keel`); commands are `keel` (alias `keel-agent`), `keel-mcp`, `keel-preview`, `keel-dashboard`, `keel-eval`, `keel-report`, `keel-experiments`. Added `keel-mcp` config validator, rewrote README, added `docs/DEMO_GUIDE.md`. Runtime data stays in `~/.agents/` so existing sessions and config keep working. Files under `results/` are historical evidence and keep their original contents.
