"""Revision 3 tests. Category legend (see docs/TESTING.md):
  [unit]     pure functions
  [scripted] real loop/tools with a scripted fake model (NOT evidence of live-model behaviour)
  [mock-sdk] fake SDK client raising realistic exceptions
Nothing here calls a live model or exercises a kernel sandbox."""
import base64, json, os, subprocess, tempfile, unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch
os.environ.setdefault('BASE_URL', 'http://localhost:1/v1'); os.environ.setdefault('API_KEY', 'x')
from keel import (turn, llm, tools, inference, observations, context_budget, context_metrics,
                        failure, config, verification, permissions, compact, history)
from keel.runtime import Task



class Msg:
    def __init__(self, *calls, content=None):
        self.content = content if calls else (content or 'Done')
        self.tool_calls = [SimpleNamespace(id=f'c{i}', function=SimpleNamespace(name=n, arguments=json.dumps(a))) for i, (n, a) in enumerate(calls)]
    def model_dump(self, **kw):
        return {'role': 'assistant', 'content': self.content,
                'tool_calls': [{'id': c.id, 'type': 'function', 'function': vars(c.function)} for c in self.tool_calls]}


def resp(m, usage=True):
    return SimpleNamespace(choices=[SimpleNamespace(message=m)], usage=SimpleNamespace(prompt_tokens=10, completion_tokens=5) if usage else None)


class ApiError(Exception):
    def __init__(self, status, text='boom'):
        super().__init__(text); self.status_code = status


class Harness(unittest.TestCase):
    """Runs run_turn against a scripted client; all UI/session side effects mocked."""
    def run_script(self, script, **kw):
        self.requests = []
        items = list(script)
        def create(**k):
            self.requests.append(json.loads(json.dumps(k['messages'], default=str)))
            item = items.pop(0)
            if isinstance(item, Exception): raise item
            return resp(item)
        client = MagicMock(); client.chat.completions.create.side_effect = create
        d = tempfile.mkdtemp()
        extra = kw.pop('patches', [])
        with patch.object(turn, 'ui', MagicMock()), patch.object(turn.session, 'save'), patch.object(turn, 'snapshot', return_value={}), \
             patch.object(llm, 'client', client), patch.object(tools, 'check', return_value=('allow', None)), \
             patch('keel.inference.time.sleep'), patch('keel.verification.fingerprint', return_value='A'), \
             patch.object(turn, 'fingerprint', return_value=kw.pop('turn_fp', 'A')):
            for e in extra: e.start()
            try:
                self.messages = []
                _, task = turn.run_turn(self.messages, 'do it', directory=d, **kw)
            finally:
                patch.stopall()
        self.events = [json.loads(l) for l in task.path.read_text().splitlines()]
        return task


class FailureTaxonomy(unittest.TestCase):  # [unit]
    def test_categories(self):
        c = failure.classify_verification
        self.assertIsNone(c(0, '3 passed'))
        self.assertEqual(c(0, 'Ran 0 tests in 0.000s\n\nNO TESTS RAN'), 'EMPTY_SUITE')
        self.assertEqual(c(5, ''), 'EMPTY_SUITE')
        self.assertEqual(c(127, 'sh: pytest: command not found'), 'UNAVAILABLE_RUNNER')
        self.assertEqual(c(1, "No module named 'pytest'"), 'UNAVAILABLE_RUNNER')
        self.assertEqual(c(1, '  File "a.py"\nSyntaxError: invalid'), 'SYNTAX_ERROR')
        self.assertEqual(c(1, 'FAIL: test_x\nAssertionError'), 'TEST_FAILURE')
        self.assertEqual(c(1, '', timed_out=True), 'TIMEOUT')
        self.assertEqual(c(None, '', denied=True), 'PERMISSION_ERROR')
    def test_real_unittest_empty_suite_exit_code(self):
        d = tempfile.mkdtemp()
        p = subprocess.run(['python', '-m', 'unittest', 'discover'], cwd=d, capture_output=True, text=True)
        self.assertEqual(failure.classify_verification(p.returncode, p.stdout + p.stderr), 'EMPTY_SUITE')


