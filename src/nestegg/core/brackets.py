from bisect import bisect_right
from typing import Sequence


class BracketSchedule:
    """Progressive rate schedule given as (floor, rate) pairs.

    Each rate applies to income above its floor up to the next floor.
    """

    def __init__(self, brackets: Sequence[Sequence[float]]):
        pairs = sorted((float(f), float(r)) for f, r in brackets)
        if not pairs or pairs[0][0] != 0:
            raise ValueError("first bracket must start at 0")
        self.floors = [f for f, _ in pairs]
        self.rates = [r for _, r in pairs]

    def tax(self, income: float) -> float:
        total = 0.0
        for i, (floor, rate) in enumerate(zip(self.floors, self.rates)):
            if income <= floor:
                break
            ceiling = self.floors[i + 1] if i + 1 < len(self.floors) else income
            total += (min(income, ceiling) - floor) * rate
        return total

    def marginal_rate(self, income: float) -> float:
        return self.rates[max(0, bisect_right(self.floors, income) - 1)]
