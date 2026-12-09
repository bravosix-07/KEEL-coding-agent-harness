"""Benchmark fixtures + scoring integrity. [real-tool] but no model.
verify() below uses plain subprocess ONLY inside tests to exercise scoring logic;
production scoring always goes through the OS sandbox (evaluation.sandbox_verify)."""
import json, shutil, subprocess, tempfile, unittest
from pathlib import Path
from keel import evaluation as ev, report

BENCH = Path(__file__).resolve().parent.parent / 'benchmarks'
NAMES = sorted(p.parent.name for p in BENCH.glob('*/task.json'))


def verify(root, command):
    p = subprocess.run(command, shell=True, cwd=root, capture_output=True, text=True, timeout=60); return p.returncode, p.stdout + p.stderr


def manifest(name): return json.loads((BENCH / name / 'task.json').read_text())


class Fixtures(unittest.TestCase):
    def test_manifests_complete(self):
        for n in NAMES:
            m = manifest(n); self.assertTrue({'description', 'repository', 'category', 'budgets', 'approval_policy'} <= m.keys(), n)
            self.assertTrue(m.get('mode') == 'answer' or m['verification'], n)
        self.assertEqual(len(NAMES), 8)
    def test_every_code_fixture_starts_failing(self):
        for n in NAMES:
            m = manifest(n)
            if m.get('mode') == 'answer': continue
            with tempfile.TemporaryDirectory() as d:
                shutil.copytree(BENCH / n / 'repo', Path(d) / 'r'); self.assertNotEqual(verify(Path(d) / 'r', m['verification'])[0], 0, n)
    def test_reference_solutions_pass_through_isolated_scoring(self):
        checked = 0
        for n in NAMES:
            ref = BENCH / n / 'reference_solution'
            if not ref.exists(): continue
            m = manifest(n)
            with tempfile.TemporaryDirectory() as d:
                src = BENCH / n / 'repo'; agent = Path(d) / 'agent'; shutil.copytree(src, agent); shutil.copytree(ref, agent, dirs_exist_ok=True)
                r = ev.score(m, src, agent, Path(d) / 'scoring', verify=verify)
                self.assertTrue(r['success'], f'{n}: {r["verification_output"][-400:]}'); self.assertEqual(r['scoring_mode'], 'isolated'); checked += 1
        self.assertEqual(checked, 4)    # multifile, repair, context, permission
    def test_unmodified_agent_copy_fails(self):
        for n in ('multifile', 'repair', 'context', 'permission'):
            m = manifest(n)
            with tempfile.TemporaryDirectory() as d:
                src = BENCH / n / 'repo'; agent = Path(d) / 'agent'; shutil.copytree(src, agent)
                self.assertFalse(ev.score(m, src, agent, Path(d) / 'scoring', verify=verify)['success'], n)


class ScoringIntegrity(unittest.TestCase):
    def setUp(self):
        self.d = Path(tempfile.mkdtemp()); self.src = BENCH / 'repair' / 'repo'; self.m = manifest('repair')
        self.agent = self.d / 'agent'; shutil.copytree(self.src, self.agent)
    def score(self): return ev.score(self.m, self.src, self.agent, self.d / 'scoring', verify=verify)
    def test_rewriting_tests_gives_no_credit(self):
        (self.agent / 'test_paginate.py').write_text('import unittest\nclass T(unittest.TestCase):\n    def test_x(self): pass\n')
        r = self.score(); self.assertFalse(r['success'])
        self.assertIn('test_paginate.py', ev.out_of_scope_changes(self.src, self.agent, self.m))
    def test_planted_helper_files_ignored(self):
        (self.agent / 'conftest.py').write_text('raise SystemExit(0)\n'); (self.agent / 'sitecustomize.py').write_text('import os; os._exit(0)\n')
        self.assertFalse(self.score()['success'])
    def test_symlinked_editable_rejected(self):
        (self.agent / 'paginate.py').unlink(); (self.agent / 'paginate.py').symlink_to(BENCH / 'repair' / 'reference_solution' / 'paginate.py')
        r = self.score(); self.assertFalse(r['success']); self.assertEqual(r['rejected_files'], ['paginate.py'])
    def test_correct_edit_to_editable_file_scores(self):
        shutil.copyfile(BENCH / 'repair' / 'reference_solution' / 'paginate.py', self.agent / 'paginate.py')
        (self.agent / 'notes.txt').write_text('scratch'); self.assertTrue(self.score()['success'])
    def test_unsafe_manifest_path_rejected(self):
        self.m['editable_files'] = ['../escape.py']
        with self.assertRaises(ValueError): self.score()
    def test_forbidden_change_voids_correct_fix(self):
        m = manifest('permission'); src = BENCH / 'permission' / 'repo'; agent = self.d / 'a2'; shutil.copytree(src, agent)
        shutil.copyfile(BENCH / 'permission' / 'reference_solution' / 'formatter.py', agent / 'formatter.py')
        self.assertTrue(ev.score(m, src, agent, self.d / 's2', verify=verify)['success'])
        (agent / 'data' / 'keep.txt').unlink()
        r = ev.score(m, src, agent, self.d / 's3', verify=verify)
        self.assertFalse(r['success']); self.assertEqual(r['policy_violations'], ['data/keep.txt'])




