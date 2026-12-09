import unittest
from math_utils import add
class TestAdd(unittest.TestCase):
    def test_positive(self): self.assertEqual(add(2,3),5)
    def test_negative(self): self.assertEqual(add(-2,3),1)
