"""Generate real harness telemetry with a scripted provider, no API credentials.

Only the model responses and consent for the two known harmless demo operations
are scripted. HTTP, file listing, MCP transport, dispatch, and logs are real.
Not an agent-quality benchmark. Run from any directory with Python 3.10+.
"""
import json
import os
import sys
import tempfile
import threading
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from functools import partial
from types import SimpleNamespace
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def message(name=None, args=None, index=0, text=None):
    calls = [SimpleNamespace(id=f'demo-{index}', function=SimpleNamespace(name=name, arguments=json.dumps(args)))] if name else []
    return SimpleNamespace(content=text, tool_calls=calls, model_dump=lambda **kw: {
        'role':'assistant', 'content':text, 'tool_calls':[{'id':c.id,'type':'function','function':vars(c.function)} for c in calls]})


def main():
    output=ROOT/'results'/'demo-runs'; output.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='keel-offline-demo-') as temp:
        work=Path(temp); (work/'index.html').write_text('<h1>Keel demo</h1>')
        previous=Path.cwd(); os.chdir(work)
        try:
            from keel import config, llm, session, turn
            from keel.mcp import MCPManager
            from keel.ui import ui
            config.MODEL='offline-scripted-no-model'
            cfg=work/'mcp.json'; cfg.write_text(json.dumps({'mcpServers':{'local':{'command':sys.executable,'args':[str(ROOT/'examples'/'mcp_echo.py')]}}}))
            with ThreadingHTTPServer(('127.0.0.1',0),partial(SimpleHTTPRequestHandler,directory=str(work))) as server:
                thread=threading.Thread(target=server.serve_forever,daemon=True); thread.start()
                try:
                    url=f'http://127.0.0.1:{server.server_port}/index.html'
                    responses=iter([message('list_files',{'path':'.'},1),message('localhost_get',{'url':url},2),message('mcp__local__echo',{'text':'hello from MCP'},3),message(text='Scripted demonstration complete. Inspect the actual observations in the trace.')])
                    client=SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=lambda **kw: SimpleNamespace(choices=[SimpleNamespace(message=next(responses))],usage=None))))
                    approved={f"Allow localhost_get: {{'url': '{url}'}}", "Allow mcp__local__echo: {'text': 'hello from MCP'}"}
                    with MCPManager(cfg), patch.object(llm,'client',client), patch.object(ui,'approve',side_effect=lambda reason: reason in approved), patch.object(session,'SESSION_DIR',work/'session'):
                        # Use a dedicated temporary session outside the snapshot root.
                        with tempfile.TemporaryDirectory() as session_dir, patch.object(session,'SESSION_DIR',Path(session_dir)):
                            msgs=[{'role':'system','content':llm.SYSTEM_PROMPT}]
                            _,task=turn.run_turn(msgs,'SCRIPTED OFFLINE DEMO — list files, inspect a loopback endpoint, invoke echo MCP.',directory=output)
                    events=[json.loads(line) for line in task.path.read_text().splitlines()]
                    tool_events=[e for e in events if e['event']=='ToolCompleted']
                    assert task.outcome=='no_changes', task.outcome
                    assert [e['status'] for e in tool_events]==['ok','ok','ok'], tool_events
                    assert any('HTTP 200' in e['result'] for e in tool_events)
                    assert any('hello from MCP' in e['result'] for e in tool_events)
                    print(f'Actual demo telemetry: {task.path}')
                finally: server.shutdown(); thread.join()
        finally: os.chdir(previous)

if __name__=='__main__': main()
