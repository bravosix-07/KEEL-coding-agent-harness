from .models import Item


class Store:
    def __init__(self):
        self._items = {}

    def add(self, item: Item):
        self._items[item.name] = item

    def get(self, name):
        return self._items[name]

    def items(self):
        return list(self._items.values())

    def total_value(self):
        return sum(i.price * i.qty for i in self._items.values())

    def apply_discount(self, name, pct):
        self._items[name] = self._items[name].discounted(pct)

    def low_stock(self, threshold):
        return sorted((i for i in self._items.values() if i.qty <= threshold), key=lambda i: i.name)