class VerificationResults(unittest.TestCase):  # [scripted]
    def run_v(self, rc, out):
        with patch('keel.verification.sandbox.run', return_value=subprocess.CompletedProcess([], rc, out, '')):
            return json.loads(verification.verify_project('t'))
    def test_empty_suite_is_not_a_pass(self):
        r = self.run_v(0, 'Ran 0 tests in 0.0s'); self.assertEqual((r['status'], r['category']), ('unverified', 'EMPTY_SUITE'))
    def test_missing_runner_is_blocked(self):
        r = self.run_v(127, 'x: command not found'); self.assertEqual(r['status'], 'blocked')
    def test_permission_denied_is_blocked(self):
        with patch('keel.verification.sandbox.run', side_effect=PermissionError('no sandbox')):
            r = json.loads(verification.verify_project('t'))
        self.assertEqual((r['status'], r['category']), ('blocked', 'PERMISSION_ERROR'))
    def test_result_carries_fingerprint_and_task_binding(self):
        t = Task('x', tempfile.mkdtemp()); t.transition('PLANNING'); tok = __import__('keel.runtime', fromlist=['ACTIVE']).ACTIVE.set(t)
        try:
            with patch('keel.verification.fingerprint', return_value='FP1'):
                r = self.run_v(0, '2 passed')
        finally: __import__('keel.runtime', fromlist=['ACTIVE']).ACTIVE.reset(tok)
        self.assertEqual(r['workspace_fingerprint'], 'FP1'); self.assertEqual(t.verified_fingerprint, 'FP1')


class Observations(unittest.TestCase):  # [unit]
    def test_validate(self):
        s = {'parameters': {'type': 'object', 'properties': {'path': {'type': 'string'}, 'n': {'type': 'integer'}}, 'required': ['path']}}
        v = observations.validate_args
        self.assertIsNone(v({'path': 'a', 'n': 1}, s))
        self.assertIn('missing', v({}, s)); self.assertIn('must be string', v({'path': 3}, s))
        self.assertIn('must be integer', v({'path': 'a', 'n': True}, s)); self.assertIn('unexpected', v({'path': 'a', 'z': 1}, s))
    def test_dispatch_rejects_bad_args(self):
        call = SimpleNamespace(id='1', function=SimpleNamespace(name='read_file', arguments='{"path": 5}'))
        self.assertIn('invalid arguments', tools.execute(call)[1])
    def test_classify(self):
        c = observations.classify_result
        self.assertEqual(c('Blocked by policy: x'), ('blocked', 'POLICY_DENIED')); self.assertEqual(c('The user denied this tool call.'), ('denied', 'USER_DENIED'))
        self.assertEqual(c('Error: no tool named x')[1], 'UNKNOWN_TOOL'); self.assertEqual(c('Timed out after 60s')[1], 'TIMEOUT')
        self.assertEqual(c('fine'), ('ok', None))
    def test_pairing(self):
        m = [{'role': 'assistant', 'tool_calls': [{'id': 'a'}, {'id': 'b'}]}, {'role': 'tool', 'tool_call_id': 'a', 'content': 'r'}]
        self.assertEqual(len(observations.tool_pairing_errors(m)), 1)
        self.assertEqual(observations.repair_pairing(m), 1); self.assertEqual(observations.tool_pairing_errors(m), [])


