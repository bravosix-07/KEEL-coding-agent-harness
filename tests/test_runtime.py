import tempfile, unittest, json
from keel.runtime import Task

class RuntimeTests(unittest.TestCase):
    def test_transitions(self):
        with tempfile.TemporaryDirectory() as d:
            t=Task('test',d); t.transition('PLANNING'); t.transition('IMPLEMENTING'); t.transition('VERIFYING'); t.transition('REPAIRING'); t.transition('VERIFYING'); t.finish(True)
            self.assertEqual(t.state,'COMPLETED')
            with self.assertRaises(ValueError): t.transition('FAILED')
            self.assertEqual(json.loads(t.path.read_text().splitlines()[-1])['event'],'TaskCompleted')
    def test_invalid(self):
        with tempfile.TemporaryDirectory() as d:
            t=Task('test',d)
            with self.assertRaises(ValueError): t.transition('VERIFYING')

if __name__=='__main__': unittest.main()
