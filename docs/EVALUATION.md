# Evaluation, benchmarking and observability

## Evaluation layers

| Layer | Evidence | What it does not prove |
|---|---|---|
| Regression tests | Python unit tests, mock inference, real Node-render checks, local HTTP, stdio subprocess tests | General model competence |
| Provider smoke | Real SDK endpoint calls, tool-call format, usage/cache fields, error classification | Correct coding-task solutions |
| OS sandbox checks | Actual writes, network denial, credential hiding, process cleanup on a supported kernel | Universal isolation |
| Independent benchmark | Fresh agent workspace and trusted scoring workspace, actual test exit code or answer regex | Unbounded SWE ability |
| Offline ablations | Deterministic estimates of local prefix stability and observation size | Actual API cache reuse or task success |

The eight fixtures are in `benchmarks/<name>/task.json`: bugfix, feature, debugging, multifile, repair, context, permission and understanding. Some fixtures include a reference solution to validate the independent scorer. For code fixtures with `editable_files`, score only the whitelisted regular files in a new trusted copy of the fixture. The legacy overlay mode restores protected tests but is weaker; `scoring_mode` distinguishes it. Answer fixtures use a specified regex. Forbidden-change checks and self-verification disagreement are recorded. Run the evaluation only with the supported sandbox; offline fixture tests use trusted fixture code in a temporary directory to test scoring mechanics.

## Repeatable experiments

```bash
mkdir -p results/current
for fixture in benchmarks/*/task.json; do
  name=$(basename "$(dirname "$fixture")")
  for i in 1 2 3; do
    keel-eval "$fixture" --label baseline --output "results/current/$name-$i.json"
  done
done
keel-report results/current/*.json
# Optional provider rates in USD per million tokens:
keel-report results/current/*.json --input-price 0.5 --output-price 1.5
```

Use the same model/provider, fixtures, budgets and approval policy for each arm. Compare `--dynamic-prefix`, `--no-subagent`, or `--cap 2000` with a baseline, changing one variable at a time. The report's cost estimate uses the supplied rates and does not model cache discounts. Missing provider usage/rates stay unknown. Exit codes: 0 passed, 1 failed, 3 infrastructure-blocked. Exclude infrastructure-blocked runs from the success-rate denominator; an all-blocked run has no success rate. Model/self-check and independent scores are separate.

## Evidence supplied with this revision

The 15 inherited benchmark files report 15 independent successes across five categories (three runs each). The same files record only five task outcomes of `verified`; six `unverified`, three `blocked`, one `budget_exhausted`. This illustrates why the independent scorer and self-verification must remain distinct. These are **historical uploaded results**, not measurements of the final source. The historical aggregate was recomputed, not rerun. Eight new benchmark attempts were blocked before inference by the missing OS sandbox; `results/current-benchmark-summary.json` therefore reports zero scored runs and null success rate.

The fresh offline experiment records mean local prefix stability of 89.77% for suffix injection versus 35.49% for prefix injection on its synthetic sequence. Bounded observation handling reduces estimated cumulative input by 97.67% and final estimated context size by 98.90% in that synthetic workload. The estimates are mechanism-level only, not provider token bills, cache hit rates or gains in agent task success. The complete reproducible numeric output is in `results/offline-experiments.json`.

## Observability schema

`TaskStarted`, `TaskStateChanged`, `TaskCompleted`/`TaskFailed` correlate by task ID; events include elapsed seconds and wall timestamps. `LLMCallStarted`/`Completed`/`Failed`/`Interrupted` and retries carry call IDs, local request estimates and provider usage when known. `ToolStarted`, `PermissionDecision`, `HumanApproval`, `ToolCompleted`, `ToolInterrupted`, `SubagentToolCall`, `UserInterrupted`, `MCPCallStarted`/`Completed` expose decisions and results. `VerificationStarted`/`Completed`, `RepairStarted`/`Completed`, `VerificationStale` and `WorkspaceDiff` expose environment feedback. The task trace includes bounded result previews; full session transcripts are separate. See the dashboard or JSONL for evidence. The dashboard marks inherited benchmark rows separately; for nested result directories, pass `--results results/current`.