class InferenceErrors(unittest.TestCase):  # [mock-sdk]
    def test_classify(self):
        c = inference.classify
        self.assertEqual(c(ApiError(401)), ('AUTH', False)); self.assertEqual(c(ApiError(429)), ('RATE_LIMIT', True))
        self.assertEqual(c(ApiError(503)), ('SERVER_ERROR', True)); self.assertEqual(c(TimeoutError()), ('TIMEOUT', True))
        self.assertEqual(c(ApiError(400, 'maximum context length exceeded'))[0], 'CONTEXT_OVERFLOW')
        self.assertEqual(c(ApiError(400, 'tools are not supported by this model'))[0], 'UNSUPPORTED_CAPABILITY')
        self.assertEqual(c(ApiError(404))[0], 'MODEL_NOT_FOUND')
    def test_bounded_retries(self):
        calls = []
        def fn():
            calls.append(1); raise ApiError(429)
        with self.assertRaises(inference.LLMError) as cm: inference.call_with_retries(fn, 2, sleep=lambda s: None)
        self.assertEqual(len(calls), 3); self.assertEqual(cm.exception.category, 'RATE_LIMIT')
    def test_auth_not_retried(self):
        calls = []
        def fn():
            calls.append(1); raise ApiError(401)
        with self.assertRaises(inference.LLMError): inference.call_with_retries(fn, 5, sleep=lambda s: None)
        self.assertEqual(len(calls), 1)
    def test_malformed_and_missing_usage(self):
        with self.assertRaises(inference.LLMError): inference.check_response(SimpleNamespace(choices=[]))
        u = inference.normalize_usage(SimpleNamespace(usage=None))
        self.assertTrue(all(v is None for v in u.values()))   # unknown stays unknown, never 0


class ContextBudget(unittest.TestCase):  # [unit]
    def test_components_include_tool_schemas(self):
        msgs = [{'role': 'system', 'content': 's' * 400}, {'role': 'user', 'content': 'hi'}, {'role': 'tool', 'tool_call_id': 'x', 'content': 'o' * 800},
                {'role': 'user', 'content': '<env>time</env>'}]
        m = context_budget.measure(msgs, [{'big': 'x' * 4000}])
        c = m['components']
        self.assertGreater(c['tool_schemas'], 900); self.assertGreater(c['tool_observations'], 190); self.assertGreater(c['dynamic'], 0)
        self.assertEqual(m['est_tokens'], sum(c.values()))
    def test_fit_request_counts_tools_and_preserves_pairing(self):
        msgs = [{'role': 'system', 'content': 's'}, {'role': 'assistant', 'content': None, 'tool_calls': [{'id': 'a'}]},
                {'role': 'tool', 'tool_call_id': 'a', 'content': 'x' * 4000}]
        with patch.object(config, 'CONTEXT_WINDOW', 3000), patch.object(config, 'REQUEST_RESERVE', 100):
            self.assertEqual(context_budget.fit_request(msgs, []), 0)            # fits without schemas
            self.assertEqual(context_budget.fit_request(msgs, [{'t': 'y' * 8000}]), 1)  # schemas push it over
        self.assertEqual(observations.tool_pairing_errors(msgs), [])
    def test_fit_can_drop_capped_observations_when_late_context_pushes_over_budget(self):
        msgs = [{"role":"system","content":"s"}, {"role":"assistant","tool_calls":[{"id":"x"}]}, {"role":"tool","tool_call_id":"x","content":"a"*4000+history.TRIMMED}, {"role":"user","content":"<env>"+"b"*4000+"</env>"}]
        with patch.object(config,"CONTEXT_WINDOW",1800), patch.object(config,"REQUEST_RESERVE",100):
            self.assertEqual(context_budget.fit_request(msgs, []), 1)
        self.assertEqual(observations.tool_pairing_errors(msgs), [])
    def test_prefix_tracker_suffix_vs_prefix_injection(self):
        sysm = {'role': 'system', 'content': 'S' * 1000}
        hist = [sysm]
        def run(place_prefix):
            tr, fr = context_budget.PrefixTracker(), []
            h = [sysm]
            for i in range(6):
                inj = {'role': 'user', 'content': f'<env>time {i}</env>'}
                req = ([h[0], inj] + h[1:]) if place_prefix else h + [inj]
                fr.append(tr.compare(req)['prefix_fraction'])
                h += [{'role': 'user', 'content': f'q{i}' * 50}, {'role': 'assistant', 'content': f'a{i}' * 50}]
            return fr[2:]   # turn 1 compares against a request whose last slot was the old injection
        suffix, prefix = run(False), run(True)
        self.assertGreater(min(suffix), 0.5); self.assertLess(max(prefix), min(suffix))
    def test_streams_are_separate(self):
        tr = context_budget.PrefixTracker()
        tr.compare([{'role': 'system', 'content': 'A'}, {'role': 'user', 'content': 'x'}])
        r = tr.compare([{'role': 'system', 'content': 'B'}, {'role': 'user', 'content': 'x'}])
        self.assertTrue(r['first_in_stream'])


