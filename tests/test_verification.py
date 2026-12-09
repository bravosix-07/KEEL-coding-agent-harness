import os, unittest, json, subprocess
from unittest.mock import patch
os.environ.setdefault('BASE_URL','http://localhost:1234/v1')
os.environ.setdefault('API_KEY','test')
from keel.verification import verify_project
class VerificationTests(unittest.TestCase):
    @patch('keel.verification.sandbox.run')
    def test_pass(self, run):
        run.return_value=subprocess.CompletedProcess([],0,'3 passed','')
        result=json.loads(verify_project('pytest'))
        self.assertEqual((result['status'],result['passed']),('passed',3))
    @patch('keel.verification.sandbox.run')
    def test_fail(self, run):
        run.return_value=subprocess.CompletedProcess([],1,'1 failed, 2 passed','')
        self.assertEqual(json.loads(verify_project('pytest'))['tests'],3)
    @patch('keel.verification.sandbox.run',side_effect=subprocess.TimeoutExpired('test',1))
    def test_timeout(self, run):
        self.assertEqual(json.loads(verify_project('test'))['category'],'TIMEOUT')