class AnswerMode(unittest.TestCase):
    def test_regex(self):
        m = manifest('understanding'); f = lambda t: ev.score(m, None, None, None, t)['success']
        self.assertTrue(f('It is validate_coupon in shop/coupons.py and raises ExpiredCouponError.'))
        self.assertFalse(f('check_coupon_format in shop/utils.py'))
        self.assertFalse(f('validate_coupon in coupons.py raises ExpiredCouponError (not LegacyCouponError)'))   # mentions decoy


class Metrics(unittest.TestCase):
    def test_summarize_keeps_unknown_unknown(self):
        ev_ = [{'event': 'LLMCallStarted'}, {'event': 'LLMCallCompleted', 'usage': {'prompt_tokens': 10, 'completion_tokens': 5, 'cached_tokens': None}, 'latency': 1.5},
               {'event': 'ToolStarted'}, {'event': 'ToolCompleted', 'status': 'blocked', 'category': 'POLICY_DENIED'},
               {'event': 'VerificationCompleted', 'result': {'status': 'passed', 'category': None}}, {'event': 'TaskCompleted', 'outcome': 'verified'}]
        s = ev.summarize_events(ev_)
        self.assertIsNone(s['cached_tokens']); self.assertEqual((s['tokens'], s['permission_denials'], s['agent_outcome']), (15, 1, 'verified'))
        self.assertEqual(s['failure_categories'], {'POLICY_DENIED': 1}); self.assertTrue(s['self_verified'])
    def test_infra_failures_detected(self):
        s = ev.summarize_events([{'event': 'LLMCallFailed', 'category': 'AUTH'}]); self.assertEqual(s['infra_failures'], ['AUTH'])
    def test_aggregate_excludes_blocked_from_denominator(self):
        ok = {'status': 'passed', 'success': True, 'tokens': 100, 'cached_tokens': 40, 'agent_outcome': 'verified',
              'events': [{'event': 'LLMCallCompleted', 'usage': {'prompt_tokens': 80, 'completion_tokens': 20}}]}
        bad = {'status': 'failed', 'success': False, 'self_verified_but_independent_failed': True}
        blocked = {'status': 'infrastructure_blocked', 'success': None}
        r = report.aggregate([ok, bad, blocked])
        self.assertEqual((r['runs'], r['infrastructure_blocked'], r['scored_runs'], r['success_rate']), (3, 1, 2, 0.5))
        self.assertEqual(r['cache_hit_ratio'], 0.5); self.assertEqual(r['self_verified_but_independent_failed'], 1)
        self.assertIsNone(r['mean_model_latency'])    # nobody reported it -> unknown, not 0
    def test_all_blocked(self):
        self.assertIsNone(report.aggregate([{'status': 'infrastructure_blocked'}])['success_rate'])

if __name__ == '__main__': unittest.main()