class CompactionMetrics(unittest.TestCase):  # [unit]
    def test_retention_and_ratio(self):
        before = [{'role': 'system', 'content': 's'}, {'role': 'user', 'content': 'Fix the parser bug in module'},
                  {'role': 'assistant', 'content': None, 'tool_calls': [{'id': '1', 'function': {'name': 'read_file', 'arguments': '{"path": "src/a.py"}'}},
                                                                         {'id': '2', 'function': {'name': 'read_file', 'arguments': '{"path": "src/b.py"}'}}]}]
        after = [{'role': 'user', 'content': '<summary>Fix the parser bug in module; touched src/a.py</summary>'}]
        r = context_metrics.retention(before, after)
        self.assertEqual((r['paths_before'], r['paths_retained'], r['goal_retained']), (2, 1, True)); self.assertEqual(r['path_retention'], .5)
        self.assertIn('compression_ratio', context_metrics.compaction_record(before, after))
    def test_compaction_uses_lazy_client(self):   # regression: `from .llm import client` froze None
        fake = MagicMock(); fake.chat.completions.create.return_value = SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content='SUM'))])
        with patch.object(llm, 'client', fake):
            self.assertEqual(compact.summarize([{'role': 'user', 'content': 'x'}]), 'SUM')


class SecurityPolicy(unittest.TestCase):  # [unit]
    def test_secret_paths_denied(self):
        for c in ['cat ~/.ssh/id_rsa', 'cat /home/u/.aws/credentials', 'head -c 9 /proc/1/environ', 'cat ~/.agents/env']:
            self.assertEqual(permissions.decide(c), 'deny', c)


