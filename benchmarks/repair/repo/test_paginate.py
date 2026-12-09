import unittest
from paginate import page_count, get_page


class Paginate(unittest.TestCase):
    def test_exact(self): self.assertEqual(page_count(20, 10), 2)
    def test_remainder_needs_extra_page(self): self.assertEqual(page_count(21, 10), 3)
    def test_empty(self): self.assertEqual(page_count(0, 10), 0)
    def test_first_page(self): self.assertEqual(get_page(list(range(25)), 1, 10), list(range(10)))
    def test_last_partial_page(self): self.assertEqual(get_page(list(range(25)), 3, 10), [20, 21, 22, 23, 24])
    def test_out_of_range_is_empty(self): self.assertEqual(get_page(list(range(5)), 2, 10), [])
