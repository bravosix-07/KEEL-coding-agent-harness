import unittest
from keel.permissions import check, PROJECT, decide
class PermissionsTests(unittest.TestCase):
    def test_workspace(self):
        self.assertEqual(check('read_file',{'path':str(PROJECT/'README.md')})[0],'allow')
        self.assertEqual(check('read_file',{'path':'../outside'})[0],'deny')
        self.assertEqual(check('write_file',{'path':'.git/config'})[0],'deny')
    def test_shell(self): self.assertEqual(decide('ls; rm file'),'deny')
