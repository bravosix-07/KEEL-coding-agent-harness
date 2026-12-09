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
