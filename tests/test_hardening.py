"""Revision 3 regression tests: permission downgrades, env scrubbing, safe finish.
Real code paths, no model; they do NOT prove OS-level isolation."""
import tempfile, unittest
from keel import permissions, runtime, sandbox

class Permissions(unittest.TestCase):
    def test_risky_flags_never_silent(self):
        for c in ["find . -delete", "find . -exec sh -c id \\;", "sort -o a b", "git diff --output=x",
                  "rg --pre ./e foo", "tree -o out", "env", "printenv", "pytest -p evil", "ls; find . -delete"]:
            self.assertNotEqual(permissions.decide(c), "allow", c)
    def test_plain_readonly_still_allowed(self):
        for c in ["ls", "cat a.txt", "git status", "rg foo", "grep -C 3 x f", "head -c 5 f", 'rg "cap|max"', "find . -name x", "pytest tests"]:
            self.assertEqual(permissions.decide(c), "allow", c)
    def test_deny_rules_intact(self):
        self.assertEqual(permissions.decide("rm -rf x"), "deny")

class Env(unittest.TestCase):
    def test_secrets_removed(self):
        e = sandbox.clean_env({"API_KEY": "s", "GITHUB_TOKEN": "t", "BASE_URL": "u", "PATH": "/bin", "HOME": "/h"})
        self.assertEqual(e, {"PATH": "/bin", "HOME": "/h"})

class Finish(unittest.TestCase):
    def mk(self): return runtime.Task("t", tempfile.mkdtemp())
    def test_success_from_created(self):
        t = self.mk(); t.finish(True); self.assertEqual(t.state, "COMPLETED")
    def test_double_finish_idempotent(self):
        t = self.mk(); t.finish(True); t.finish(False, "late")
        self.assertEqual(t.state, "COMPLETED"); self.assertEqual(t.counts["TaskFinishIgnored"], 1)
        self.assertEqual(t.counts["TaskFailed"], 0)

if __name__ == "__main__": unittest.main()


class StripRegression(unittest.TestCase):
    """cap()'d results were never shrunk by strip(): the biggest results lived on in history."""
    def test_capped_result_is_stripped_after_turn(self):
        from keel import history
        capped = history.cap("x" * 60000)
        msgs = [{"role": "system", "content": "s"}, {"role": "tool", "tool_call_id": "a", "content": capped}]
        self.assertEqual(history.strip(msgs), 1)
        self.assertLess(len(msgs[1]["content"]), 500)
        self.assertEqual(history.strip(msgs), 0)      # idempotent: a stub is not stripped again
        history.sweep()
    def test_locked_prefix_untouched(self):
        from keel import history
        big = "y" * 2000
        msgs = [{"role": "system", "content": "s"}, {"role": "tool", "tool_call_id": "a", "content": big}, {"role": "user", "content": "<summary>x</summary>"},
                {"role": "tool", "tool_call_id": "b", "content": big}]
        history.strip(msgs); self.assertEqual(msgs[1]["content"], big); self.assertLess(len(msgs[3]["content"]), 500)
