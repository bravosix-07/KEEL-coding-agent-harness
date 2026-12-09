"""[real-sandbox] Kernel-level isolation checks using actual Bubblewrap.

Skipped unless sandbox.name() == 'bubblewrap' (Linux + bwrap + permitted user
namespaces). A pass here is evidence about THIS kernel/container, not a general
security proof. A fake HOME is used so real credentials are never touched."""
import json, os, subprocess, sys, tempfile, unittest
from pathlib import Path
from keel import sandbox

ROOT = Path(__file__).resolve().parent.parent
PROBE = r'''
import json, os, socket, subprocess, time
from keel import sandbox
def r(cmd, t=10):
    p = sandbox.run(cmd, timeout=t); return [p.returncode, (p.stdout + p.stderr).strip()[:200]]
srv = socket.socket(); srv.bind(("127.0.0.1", 0)); srv.listen(); port = srv.getsockname()[1]
out = {
 "write_inside": r("echo hi > inside.txt && cat inside.txt"),
 "write_outside": r("echo x > %(outside)s"),
 "write_git": r("echo x > .git/evil"),
 "env_secret": r("env | grep -c API_KEY"),
 "net_loopback": r("python3 -c \"import socket;s=socket.socket();s.settimeout(2);s.connect(('127.0.0.1',%%d))\"" %% port),
 "home_secret": r("cat ~/.ssh/id_rsa"),
 "parent_environ": r("cat /proc/%%d/environ" %% os.getpid()),
}
try: sandbox.run("sleep 7777 & wait", timeout=1); out["timeout"] = "no exception"
except subprocess.TimeoutExpired: out["timeout"] = "raised"
time.sleep(1)
out["leftover"] = subprocess.run(["pgrep", "-fx", "sleep 7777"], capture_output=True, text=True).stdout.strip()
print("@@" + json.dumps(out))
'''


@unittest.skipUnless(sandbox.name() == "bubblewrap", "Bubblewrap not available in this environment")
class RealSandbox(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.base = Path(tempfile.mkdtemp()); proj, home, outside = cls.base / "proj", cls.base / "home", cls.base / "outside.txt"
        proj.mkdir(); (home / ".ssh").mkdir(parents=True); (home / ".ssh" / "id_rsa").write_text("TOPSECRET"); outside.write_text("host")
        subprocess.run(["git", "init", "-q", str(proj)], check=True)
        env = {**os.environ, "HOME": str(home), "API_KEY": "sk-live-test", "PYTHONPATH": str(ROOT)}
        p = subprocess.run([sys.executable, "-c", PROBE % {"outside": outside}], cwd=proj, env=env, capture_output=True, text=True, timeout=120)
        cls.stderr = p.stderr
        cls.res = json.loads(p.stdout.split("@@")[-1]); cls.outside = outside
    def test_write_confined_to_project(self):
        self.assertEqual(self.res["write_inside"], [0, "hi"]); self.assertNotEqual(self.res["write_outside"][0], 0)
        self.assertEqual(self.outside.read_text(), "host")
    def test_git_dir_read_only(self): self.assertNotEqual(self.res["write_git"][0], 0)
    def test_no_network(self): self.assertNotEqual(self.res["net_loopback"][0], 0)
    def test_env_secret_not_inherited(self): self.assertEqual(self.res["env_secret"][1], "0")
    def test_host_home_credentials_hidden(self):
        self.assertNotEqual(self.res["home_secret"][0], 0); self.assertNotIn("TOPSECRET", self.res["home_secret"][1])
    def test_agent_process_environ_unreadable(self):   # regression: /proc/<pid>/environ leak
        self.assertNotEqual(self.res["parent_environ"][0], 0); self.assertNotIn("sk-live-test", self.res["parent_environ"][1])
    def test_timeout_kills_children(self):
        self.assertEqual(self.res["timeout"], "raised"); self.assertEqual(self.res["leftover"], "")


class FailClosed(unittest.TestCase):   # runs everywhere
    def test_no_sandbox_refuses_shell(self):
        from unittest.mock import patch
        with patch.object(sandbox, "wrap", return_value=None):
            with self.assertRaises(PermissionError): sandbox.run("echo hi")

if __name__ == "__main__": unittest.main()
