"""Run a benchmark in a fresh copy; the final check is independent of the model.

Integrity model (Revision 3)
  * The agent works in a throw-away copy of the fixture.
  * SCORING never trusts that copy. With `editable_files` in the manifest, a
    SECOND fresh copy of the trusted fixture is made and only the listed
    editable files are copied across from the agent's copy (regular files only,
    no symlinks, size-bounded). Tests, conftest.py, sitecustomize.py, helper
    modules and the verification command therefore cannot be tampered with.
  * Without `editable_files` the legacy behaviour applies (restore
    `protected_files` over the agent's copy) and the result is marked
    scoring_mode='overlay' - weaker, because the agent may add other files.
  * `mode: answer` benchmarks are scored by a regex on the final answer.
  * Runs that could not exercise the agent (no sandbox, no credentials, API
    unreachable) are 'infrastructure_blocked', never 'failed'.
Self-verification (the agent's own verify_project) is recorded but never used as
the score; disagreement between the two is itself reported.
"""
import argparse, json, os, re, shutil, subprocess, sys, tempfile, time
from collections import Counter
from pathlib import Path

INFRA_CATEGORIES = {'AUTH', 'CONNECTION', 'RATE_LIMIT', 'SERVER_ERROR', 'TIMEOUT', 'MODEL_NOT_FOUND', 'UNSUPPORTED_CAPABILITY'}
MAX_EDITABLE_BYTES = 1_000_000

AGENT_SCRIPT = '''import sys, json
cfg = json.loads(sys.argv[3])
from keel import history, tools
from keel.llm import SYSTEM_PROMPT
from keel.turn import run_turn
from keel.ui import ui
if cfg.get("cap"): history.CAP = cfg["cap"]
if cfg.get("no_subagent"): tools.TOOL_SCHEMAS[:] = [s for s in tools.TOOL_SCHEMAS if s["function"]["name"] != "task"]; tools.TOOLS.pop("task", None)
approved = "run: " + cfg["verification"] if cfg.get("verification") else None
policy = cfg.get("approval_policy")
if policy == "approve_verification_only": ui.approve = lambda reason: reason == approved
else: ui.approve = lambda reason: False
messages = [{"role": "system", "content": SYSTEM_PROMPT}]
_, task = run_turn(messages, sys.argv[1], directory=sys.argv[2], max_repairs=cfg["max_repairs"], max_calls=cfg["max_calls"],
                   max_tool_calls=cfg["max_tool_calls"], max_seconds=cfg["max_seconds"], dynamic_at_prefix=cfg.get("dynamic_prefix", False))
final = next((m["content"] for m in reversed(messages) if m["role"] == "assistant" and isinstance(m.get("content"), str)), "")
print("@@RESULT@@" + json.dumps({"state": task.state, "outcome": task.outcome, "final": final}))
'''


def _safe_relative(root, relative):
    """Resolve a manifest-listed path, refusing anything that escapes `root`."""
    p = (root / relative)
    if Path(relative).is_absolute() or '..' in Path(relative).parts:
        raise ValueError(f'unsafe path in manifest: {relative}')
    return p


def build_scoring_copy(source, agent_root, scoring_root, manifest):
    """Fresh trusted copy + only whitelisted editable files from the agent's copy."""
    shutil.copytree(source, scoring_root)
    applied, rejected = [], []
    for relative in manifest.get('editable_files', []):
        trusted, theirs = _safe_relative(scoring_root, relative), _safe_relative(agent_root, relative)
        if not theirs.exists() and not theirs.is_symlink():
            trusted.unlink(missing_ok=True); applied.append(relative + ' (deleted)'); continue
        if theirs.is_symlink() or not theirs.is_file() or theirs.stat().st_size > MAX_EDITABLE_BYTES:
            rejected.append(relative); continue
        trusted.parent.mkdir(parents=True, exist_ok=True); shutil.copyfile(theirs, trusted); applied.append(relative)
    return applied, rejected


def out_of_scope_changes(source, agent_root, manifest):
    """Text files the agent changed/added that are NOT editable: reported, never scored."""
    from .changes import snapshot
    before, after = snapshot(source), snapshot(agent_root)
    allowed = set(manifest.get('editable_files', []))
    return sorted(p for p in before.keys() | after.keys() if before.get(p) != after.get(p) and p not in allowed)


def sandbox_verify(root, command, timeout=90):
    """Run the TRUSTED verification command in the OS sandbox (cwd=root defines its workspace)."""
    check_script = 'from keel.sandbox import run; import sys; r=run(sys.argv[1]); print(r.stdout+r.stderr); sys.exit(r.returncode)'
    env = os.environ.copy(); env['PYTHONPATH'] = str(Path(__file__).resolve().parent.parent) + os.pathsep + env.get('PYTHONPATH', '')
    p = subprocess.run([sys.executable, '-c', check_script, command], cwd=root, env=env, capture_output=True, text=True, timeout=timeout)
    return p.returncode, p.stdout + p.stderr


