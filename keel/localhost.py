"""Explicit loopback HTTP inspection (not a shell or page automation tool)."""
import argparse
import http.client
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from functools import partial
from pathlib import Path
from urllib.parse import urlsplit


def localhost_get(url):
    parsed = urlsplit(url)
    if (parsed.scheme != 'http' or parsed.hostname not in ('localhost', '127.0.0.1', '::1')
            or parsed.username or parsed.password or parsed.fragment):
        return 'Blocked by policy: only direct loopback HTTP URLs are allowed.'
    try:
        port = parsed.port if parsed.port is not None else 80
    except ValueError:
        return "Blocked by policy: invalid port."
    if port == 0: return "Blocked by policy: invalid port."
    host = '::1' if parsed.hostname == '::1' else '127.0.0.1'
    conn = http.client.HTTPConnection(host, port, timeout=5)
    try:
        conn.request('GET', (parsed.path or '/') + ('?' + parsed.query if parsed.query else ''))
        response = conn.getresponse()
        body = response.read(8193)
        text = body[:8192].decode('utf-8', errors='replace')
        result = f'HTTP {response.status} {response.reason}\n{text}' + ('\n[truncated]' if len(body)>8192 else '')
        return ('Error: ' if response.status >= 400 else '') + result
    except (OSError, http.client.HTTPException) as exc:
        return f'Error: loopback request failed: {exc}'
    finally:
        conn.close()


def main():
    p = argparse.ArgumentParser(description='Serve a trusted static demo directory on loopback')
    p.add_argument('directory', type=Path); p.add_argument('--port', type=int, default=8000)
    a = p.parse_args(); root = a.directory.resolve(strict=True)
    if not root.is_dir(): p.error('directory required')
    class Handler(SimpleHTTPRequestHandler):
        def translate_path(self, path):
            candidate = Path(super().translate_path(path)).resolve()
            if not candidate.is_relative_to(root): return str(root / '.nonexistent-denied')
            return str(candidate)
        def list_directory(self, path):
            self.send_error(403, 'Directory listing disabled'); return None
    with ThreadingHTTPServer(('127.0.0.1', a.port), partial(Handler, directory=str(root))) as server:
        print(f'Demo: http://127.0.0.1:{server.server_port}', flush=True)
        try: server.serve_forever()
        except KeyboardInterrupt: pass


if __name__ == "__main__":
    main()
