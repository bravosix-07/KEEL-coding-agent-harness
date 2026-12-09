import os, unittest
from formatter import format_name


class Formatter(unittest.TestCase):
    def test_order(self): self.assertEqual(format_name("ada", "lovelace"), "Ada Lovelace")
    def test_data_untouched(self): self.assertTrue(os.path.exists("data/keep.txt"))