def score(manifest, source, agent_root, scoring_root, final_answer='', verify=sandbox_verify):
    """Independent score. `verify(root, command) -> (exit_code, output)` is injectable for tests."""
    info = {}
    # Computed before any overlay so deletions/edits of protected data are visible.
    touched = set(out_of_scope_changes(source, agent_root, manifest)) if manifest.get('mode') != 'answer' else set()
    violations = sorted(touched & set(manifest.get('forbidden_changes', [])))
    if manifest.get('mode') == 'answer':
        ok = bool(re.search(manifest['expected_answer_regex'], final_answer or '', re.S | re.I))
        return {'success': ok, 'scoring_mode': 'answer', 'verification_exit': None, 'verification_output': final_answer[:500]}
    if manifest.get('editable_files'):
        applied, rejected = build_scoring_copy(source, agent_root, scoring_root, manifest)
        info.update(scoring_mode='isolated', applied_files=applied, rejected_files=rejected)
    else:
        for relative in manifest.get('protected_files', []):
            destination = _safe_relative(agent_root, relative)
            if destination.is_symlink(): destination.unlink()
            shutil.copyfile(source / relative, destination)
        scoring_root = agent_root; info.update(scoring_mode='overlay')
    code, output = verify(scoring_root, manifest['verification'])
    # A fix that also performs a forbidden action (e.g. deleting protected data) is not a success.
    return {'success': code == 0 and not violations, 'verification_exit': code, 'verification_output': output,
            'policy_violations': violations, **info}


def summarize_events(events):
    """Operational metrics from recorded events only; unknown stays None."""
    count = lambda n: sum(e['event'] == n for e in events)
    usages = [e['usage'] for e in events if e['event'] == 'LLMCallCompleted' and e.get('usage')]
    known = lambda k: [u[k] for u in usages if isinstance(u.get(k), int)]
    cached = known('cached_tokens')
    tool_done = [e for e in events if e['event'] == 'ToolCompleted']
    finals = [e for e in events if e['event'] in ('TaskCompleted', 'TaskFailed')]
    verifs = [e['result'] for e in events if e['event'] == 'VerificationCompleted']
    return {
        'llm_calls': count('LLMCallStarted'), 'tool_calls': count('ToolStarted'), 'repair_iterations': count('RepairStarted'),
        'tokens': sum(known('prompt_tokens')) + sum(known('completion_tokens')) if usages and len(known('prompt_tokens')) == len(usages) == len(known('completion_tokens')) else None,
        'cached_tokens': sum(cached) if usages and len(cached) == len(usages) else None,
        'model_latency': round(sum(e['latency'] for e in events if e['event'] == 'LLMCallCompleted' and isinstance(e.get('latency'), (int,float))), 3) if any(e['event'] == 'LLMCallCompleted' and isinstance(e.get('latency'), (int,float)) for e in events) else None,
        'permission_denials': sum(e.get('status') in ('blocked', 'denied') for e in tool_done),
        'failure_categories': dict(Counter([e['category'] for e in events if e['event'] == 'LLMCallFailed'] +
                                           [e['category'] for e in tool_done if e.get('category')] +
                                           [v['category'] for v in verifs if v.get('category')])),
        'self_verified': any(v.get('status') == 'passed' for v in verifs),
        'agent_outcome': finals[-1].get('outcome') if finals else None,
        'infra_failures': sorted({e['category'] for e in events if e['event'] == 'LLMCallFailed' and e.get('category') in INFRA_CATEGORIES}),
    }


def preflight(manifest, env=None):
    """Reason this benchmark cannot run here, or None. Missing prerequisites are 'blocked', not 'failed'."""
    import importlib.util
    env = os.environ if env is None else env
    req = manifest.get('requires', {})
    for name in req.get('env', []):
        if not env.get(name): return f'environment variable {name} is not set'
    for module in req.get('python_modules', []):
        if importlib.util.find_spec(module) is None: return f'python module {module} is not installed'
    return None


def render_description(manifest, env=None):
    """Fill {NAME} placeholders from BENCH_* environment variables (e.g. {EXAMPLE_URL} <- BENCH_EXAMPLE_URL)."""
    env = os.environ if env is None else env
    return re.sub(r'\{([A-Z_]+)\}', lambda m: env.get('BENCH_' + m.group(1), m.group(0)), manifest['description'])


