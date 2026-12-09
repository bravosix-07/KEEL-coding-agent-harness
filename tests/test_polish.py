"""Regression tests for the final proofreading pass."""
import json, tempfile, threading, unittest, urllib.request
from pathlib import Path
from http.server import ThreadingHTTPServer


class PolishTests(unittest.TestCase):
    def test_dashboard_ignores_query_string(self):
        from keel import dashboard
        import sys
        d = Path(tempfile.mkdtemp())
        (d / "abc.jsonl").write_text(json.dumps({"event": "TaskStarted"}) + "\n")
        argv, sys.argv = sys.argv, ["x", "--port", "0", "--directory", str(d), "--results", str(d)]
        captured = {}
        orig = ThreadingHTTPServer.serve_forever
        def fake(self, *a, **k):
            captured["port"] = self.server_port
            t = threading.Thread(target=lambda: [self.handle_request() for _ in range(2)]); t.start()
            for _ in range(2): pass
            urls = [f"http://127.0.0.1:{self.server_port}/runs?x=1", f"http://127.0.0.1:{self.server_port}/run/abc?x=1"]
            captured["out"] = [json.load(urllib.request.urlopen(u)) for u in urls]
            t.join()
        ThreadingHTTPServer.serve_forever = fake
        try:
            dashboard.main()
        finally:
            ThreadingHTTPServer.serve_forever = orig; sys.argv = argv
        self.assertEqual(captured["out"][0], ["abc"])
        self.assertEqual(captured["out"][1][0]["event"], "TaskStarted")


if __name__ == "__main__":
    unittest.main()


class MCPValidateTests(unittest.TestCase):
    def test_validate_lists_echo_tool(self):
        import io, contextlib, sys
        from keel import mcp
        root = Path(__file__).resolve().parent.parent
        cfg = Path(tempfile.mkdtemp()) / "mcp.json"
        cfg.write_text(json.dumps({"mcpServers": {"echo": {"command": sys.executable, "args": [str(root / "examples" / "mcp_echo.py")]}}}))
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = mcp.main([str(cfg)])
        self.assertEqual(code, 0)
        self.assertIn("mcp__echo__echo", out.getvalue())

    def test_validate_reports_bad_config(self):
        import io, contextlib
        from keel import mcp
        cfg = Path(tempfile.mkdtemp()) / "bad.json"; cfg.write_text("{}")
        with contextlib.redirect_stdout(io.StringIO()) as out:
            code = mcp.main([str(cfg)])
        self.assertEqual(code, 1); self.assertIn("FAILED", out.getvalue())
