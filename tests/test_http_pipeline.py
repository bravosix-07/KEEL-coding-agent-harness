"""[real HTTP + real openai SDK, scripted server] Whole pipeline without a model.
Proves wiring (SDK -> retries -> loop -> tools -> events -> smoke), NOT model quality."""
import json, tempfile, threading, unittest
from unittest.mock import MagicMock, patch
try:
    from openai import OpenAI
except ImportError:
    OpenAI = None
from keel import llm, turn, smoke, fakeserver


@unittest.skipIf(OpenAI is None, "OpenAI SDK not installed")
class HttpPipeline(unittest.TestCase):
    def start(self, **kw):
        server, state = fakeserver.serve(0, **kw); self.state = state; threading.Thread(target=server.serve_forever, daemon=True).start(); self.addCleanup(server.shutdown)
        return OpenAI(base_url=f'http://127.0.0.1:{server.server_address[1]}/v1', api_key='dummy', max_retries=0, timeout=10)
    def run_task(self, client):
        d, msgs = tempfile.mkdtemp(), [{'role': 'system', 'content': llm.SYSTEM_PROMPT}]
        with patch.object(llm, 'client', client), patch.object(turn, 'ui', MagicMock()), patch.object(turn.session, 'save'), patch('keel.inference.time.sleep'):
            _, task = turn.run_turn(msgs, 'list the files', directory=d)
        return task, [json.loads(l) for l in task.path.read_text().splitlines()]
    def test_full_turn_over_http(self):
        task, ev = self.run_task(self.start())
        self.assertEqual((task.state, task.outcome), ('COMPLETED', 'no_changes')); self.assertEqual(task.counts['LLMCallStarted'], 2)
        done = [e for e in ev if e['event'] == 'LLMCallCompleted']
        self.assertTrue(all(isinstance(e['usage']['prompt_tokens'], int) for e in done))
        self.assertEqual(done[0]['usage']['cached_tokens'], 0); self.assertGreater(done[1]['usage']['cached_tokens'], 0)   # simulated cache on repeated prefix
        started = [e for e in ev if e['event'] == 'LLMCallStarted']; self.assertGreater(started[1]['prefix']['prefix_fraction'], 0.5)
        tool = [e for e in ev if e['event'] == 'ToolCompleted'][0]; self.assertEqual((tool['tool'], tool['status'], tool['permission']), ('list_files', 'ok', 'allow'))
    def test_rate_limit_retried_over_http(self):
        task, _ = self.run_task(self.start(fail_first=1, fail_status=429)); self.assertEqual(task.counts['LLMCallRetry'], 1); self.assertEqual(task.state, 'COMPLETED')
    def test_auth_error_not_retried_over_http(self):
        task, _ = self.run_task(self.start(fail_first=5, fail_status=401)); self.assertEqual((task.outcome, task.counts['LLMCallRetry']), ('model_error', 0))
    def test_smoke_against_fake_server(self):
        r = smoke.run(self.start(), 'fake'); self.assertTrue(r['required_passed']); self.assertEqual(r['error_classification']['category'], 'MODEL_NOT_FOUND')
        self.assertTrue(r['usage_and_cache']['cached_tokens_reported'])

    def test_extra_body_passthrough(self):
        from keel import config
        with patch.object(config, 'EXTRA_BODY', {'prompt_cache_key': 'keel'}):
            self.run_task(self.start())
        self.assertEqual(self.state.last_request.get('prompt_cache_key'), 'keel')
    def test_no_extra_body_by_default(self):
        self.run_task(self.start()); self.assertNotIn('prompt_cache_key', self.state.last_request)

if __name__ == '__main__': unittest.main()