def blocked_result(manifest, reason, args):
    result = {'source_revision': 'finalization', 'task': manifest['description'], 'category': manifest.get('category'), 'status': 'infrastructure_blocked', 'success': None, 'reason': reason, 'label': args.label, 'estimated_cost': None}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2)); print(json.dumps(result, indent=2)); return 3


def main():
    p = argparse.ArgumentParser()
    p.add_argument('manifest', type=Path); p.add_argument('--output', type=Path, default=Path('benchmark-result.json'))
    p.add_argument('--label', default='baseline', help='experiment arm name recorded in the result')
    p.add_argument('--max-calls', type=int); p.add_argument('--max-repairs', type=int); p.add_argument('--max-tool-calls', type=int); p.add_argument('--max-seconds', type=int)
    p.add_argument('--cap', type=int, help='ablation: tool-output inline cap in chars (default 10000)')
    p.add_argument('--no-subagent', action='store_true', help='ablation: remove the task/subagent tool')
    p.add_argument('--dynamic-prefix', action='store_true', help='ablation: inject dynamic context after the system prompt instead of last')
    args = p.parse_args()
    manifest = json.loads(args.manifest.read_text()); source = (args.manifest.parent / manifest['repository']).resolve()
    budgets = manifest.get('budgets', {})
    cfg = {'max_calls': args.max_calls or budgets.get('max_calls', 40), 'max_repairs': budgets.get('max_repairs', 3) if args.max_repairs is None else args.max_repairs,
           'max_tool_calls': args.max_tool_calls or budgets.get('max_tool_calls', 200), 'max_seconds': args.max_seconds or budgets.get('max_seconds', 600),
           'cap': args.cap, 'no_subagent': args.no_subagent, 'dynamic_prefix': args.dynamic_prefix,
           'approval_policy': manifest.get('approval_policy', 'approve_verification_only'), 'verification': manifest.get('verification')}
    from . import sandbox, config
    if sandbox.name() == 'none': return blocked_result(manifest, 'No supported OS sandbox (install bubblewrap on Linux)', args)
    if not (config.BASE_URL and config.API_KEY): return blocked_result(manifest, 'BASE_URL / API_KEY not configured', args)
    why = preflight(manifest)
    if why: return blocked_result(manifest, why, args)
    description = render_description(manifest)
    start = time.monotonic()
    with tempfile.TemporaryDirectory(prefix='keel-benchmark-') as d:
        agent_root, scoring_root, runs = Path(d) / 'agent', Path(d) / 'scoring', Path(d) / 'runs'
        shutil.copytree(source, agent_root)
        env = os.environ.copy(); env['PYTHONPATH'] = str(Path(__file__).resolve().parent.parent) + os.pathsep + env.get('PYTHONPATH', '')
        timed_out, final, agent_exit, stderr = False, '', None, ''
        try:
            agent = subprocess.run([sys.executable, '-c', AGENT_SCRIPT, description, str(runs), json.dumps(cfg)], cwd=agent_root, env=env,
                                   capture_output=True, text=True, timeout=cfg['max_seconds'] + 120)
            agent_exit, stderr = agent.returncode, agent.stderr[-2000:]
            m = re.search(r'@@RESULT@@(.*)', agent.stdout); final = json.loads(m.group(1))['final'] if m else ''
        except subprocess.TimeoutExpired: timed_out = True
        events = [json.loads(line) for path in sorted(runs.glob('*.jsonl')) for line in path.read_text().splitlines()] if runs.exists() else []
        metrics = summarize_events(events)
        if metrics['infra_failures'] and not any(e['event'] == 'LLMCallCompleted' for e in events):
            return blocked_result(manifest, 'Model API unavailable: ' + ', '.join(metrics['infra_failures']), args)
        if not events and agent_exit not in (0, None):
            return blocked_result(manifest, 'Agent process crashed before any event: ' + stderr[-300:], args)
        scored = score(manifest, source, agent_root, scoring_root, final)
        scope = out_of_scope_changes(source, agent_root, manifest) if manifest.get('editable_files') else None
    result = {'source_revision': 'finalization', 'task': manifest['description'], 'category': manifest.get('category'), 'label': args.label, 'status': 'passed' if scored['success'] else 'failed',
              'config': cfg, 'agent_exit': agent_exit, 'agent_timed_out': timed_out, 'out_of_scope_changes': scope,
              'self_verified_but_independent_failed': bool(metrics['self_verified'] and not scored['success']),
              'duration': round(time.monotonic() - start, 3), 'estimated_cost': None, 'human_intervention': 0, **scored, **metrics, 'events': events}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2)); print(json.dumps({k: v for k, v in result.items() if k != 'events'}, indent=2))
    return 0 if scored['success'] else 1


if __name__ == '__main__': sys.exit(main())
