from dataclasses import dataclass, replace


@dataclass(frozen=True)
class Item:
    name: str
    price: float
    qty: int = 0

    def discounted(self, pct):
        if not 0 <= pct <= 100:
            raise ValueError("pct must be between 0 and 100")
        return replace(self, price=round(self.price * (1 - pct / 100), 2))
