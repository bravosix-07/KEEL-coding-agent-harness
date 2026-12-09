import json, os, subprocess, sys, tempfile, threading, unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch, MagicMock
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from keel import tools, turn, observations, ui, control, permissions, subagent
from keel.mcp import MCPManager
from keel.localhost import localhost_get

ROOT=Path(__file__).resolve().parents[1]

class ControlTests(unittest.TestCase):
    def test_approval_exact_yes_and_stop(self):
        with patch('keel.prompt.read',return_value='yes'): self.assertTrue(ui.ui.approve('test'))
        with patch('keel.prompt.read',return_value='no'): self.assertFalse(ui.ui.approve('test'))
        with patch('keel.prompt.read',return_value='yes but stop'):
            with self.assertRaises(control.TurnInterrupted) as cm: ui.ui.approve('test')
            self.assertEqual(cm.exception.instruction,'yes but stop')
        with patch('keel.prompt.read',side_effect=KeyboardInterrupt):
            with self.assertRaises(KeyboardInterrupt): ui.ui.approve('test')
    @unittest.skipUnless(os.name == "posix", "POSIX TTY required")
    def test_actual_terminal_line_is_read_at_checkpoint(self):
        import pty
        master, slave = pty.openpty()
        try:
            with os.fdopen(slave, "r") as stream, patch.object(control.sys, "stdin", stream):
                os.write(master, b"leave it for now\n")
                # Wait for the terminal line discipline, then use the real select/read.
                self.assertTrue(control.select.select([stream], [], [], 2)[0])
                with self.assertRaises(control.TurnInterrupted) as cm: control.checkpoint()
                self.assertEqual(cm.exception.instruction, "")
        finally: os.close(master)
    def test_checkpoint_text_redirect(self):
        with patch.object(control,'sys') as fake, patch.object(control.select,'select',return_value=([1],[],[])):
            fake.stdin.isatty.return_value=True; fake.stdin.readline.return_value='new task\n'
            with self.assertRaises(control.TurnInterrupted) as cm: control.checkpoint()
            self.assertEqual(cm.exception.instruction,'new task')
    def test_redirect_between_tools_prevents_next_call(self):
        def call(i): return SimpleNamespace(id=str(i),function=SimpleNamespace(name='list_files',arguments='{"path":"."}'))
        calls=[call(1),call(2)]
        message=SimpleNamespace(content=None,tool_calls=calls,model_dump=lambda **kw:{'role':'assistant','tool_calls':[{'id':c.id,'function':vars(c.function)} for c in calls]})
        msgs=[{'role':'system','content':'test'}]
        with tempfile.TemporaryDirectory() as d, patch.object(turn,'snapshot',return_value={}), patch.object(turn,'ui',MagicMock()), patch.object(turn.session,'save'), patch.object(turn,'call_llm',return_value=(message,{})), patch.object(turn,'execute',return_value=({},'ok')) as execute, patch.object(turn,'checkpoint',side_effect=[None,None,None,control.TurnInterrupted('new task')]):
            _, task=turn.run_turn(msgs,'old task',directory=d,interactive=True)
            self.assertEqual(task.outcome,'interrupted'); self.assertEqual(task.next_instruction,'new task'); self.assertEqual(execute.call_count,1)
            self.assertEqual(observations.tool_pairing_errors(msgs),[])
            self.assertIn('Stop the previous task',msgs[-1]['content'])
            self.assertIn('UserInterrupted',task.path.read_text())

class MCPTests(unittest.TestCase):
    def test_real_stdio_discovery_dispatch_permission_cleanup(self):
        with tempfile.TemporaryDirectory() as d:
            cfg=Path(d)/'mcp.json'; cfg.write_text(json.dumps({'mcpServers':{'echo':{'command':sys.executable,'args':[str(ROOT/'examples/mcp_echo.py')]}}}))
            key='mcp__echo__echo'
            with MCPManager(cfg) as manager:
                self.assertIn(key,tools.TOOLS); self.assertEqual(permissions.check(key,{})[0],'ask')
                self.assertNotIn(key,[s['function']['name'] for s in subagent.toolset()])
                call=SimpleNamespace(function=SimpleNamespace(name=key,arguments='{"text":"hello"}'))
                with patch.object(ui.ui,'approve',return_value=False): self.assertIn('denied',tools.execute(call)[1])
                with patch.object(ui.ui,'approve',return_value=True): self.assertIn('hello',tools.execute(call)[1])
                proc=manager.servers[0].proc
            self.assertNotIn(key,tools.TOOLS); self.assertIsNotNone(proc.poll())
    def test_disabled_by_default(self):
        with MCPManager(): self.assertFalse(any(k.startswith('mcp__') for k in tools.TOOLS))

class LocalhostTests(unittest.TestCase):
    def test_real_http_and_redirect_not_followed(self):
        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                if self.path=='/redirect': self.send_response(302); self.send_header('Location','http://example.com'); self.end_headers(); return
                self.send_response(200); self.end_headers(); self.wfile.write(b'hello localhost')
            def log_message(self,*a): pass
        with ThreadingHTTPServer(('127.0.0.1',0),Handler) as server:
            t=threading.Thread(target=server.serve_forever,daemon=True); t.start()
            try:
                base=f'http://localhost:{server.server_port}'
                self.assertIn('hello localhost',localhost_get(base)); self.assertIn('HTTP 302',localhost_get(base+'/redirect'))
                self.assertIn('Blocked',localhost_get('http://example.com')); self.assertIn('Blocked',localhost_get('http://localhost@example.com'))
                self.assertEqual(permissions.check('localhost_get',{'url':base})[0],'ask')
            finally: server.shutdown(); t.join()

if __name__=='__main__': unittest.main()
