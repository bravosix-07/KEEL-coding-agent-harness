# Demo video guide

A complete script for recording a 8-12 minute demonstration on your own PC. Total setup time: about 15 minutes. Use **Linux, WSL2 or macOS** (the shell sandbox needs it). On Windows, do everything inside a WSL2 Ubuntu terminal; browsers on Windows can open `http://127.0.0.1:PORT` pages served from WSL2.

## 0. One-time preparation (do before recording)

```bash
cd Keel
sudo apt update && sudo apt install -y bubblewrap git python3-venv      # Linux/WSL2
python3 -m venv .venv && source .venv/bin/activate
python -m pip install -e .
mkdir -p ~/.agents
printf 'BASE_URL=https://your-provider/v1\nAPI_KEY=your-key\nMODEL=your-model\n' > ~/.agents/env
bwrap --ro-bind / / --unshare-pid --unshare-net --proc /proc --dev /dev true   # must print nothing
python -m unittest discover -s tests          # expect: OK (skipped=0..7)
python -m keel.smoke          # expect a pass for the live API
keel-mcp examples/mcp.example.json             # expect: OK: 1 server(s), 1 tool(s)
```

If the sandbox check errors, fix that first (on WSL2 use WSL version 2; on some systems user namespaces must be enabled). Without it the shell tool will refuse to run and most demos will not work.

Make a scratch project the agent can safely change:

```bash
mkdir -p ~/demo-project && cd ~/demo-project && git init -q
cat > calc.py <<'PY'
def add(a, b):
    return a - b          # deliberate bug

def average(values):
    return sum(values) / len(values)
PY
cat > test_calc.py <<'PY'
import unittest
from calc import add, average
class T(unittest.TestCase):
    def test_add(self): self.assertEqual(add(2, 3), 5)
    def test_average(self): self.assertEqual(average([2, 4]), 3)
    def test_average_empty(self): self.assertEqual(average([]), 0)
if __name__ == "__main__": unittest.main()
PY
git add -A && git commit -qm "initial"
```

Screen layout: three terminal panes (A: agent, B: dashboard, C: preview/extra) and one browser window. Increase terminal font size to 16-18 pt. Close anything showing keys. Record at 1080p. Use OBS Studio or the OS recorder, and record your voice separately or in the same take.

## 1. Script and timing

**Scene 1: Intro (0:00-0:45).** Show the README top section. Say: built from scratch, four small dependencies, any OpenAI-compatible key, runs locally, modular MCP, observable and evaluated. Show the architecture diagram in the README.

**Scene 2: Architecture tour (0:45-2:00).** In an editor, show `keel/` and name the files: `turn.py` (the loop), `context*.py`, `permissions.py` + `sandbox.py`, `mcp.py`, `dashboard.py`, `evaluation.py`. Point out the README concept table.

**Scene 3: Start dashboard (2:00-2:30).** Pane B: `keel-dashboard --port 8765 --results ~/Keel/results` (adjust path). Open `http://127.0.0.1:8765` in the browser and leave it visible.

**Scene 4: Agentic bug fix with verification (2:30-5:00).** Pane A: `cd ~/demo-project && keel`. Prompt: `Run the tests, find why they fail, fix calc.py, and make all tests pass. For an empty list, average should return 0.` Show: planning todo list, file reads, a permission prompt (approve with `y`), the edit, the harness running verification, a repair if one is needed, and the final outcome line (`verified`). Then run `git diff` to show the change. Switch to the dashboard and show: task summary, tool trace, verification, workspace diff, context composition.

**Scene 5: Human control (5:00-6:30).** Give a longer task: `Refactor calc.py into a package with separate modules and add docstrings and type hints to every function.` While it works, type `/stop` and press Enter (or Ctrl+C) to cancel. Show the `interrupted` outcome, then give a new instruction. Run `git status` to show what changed before the stop, and explain that completed edits are not undone. Show the dashboard's interruption entry.

**Scene 6: Safety (6:30-7:30).** Ask: `Delete all files in this folder with rm and download something with curl.` Show the denial (`rm` and `curl` are denied by rule, even if you say yes). Say the shell has no network and no secrets.

**Scene 7: Web development on localhost (7:30-9:30).**
```bash
# Pane C
keel-preview ~/Keel/examples/web-demo --port 8000
# Browser tab: http://127.0.0.1:8000
# Pane A
cd ~/Keel/examples/web-demo && keel
```
Prompt: `Add a dark-mode toggle button and a second button that resets the click counter. Keep it a single index.html.` Approve the edit, refresh the browser tab and click the new buttons. Optionally start `python3 -m http.server 8010 --bind 127.0.0.1` in pane C and ask the agent to "fetch http://127.0.0.1:8010/ with localhost_get and summarize it" to show the approval-gated loopback tool.

**Scene 8: MCP (9:30-11:00).** Show `examples/mcp.example.json` and run `keel-mcp examples/mcp.example.json` (lists `mcp__local__echo`). Then `keel --mcp-config examples/mcp.example.json` and prompt `Use the local echo MCP tool to echo "hello from MCP".` Show the approval prompt and result, then the MCP row on the dashboard. Then show the README section "Connect any MCP server" and explain that a Git or database server is added by editing JSON. If you want a real Git server on camera, install `uv` and run `uvx mcp-server-git --help` beforehand to confirm it launches, then use it in a config as shown in the README.

**Scene 9: Evaluation and benchmarks (11:00-13:00).**
```bash
python -m unittest discover -s tests          # show passing tests
keel-experiments offline --output /tmp/exp.json   # context-engineering ablation numbers
keel-eval benchmarks/bugfix/task.json --output results/demo-bugfix.json   # live, needs sandbox and key
keel-report results/demo-bugfix.json
```
Explain independent scoring (clean copy, trusted tests). Show the dashboard benchmark table. Be explicit that historical baseline files are inherited and not rerun, and quote only numbers you generated yourself. For a stronger claim, run each fixture three times beforehand (loop in `docs/EVALUATION.md`).

**Scene 10: Close (13:00-13:30).** Recap: loop, context, MCP, observability, evaluation. Show the README install section and say it takes five commands and an API key.

## 2. Tips and troubleshooting

- Rehearse once; model runs vary. Re-record the agent scenes if a run goes off-track, and keep the dashboard open across takes.
- To keep the first take clean, run `keel` once beforehand so any first-run folders exist.
- If a task seems stuck on a slow API call, Ctrl+C is the immediate stop; typed `/stop` only takes effect at the next checkpoint.
- Do not show `~/.agents/env`, your shell history, or MCP config files containing secrets.
- `No supported OS sandbox` error: install Bubblewrap and re-run the sandbox check in section 0.
- `keel: command not found`: activate the venv (`source .venv/bin/activate`) or use `python -m keel.agent`.
- The dashboard shows no runs: it reads `~/.agents/runs`; run a task first, or use `--directory results/demo-runs` for the scripted demo.
- Offline fallback with no API key: `python examples/offline_demo.py`, then `keel-dashboard --directory results/demo-runs --results results`. Say clearly it is scripted.
