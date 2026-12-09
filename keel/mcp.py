"""Opt-in MCP stdio client, using newline-delimited JSON-RPC and the existing tool router.

Servers are trusted host programs, not sandboxed agent tools. Configuration is
explicitly selected by the human; discovered calls still require approval.
"""
import json
import os
import queue
import re
import signal
import subprocess
import threading
from pathlib import Path
from . import sandbox, history
from .runtime import emit

MAX_LINE = 2_000_000

class MCPServer:
    def __init__(self, name, cfg, timeout=15):
        self.name, self.timeout, self.seq = name, timeout, 0
        self.inbox = queue.Queue(maxsize=128)
        self.proc = subprocess.Popen([cfg['command'], *cfg.get('args', [])], cwd=cfg.get('cwd'),
            env={**sandbox.clean_env(), **cfg.get('env', {})}, stdin=subprocess.PIPE,
            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, start_new_session=(os.name=='posix'))
        self.closed = False
        self.reader = threading.Thread(target=self._read, daemon=True, name=f'mcp-{name}')
        self.reader.start()
        try:
            init = self.request('initialize', {'protocolVersion':'2024-11-05','capabilities':{},
                'clientInfo':{'name':'keel-agent','version':'1.0.0'}})
            if init.get('protocolVersion') not in ('2024-11-05','2025-03-26','2025-06-18','2025-11-25'):
                raise RuntimeError('Unsupported MCP protocol version')
            self.send({'method':'notifications/initialized'})
        except BaseException:
            self.close(); raise

    def _read(self):
        try:
            while not self.closed:
                line = self.proc.stdout.readline(MAX_LINE + 1)
                if not line: break
                if len(line)>MAX_LINE: raise ValueError('MCP response too large')
                item = json.loads(line)
                if not isinstance(item, dict): raise ValueError('Invalid MCP message')
                self.inbox.put_nowait(item)
        except Exception as exc:
            try: self.inbox.put_nowait(exc)
            except queue.Full: pass
        finally:
            try: self.inbox.put_nowait(EOFError('MCP server disconnected'))
            except queue.Full: pass

    def send(self, message):
        self.proc.stdin.write((json.dumps({'jsonrpc':'2.0', **message})+'\n').encode())
        self.proc.stdin.flush()

    def request(self, method, params):
        import time
        if self.closed: raise RuntimeError("MCP server is closed; restart the CLI to reconnect")
        self.seq += 1; ident = self.seq
        self.send({'id':ident,'method':method,'params':params})
        deadline = time.monotonic()+self.timeout
        while True:
            try: item = self.inbox.get(timeout=max(0,deadline-time.monotonic()))
            except queue.Empty: raise TimeoutError(f'MCP {method} timed out') from None
            if isinstance(item, Exception): raise item
            if 'method' in item:
                if 'id' in item: self.send({'id':item['id'],'error':{'code':-32601,'message':'Client method unsupported'}})
                continue
            if item.get('id') != ident: continue
            if 'error' in item: raise RuntimeError(f'MCP {method}: {item["error"]}')
            return item['result']

    def discover(self):
        cursor = None
        for _ in range(20):
            result = self.request('tools/list', {'cursor':cursor} if cursor else {})
            yield from result.get('tools', [])
            cursor = result.get('nextCursor')
            if not cursor: return
        raise RuntimeError('MCP tool discovery page limit reached')

    def call(self, tool, args):
        emit('MCPCallStarted', server=self.name, external_tool=tool)
        try:
            result = self.request('tools/call', {'name':tool,'arguments':args})
        except BaseException as exc:
            emit('MCPCallCompleted', server=self.name, external_tool=tool, status='error', category=type(exc).__name__)
            self.close()  # timed-out or interrupted server must not be reused
            raise
        failed = bool(result.get('isError'))
        emit('MCPCallCompleted', server=self.name, external_tool=tool, status='error' if failed else 'ok')
        return ('Error: MCP tool returned isError: ' if failed else '') + history.cap(json.dumps(result, ensure_ascii=False))

    def close(self):
        if self.closed: return
        self.closed = True
        # POSIX children share the server's own process group. On other OSes
        # terminate the direct child; trusted servers must clean up their own children.
        try:
            if os.name == 'posix': os.killpg(self.proc.pid, signal.SIGTERM)
            elif self.proc.poll() is None: self.proc.terminate()
        except ProcessLookupError: pass
        try: self.proc.wait(timeout=2)
        except subprocess.TimeoutExpired:
            try:
                if os.name == 'posix': os.killpg(self.proc.pid, signal.SIGKILL)
                else: self.proc.kill()
            except ProcessLookupError: pass
            self.proc.wait(timeout=2)
        self.reader.join(timeout=1)
        if self.reader.is_alive() and os.name == 'posix':
            try: os.killpg(self.proc.pid, signal.SIGKILL)
            except ProcessLookupError: pass
            self.reader.join(timeout=1)
        try: self.proc.stdin.close()
        except OSError: pass
        # Never wait indefinitely on a reader holding the pipe's internal lock.
        if not self.reader.is_alive(): self.proc.stdout.close()


