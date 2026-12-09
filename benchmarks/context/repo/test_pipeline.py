import unittest
from registry import run_pipeline, STAGES


class Pipeline(unittest.TestCase):
    def test_total(self):
        self.assertEqual(run_pipeline(0), 300)

    def test_each_stage_adds_its_number(self):
        for stage in STAGES:
            self.assertEqual(stage.transform(100), 100 + stage.STAGE, stage.NAME)