class LoopBehaviour(Harness):  # [scripted]
    def test_llm_auth_error_is_model_error_not_retried(self):
        t = self.run_script([ApiError(401)])
        self.assertEqual((t.state, t.outcome), ('FAILED', 'model_error')); self.assertEqual(t.counts['LLMCallRetry'], 0)
        self.assertEqual(t.counts['LLMCallFailed'], 1)
    def test_transient_error_retried_then_succeeds_and_events_correlate(self):
        t = self.run_script([ApiError(429), Msg()])
        self.assertEqual((t.state, t.outcome), ('COMPLETED', 'no_changes')); self.assertEqual(t.counts['LLMCallRetry'], 1)
        started = [e for e in self.events if e['event'] == 'LLMCallStarted'][0]
        done = [e for e in self.events if e['event'] == 'LLMCallCompleted'][0]
        self.assertEqual(started['call_id'], done['call_id']); self.assertIn('components', started); self.assertIn('latency', done)
    def test_context_overflow_recovery_once(self):
        t = self.run_script([ApiError(400, 'maximum context length is exceeded'), Msg()])
        self.assertEqual(t.counts['ContextOverflowRecovery'], 1); self.assertEqual(t.state, 'COMPLETED')
    def test_overflow_twice_fails(self):
        t = self.run_script([ApiError(400, 'context_length_exceeded')] * 2)
        self.assertEqual(t.outcome, 'model_error')
    def test_tool_budget_exhaustion_keeps_history_valid(self):
        t = self.run_script([Msg(('list_files', {'path': '.'}), ('list_files', {'path': '.'}))], max_tool_calls=1,
                            patches=[patch.dict(tools.TOOLS, {'list_files': lambda path: 'a'})])
        self.assertEqual(t.outcome, 'budget_exhausted'); self.assertEqual(observations.tool_pairing_errors(self.messages), [])
        self.assertIn('budget', self.messages[-1]['content'])
    def test_llm_budget_exhaustion(self):
        t = self.run_script([Msg(('list_files', {'path': '.'}))] * 2, max_calls=2, patches=[patch.dict(tools.TOOLS, {'list_files': lambda path: 'a'})])
        self.assertEqual(t.outcome, 'budget_exhausted'); self.assertEqual(t.counts['LLMCallStarted'], 2)
    def test_time_budget(self):
        t = self.run_script([Msg()], max_seconds=-1); self.assertEqual(t.outcome, 'budget_exhausted'); self.assertEqual(t.counts['LLMCallStarted'], 0)
    def test_interrupt_leaves_valid_history(self):
        t = self.run_script([Msg(('list_files', {'path': '.'}))], patches=[patch.object(turn, 'execute', side_effect=KeyboardInterrupt)])
        self.assertEqual((t.state, t.outcome), ('FAILED', 'interrupted')); self.assertEqual(observations.tool_pairing_errors(self.messages), [])
    def test_stale_verification_voids_pass(self):
        w = patch.dict(tools.TOOLS, {'write_file': lambda **k: 'Wrote x'})
        with patch('keel.verification.sandbox.run', return_value=subprocess.CompletedProcess([], 0, '1 passed', '')):
            t = self.run_script([Msg(('write_file', {'path': 'x', 'content': 'c'})), Msg(('verify_project', {'command': 'pytest'})), Msg(), Msg()],
                                turn_fp='DIFFERENT', patches=[w])
        self.assertEqual(t.counts['VerificationStale'], 1); self.assertEqual((t.state, t.outcome), ('FAILED', 'unverified'))
    def test_fresh_verification_completes_verified(self):
        w = patch.dict(tools.TOOLS, {'write_file': lambda **k: 'Wrote x'})
        with patch('keel.verification.sandbox.run', return_value=subprocess.CompletedProcess([], 0, '1 passed', '')):
            t = self.run_script([Msg(('write_file', {'path': 'x', 'content': 'c'})), Msg(('verify_project', {'command': 'pytest'})), Msg()], patches=[w])
        self.assertEqual((t.state, t.outcome), ('COMPLETED', 'verified'))
    def test_blocked_verification_is_distinct_outcome(self):
        w = patch.dict(tools.TOOLS, {'write_file': lambda **k: 'Wrote x'})
        with patch('keel.verification.sandbox.run', side_effect=PermissionError('no sandbox')):
            t = self.run_script([Msg(('write_file', {'path': 'x', 'content': 'c'})), Msg(('verify_project', {'command': 'pytest'})), Msg(), Msg()], patches=[w])
        self.assertEqual((t.state, t.outcome), ('FAILED', 'blocked'))
    def test_empty_suite_is_unverified(self):
        w = patch.dict(tools.TOOLS, {'write_file': lambda **k: 'Wrote x'})
        with patch('keel.verification.sandbox.run', return_value=subprocess.CompletedProcess([], 5, 'NO TESTS RAN', '')):
            t = self.run_script([Msg(('write_file', {'path': 'x', 'content': 'c'})), Msg(('verify_project', {'command': 'pytest'})), Msg(), Msg()], patches=[w])
        self.assertEqual(t.outcome, 'unverified')
    def test_readonly_bash_does_not_spend_repair(self):
        fails = subprocess.CompletedProcess([], 1, '1 failed', '')
        w = patch.dict(tools.TOOLS, {'write_file': lambda **k: 'Wrote x', 'bash': lambda command: 'ok'})
        with patch('keel.verification.sandbox.run', side_effect=[fails, subprocess.CompletedProcess([], 0, '1 passed', '')]):
            t = self.run_script([Msg(('write_file', {'path': 'x', 'content': 'a'})), Msg(('verify_project', {'command': 'pytest'})),
                                 Msg(('bash', {'command': 'cat x'})), Msg(('write_file', {'path': 'x', 'content': 'b'})),
                                 Msg(('verify_project', {'command': 'pytest'})), Msg()], max_repairs=1, patches=[w])
        self.assertEqual(t.counts['RepairStarted'], 1); self.assertEqual(t.state, 'COMPLETED')
    def test_mutating_bash_blocked_after_repair_limit(self):
        w = patch.dict(tools.TOOLS, {'write_file': lambda **k: 'Wrote x', 'bash': lambda command: 'ran'})
        with patch('keel.verification.sandbox.run', return_value=subprocess.CompletedProcess([], 1, '1 failed', '')):
            t = self.run_script([Msg(('write_file', {'path': 'x', 'content': 'a'})), Msg(('verify_project', {'command': 'pytest'})),
                                 Msg(('bash', {'command': 'touch evil'})), Msg()], max_repairs=0, patches=[w])
        tool_msgs = [m for m in self.messages if m['role'] == 'tool']
        self.assertIn('repair limit', tool_msgs[-1]['content']); self.assertEqual(t.state, 'FAILED')
    def test_tool_events_have_ids_status_duration_permission(self):
        self.run_script([Msg(('list_files', {'path': '.'})), Msg()], patches=[patch.dict(tools.TOOLS, {'list_files': lambda path: 'a'})])
        e = [x for x in self.events if x['event'] == 'ToolCompleted'][0]
        self.assertEqual((e['tool_call_id'], e['status'], e['permission']), ('c0', 'ok', 'allow')); self.assertIsInstance(e['duration'], float)
        s = [x for x in self.events if x['event'] == 'ToolStarted'][0]; self.assertTrue(s['llm_call_id'].startswith('llm-'))
    def test_dynamic_prefix_ablation_moves_injection(self):
        self.run_script([Msg()], dynamic_at_prefix=True); self.assertTrue(self.requests[0][1]['content'].startswith('<env>'))
    def test_default_places_injection_last(self):
        self.run_script([Msg()]); self.assertTrue(self.requests[0][-1]['content'].startswith('<env>'))