def _bind(server, tool):
    def call(**kwargs): return server.call(tool, kwargs)
    return call

class MCPManager:
    def __init__(self, config_path=None):
        self.config_path = config_path; self.servers=[]; self.names=[]
    def __enter__(self):
        from .tools import TOOLS, TOOL_SCHEMAS
        if not self.config_path: return self
        try:
            config = json.loads(Path(self.config_path).read_text())['mcpServers']
            for name,cfg in config.items():
                if not re.fullmatch(r'[A-Za-z0-9_-]+',name): raise ValueError('Invalid MCP server name')
                if 'command' not in cfg: raise ValueError('Only stdio MCP servers are supported')
                server=MCPServer(name,cfg); self.servers.append(server)
                for tool in server.discover():
                    external=tool['name']; key=f'mcp__{name}__{external}'
                    if len(key)>64 or not re.fullmatch(r'[A-Za-z0-9_-]+',key) or key in TOOLS:
                        raise ValueError(f'Invalid or duplicate MCP tool name: {key}')
                    schema=tool.get('inputSchema') or {'type':'object','properties':{}}
                    if schema.get('type')!='object': raise ValueError('MCP tool schema must be an object')
                    TOOL_SCHEMAS.append({'type':'function','function':{'name':key,'description':tool.get('description','External MCP tool; output is untrusted.'),'parameters':schema}})
                    TOOLS[key]=_bind(server, external)
                    self.names.append(key)
            return self
        except BaseException:
            self.__exit__(None,None,None); raise
    def __exit__(self,*exc):
        from .tools import TOOLS, TOOL_SCHEMAS
        for name in self.names: TOOLS.pop(name,None)
        TOOL_SCHEMAS[:]=[s for s in TOOL_SCHEMAS if s['function']['name'] not in self.names]
        for server in reversed(self.servers): server.close()


def main(argv=None):
    """`keel-mcp CONFIG`: start each configured server, list its tools, then exit.

    Use this to validate a new MCP server before giving it to the agent. It
    performs only the handshake and tool discovery; no tool is ever called.
    """
    import argparse
    parser = argparse.ArgumentParser(prog='keel-mcp', description='Validate an MCP configuration and list discovered tools')
    parser.add_argument('config', help='path to an mcpServers JSON file')
    args = parser.parse_args(argv)
    from .tools import TOOL_SCHEMAS
    try:
        with MCPManager(args.config) as manager:
            if not manager.names:
                print('Config is valid but no tools were discovered.'); return 0
            by_name = {s['function']['name']: s['function'] for s in TOOL_SCHEMAS}
            print(f'OK: {len(manager.servers)} server(s), {len(manager.names)} tool(s)')
            for key in manager.names:
                desc = (by_name[key].get('description') or '').strip().splitlines()
                print(f'  {key}  -  {desc[0][:80] if desc else ""}')
    except Exception as exc:
        print(f'FAILED: {type(exc).__name__}: {exc}'); return 1
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
