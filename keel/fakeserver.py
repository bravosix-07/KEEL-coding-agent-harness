"""A scripted OpenAI-compatible server for dry runs. NOT a model.

    python -m keel.fakeserver --port 8999 [--fail-first 1 --fail-status 429]
    BASE_URL=http://127.0.0.1:8999/v1 API_KEY=dummy MODEL=fake keel

It lets you exercise the real CLI, the real `openai` SDK over real HTTP, retries,
usage/cached-token telemetry, the dashboard and `keel.smoke` with no
credentials and no cost. Behaviour is fixed and trivial:
  * request offers an `add` tool          -> returns a tool call add(17, 25)   (smoke test)
  * last message is a user message        -> calls list_files on "."
  * last message is a tool result         -> final text answer
  * model name ends with -does-not-exist  -> 404
  * a system prompt seen before           -> reports half the prompt as cached (simulated)
Passing this proves wiring only; it says nothing about any real model.
"""
import argparse, json, threading, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


class FakeState:
    def __init__(self, fail_first=0, fail_status=429):
        self.last_request = None; self.fail_first, self.fail_status, self.seen_prefixes, self.requests, self.lock = fail_first, fail_status, set(), 0, threading.Lock()


def make_handler(state):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *a): pass
        def _send(self, status, body):
            data = json.dumps(body).encode(); self.send_response(status); self.send_header('Content-Type', 'application/json')
            self.send_header('Content-Length', str(len(data))); self.end_headers(); self.wfile.write(data)
        def do_POST(self):
            req = json.loads(self.rfile.read(int(self.headers.get('Content-Length', 0))) or b'{}')
            with state.lock:
                state.requests += 1; state.last_request = req
                if state.fail_first > 0:
                    state.fail_first -= 1
                    return self._send(state.fail_status, {'error': {'message': 'scripted failure', 'type': 'fake_error'}})
            if not self.path.endswith('/chat/completions'): return self._send(404, {'error': {'message': 'not found'}})
            if str(req.get('model', '')).endswith('-does-not-exist'): return self._send(404, {'error': {'message': 'model not found'}})
            msgs, tools = req.get('messages', []), req.get('tools') or []
            # The harness appends a late-injected <env> user message after every tool result; look past it.
            def injected(m):
                c = m.get('content'); c = c[0].get('text', '') if isinstance(c, list) and c else c
                return m.get('role') == 'user' and isinstance(c, str) and c.startswith('<env>')
            real = [m for m in msgs if not injected(m)]
            last = real[-1] if real else {}
            text = json.dumps(msgs)
            prompt_tokens = max(1, len(text) // 4)
            key = hash(json.dumps(msgs[:1]))
            with state.lock:
                cached = prompt_tokens // 2 if key in state.seen_prefixes else 0; state.seen_prefixes.add(key)
            call = None
            if any(t['function']['name'] == 'add' for t in tools): call = ('add', {'a': 17, 'b': 25})
            elif last.get('role') == 'user' and isinstance(last.get('content'), (str, list)) and any(t['function']['name'] == 'list_files' for t in tools): call = ('list_files', {'path': '.'})
            message = {'role': 'assistant', 'content': None if call else 'Done (answer from the fake server).'}
            if call: message['tool_calls'] = [{'id': f'call_{state.requests}', 'type': 'function', 'function': {'name': call[0], 'arguments': json.dumps(call[1])}}]
            time.sleep(0.05)
            self._send(200, {'id': f'fake-{state.requests}', 'object': 'chat.completion', 'created': int(time.time()), 'model': req.get('model'),
                             'choices': [{'index': 0, 'message': message, 'finish_reason': 'tool_calls' if call else 'stop'}],
                             'usage': {'prompt_tokens': prompt_tokens, 'completion_tokens': 12, 'total_tokens': prompt_tokens + 12, 'prompt_tokens_details': {'cached_tokens': cached}}})
    return Handler


def serve(port=0, **kw):
    state = FakeState(**kw); server = ThreadingHTTPServer(('127.0.0.1', port), make_handler(state)); return server, state


def main():
    p = argparse.ArgumentParser(); p.add_argument('--port', type=int, default=8999); p.add_argument('--fail-first', type=int, default=0); p.add_argument('--fail-status', type=int, default=429)
    a = p.parse_args(); server, _ = serve(a.port, fail_first=a.fail_first, fail_status=a.fail_status)
    print(f'Fake OpenAI server on http://127.0.0.1:{a.port}/v1  (Ctrl+C to stop)'); server.serve_forever()


if __name__ == '__main__': main()