if __name__ == '__main__': unittest.main()


class SmokeTool(unittest.TestCase):   # [mock-sdk] exercises the smoke script logic only; NOT a live check
    def test_report_shape_with_fake_client(self):
        from keel import smoke
        tool_call = SimpleNamespace(function=SimpleNamespace(arguments='{"a": 17, "b": 25}'))
        def create(**kw):
            if kw['model'].endswith('-does-not-exist'): raise ApiError(404)
            if kw.get('tools'): return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(tool_calls=[tool_call]))], usage=None)
            return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(tool_calls=None, content='ok'))],
                                   usage=SimpleNamespace(prompt_tokens=5, completion_tokens=1, prompt_tokens_details=SimpleNamespace(cached_tokens=3)))
        client = MagicMock(); client.chat.completions.create.side_effect = create
        r = smoke.run(client, 'm')
        self.assertTrue(r['required_passed']); self.assertEqual(r['usage_and_cache']['second']['cached_tokens'], 3)
        self.assertEqual(r['error_classification']['category'], 'MODEL_NOT_FOUND')
    def test_failure_is_reported_not_raised(self):
        from keel import smoke
        client = MagicMock(); client.chat.completions.create.side_effect = ApiError(401)
        r = smoke.run(client, 'm'); self.assertFalse(r['required_passed']); self.assertEqual(r['basic_completion']['category'], 'AUTH')
