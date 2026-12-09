# Testing and validation

Run the regression suite from the repository root with Python 3.10 or newer:

```bash
python -m unittest discover -s tests -v
```

The finalization execution evidence is in `logs/test-run-finalization.txt`. Tests were executed with Python 3.13 in the isolated authoring environment. The tests distinguish pure logic, scripted inference, real local transport, and external infrastructure. **Final audit run (Python 3.12, `logs/test-run-final-audit.txt`): 110 discovered; 103 passed; 7 skipped (Bubblewrap-dependent); 0 failures/errors.** The earlier finalization run (`logs/test-run-finalization.txt`) had 107 tests with 13 skips because the SDK was absent. `pytest` also works from the repository root (collection is limited to `tests/`; `benchmarks/` fixtures fail by design). A skip is not a pass.

| Evidence type | Coverage | Interpretation |
|---|---|---|
| Pure logic and scripted inference | Runtime transitions, permissions, tool pairing, failure categories, context fitting, compaction, retries, verification and repair, session behavior | Validates harness mechanics, not live model quality |
| Human control | Exact approvals, Ctrl+C propagation, text redirection, stop phrases, actual POSIX pseudo-terminal input, no extra tool after cancellation | Real terminal input and scripted-loop control; no guarantee that an already issued remote API request is reversed |
| Local transport | Real loopback HTTP requests, refusal of external URLs and redirects; real MCP stdio discovery, dispatch, approval, cleanup | No external Git/database service is configured or validated |
| Dashboard | Actual HTTP server, Node execution of renderer, safe DOM rendering, endpoint handling and headers | Renderer and HTTP behavior; no manual visual review |
| Independent scoring | Trusted fixture checks and scoring-copy integrity, failing baseline fixtures and reference solutions | Tests of scoring infrastructure; not fresh live agent benchmark scores |
| Kernel sandbox | `test_sandbox_live.py` | Requires working Bubblewrap; skipped here |
| SDK HTTP integration | `test_http_pipeline.py` | Requires usable OpenAI SDK; skipped here |
| Live provider smoke and benchmark | `keel.smoke` and `keel-eval` | Live smoke not run; eight benchmark preflights blocked by missing OS sandbox |

## Reproduce the real local demonstration

```bash
python examples/offline_demo.py
keel-dashboard --directory results/demo-runs --results results
```

Open `http://127.0.0.1:8765`. The included demo run was produced by the real harness and real local file-list, HTTP and MCP tools with a scripted provider. The two known demo operations are explicitly preapproved by that script; ordinary CLI users must approve the calls. The recorded usage is unknown (no real model), and the outcome is `no_changes` because it did not edit the fixture. The demo is not a benchmark of reasoning or a live provider test.

## Environment-dependent verification

After a fresh installation, run the full suite again on Linux/WSL2 with working Bubblewrap and a compatible OpenAI SDK. Then run the live provider smoke and all eight benchmark fixtures. The supplied lock file was pruned of the removed optional dependency and checked for valid TOML and matching direct dependencies; dependency downloads/resolution were unavailable here. Use the setup in the README. See `docs/EVALUATION.md` for repeat counts and metrics. The inherited benchmark files and current preflights must not be combined to assert a final-version live-model success rate.
