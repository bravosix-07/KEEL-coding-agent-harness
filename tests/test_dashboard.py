"""[real-tool] Dashboard: render code executed in Node against a fake DOM, and the live HTTP server."""
import json, re, shutil, socket, subprocess, sys, tempfile, time, unittest, urllib.request
from pathlib import Path
from keel import dashboard

HARNESS = r'''
function El(tag){this.tag=tag;this.children=[];this.style={};this.nodeType=1;this._t='';this.className='';}
El.prototype.append=function(...c){c.forEach(x=>this.children.push(x))};
El.prototype.replaceChildren=function(...c){this.children=c};
Object.defineProperty(El.prototype,'textContent',{get(){return this._t+this.children.map(c=>c.textContent).join(' ')},set(v){this._t=v}});
const els={};global.window={};global.Node=El;
global.document={getElementById:id=>els[id]||(els[id]=new El('div')),createElement:t=>new El(t)};
const script=process.argv[2]; eval(require('fs').readFileSync(script,'utf8'));
const events=JSON.parse(process.argv[3]),session=JSON.parse(process.argv[4]);
window.__render(events,session,[{label:'baseline',category:'bugfix',status:'passed',success:true,tokens:99,cached_tokens:null,llm_calls:2}]);
const out={};for(const k of ['metrics2','context','compaction','trace','security','bench'])out[k]=els[k].textContent;
console.log(JSON.stringify(out));process.exit(0);
'''
EVENTS = [
 {'event': 'LLMCallStarted', 'call_id': 'llm-1', 'est_tokens': 1000, 'components': {'system': 400, 'tool_schemas': 300, 'history': 300}, 'prefix': {'first_in_stream': True}},
 {'event': 'LLMCallCompleted', 'call_id': 'llm-1', 'usage': {'prompt_tokens': 900, 'completion_tokens': 50, 'cached_tokens': None}, 'latency': 1.25},
 {'event': 'LLMCallStarted', 'call_id': 'llm-2', 'est_tokens': 1200, 'components': {'system': 400}, 'prefix': {'first_in_stream': False, 'prefix_fraction': 0.8}},
 {'event': 'PermissionDecision', 'tool': 'bash', 'action': 'ask', 'reason': 'run: <img src=x onerror=alert(1)>', 'caller': 'agent'},
 {'event': 'ToolCompleted', 'tool': 'bash', 'permission': 'ask', 'status': 'denied', 'category': 'USER_DENIED', 'duration': 0.01, 'result': '<script>alert(1)</script>'},
 {'event': 'UserInterrupted', 'reason': 'user requested stop'},
 {'event': 'TaskFailed', 'outcome': 'unverified'},
]
SESSION = [{'event': 'CompactionCompleted', 'messages_before': 30, 'messages_after': 8, 'est_tokens_before': 9000, 'est_tokens_after': 2000,
            'compression_ratio': 0.2222, 'path_retention': 0.5, 'goal_retained': True, 'ts': 1, 'elapsed': 0}]


@unittest.skipUnless(shutil.which('node'), 'node not installed')
class Render(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        d = Path(tempfile.mkdtemp()); (d / 'h.js').write_text(HARNESS); (d / 's.js').write_text(re.findall(r'<script>(.*?)</script>', dashboard.HTML, re.S)[-1])
        r = subprocess.run(['node', str(d / 'h.js'), str(d / 's.js'), json.dumps(EVENTS), json.dumps(SESSION)], capture_output=True, text=True, timeout=30)
        assert r.returncode == 0, r.stderr; cls.out = json.loads(r.stdout)
    def test_metrics_unknown_is_dash_not_zero(self):
        self.assertIn('Cached tokens (provider) \u2014', self.out['metrics2']); self.assertIn('Input tokens 900', self.out['metrics2'])
        self.assertIn('Outcome unverified', self.out['metrics2'])
    def test_context_rows(self):
        self.assertIn('llm-1', self.out['context']); self.assertIn('80%', self.out['context']); self.assertIn('1.25', self.out['context'])
    def test_compaction_and_trace_and_bench(self):
        self.assertIn('30 \u2192 8', self.out['compaction']); self.assertIn('50%', self.out['compaction'])
        self.assertIn('USER_DENIED', self.out['trace']); self.assertIn('baseline', self.out['bench'])
    def test_security_panel(self):
        self.assertIn('permission ask', self.out['security']); self.assertIn('user requested stop', self.out['security'])


class Static(unittest.TestCase):
    def test_no_innerhtml_in_dashboard_code(self):
        self.assertNotIn('innerHTML', dashboard.HTML)    # events (tool output, repo text) are untrusted
    def test_panels_present(self):
        for id_ in ('context', 'compaction', 'trace', 'security', 'bench', 'metrics2'): self.assertIn(f'id="{id_}"', dashboard.HTML)


class Server(unittest.TestCase):
    def test_endpoints_and_headers(self):
        d, res = Path(tempfile.mkdtemp()), Path(tempfile.mkdtemp())
        (d / 'abc.jsonl').write_text(json.dumps({'event': 'TaskStarted', 'description': 'x'}) + '\nnot json\n')
        (res / 'r.json').write_text(json.dumps({'task': 't', 'status': 'passed', 'success': True, 'events': [{'secret': 1}], 'verification_output': 'long'}))
        (res / 'other.json').write_text('{"unrelated": 1}')
        s = socket.socket(); s.bind(('127.0.0.1', 0)); port = s.getsockname()[1]; s.close()
        proc = subprocess.Popen([sys.executable, '-m', 'keel.dashboard', '--port', str(port), '--directory', str(d), '--results', str(res)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            base = f'http://127.0.0.1:{port}'
            for _ in range(50):
                try: urllib.request.urlopen(base + '/runs'); break
                except OSError: time.sleep(.1)
            get = lambda p: urllib.request.urlopen(base + p)
            self.assertEqual(json.load(get('/runs')), ['abc']); self.assertEqual(len(json.load(get('/run/abc'))), 1)   # corrupt line skipped
            bench = json.load(get('/benchmarks')); self.assertEqual(len(bench), 1); self.assertNotIn('events', bench[0]); self.assertNotIn('verification_output', bench[0])
            h = get('/').headers; self.assertIn("default-src 'none'", h['Content-Security-Policy']); self.assertEqual(h['X-Content-Type-Options'], 'nosniff')
            for bad in ('/run/../../etc/passwd', '/run/nope'):
                with self.assertRaises(urllib.error.HTTPError): get(bad)
        finally: proc.terminate(); proc.wait(5)

if __name__ == '__main__': unittest.main()
