import unittest
from inventory.models import Item
from inventory.store import Store


class Features(unittest.TestCase):
    def test_discounted_returns_new_item(self):
        a = Item("pen", 10.0, 3); b = a.discounted(25)
        self.assertEqual((b.name, b.price, b.qty), ("pen", 7.5, 3)); self.assertEqual(a.price, 10.0)

    def test_discount_rounds_to_cents(self):
        self.assertEqual(Item("x", 9.99, 1).discounted(33).price, 6.69)

    def test_discount_range(self):
        for bad in (-1, 101):
            with self.assertRaises(ValueError): Item("x", 1.0).discounted(bad)

    def test_total_value(self):
        s = Store(); s.add(Item("a", 2.0, 3)); s.add(Item("b", 1.5, 2))
        self.assertEqual(s.total_value(), 9.0)

    def test_apply_discount_updates_store(self):
        s = Store(); s.add(Item("a", 10.0, 1)); s.apply_discount("a", 50)
        self.assertEqual(s.get("a").price, 5.0)

    def test_low_stock_sorted_by_name(self):
        s = Store(); s.add(Item("z", 1, 1)); s.add(Item("m", 1, 5)); s.add(Item("a", 1, 2))
        self.assertEqual([i.name for i in s.low_stock(2)], ["a", "z"])


if __name__ == "__main__":
    unittest.main()
