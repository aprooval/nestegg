from bisect import bisect_right
from collections.abc import Sequence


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
        return progressive_tax(income, zip(self.floors, self.rates, strict=True))

    def marginal_rate(self, income: float) -> float:
        return self.rates[max(0, bisect_right(self.floors, income) - 1)]


def progressive_tax(income, brackets, index=1, *, maximum=max):
    """One marginal-rate calculation for scalar and NumPy callers."""
    result, prior = income * 0.0, 0
    for floor, rate in brackets:
        result = result + maximum(0, income - floor * index) * (rate - prior)
        prior = rate
    return result
